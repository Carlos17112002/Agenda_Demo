import uuid

from django.http import HttpResponse
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.sales.serializers import TipDeliveryInputSerializer
from apps.sales.tips import deliver_tips, undo_tip_delivery
from apps.tenancy.authentication import resolve_tenant
from apps.tenancy.models import Branch
from apps.tenancy.permissions import HasTenantContext, HasTenantPermission, denied_branch_ids
from apps.workforce.models import WorkerProfile

from .exports import build_excel, build_pdf, export_filename
from .services import cash_summary, parse_report_date, sales_summary, tips_in_period, tips_summary


class ReportView(APIView):
    permission_classes = [IsAuthenticated, HasTenantContext, HasTenantPermission]
    required_tenant_permission = "reports.read"

    def get_tenant(self):
        tenant = getattr(self.request, "tenant", None)
        if tenant is None:
            tenant = resolve_tenant(self.request, self.request.user)
        if tenant is None:
            raise PermissionDenied("Selecciona una empresa.")
        return tenant

    def get_branch(self, tenant):
        value = self.request.query_params.get("branch")
        if not value:
            return None
        try:
            branch_id = uuid.UUID(value)
        except ValueError as error:
            raise ValidationError({"branch": "Sucursal inválida."}) from error
        branch = Branch.objects.filter(pk=branch_id, company=tenant).first()
        if branch is None:
            raise ValidationError({"branch": "La sucursal no pertenece a la empresa activa."})
        return branch

    def get_denied_branch_ids(self, tenant):
        membership = self.request.user.memberships.filter(company=tenant, active=True).first()
        return denied_branch_ids(membership, self.required_tenant_permission)

    def get_worker(self, tenant):
        value = self.request.query_params.get("worker")
        if not value:
            return None
        try:
            worker_id = uuid.UUID(value)
        except ValueError as error:
            raise ValidationError({"worker": "Trabajador inválido."}) from error
        worker = (
            WorkerProfile.objects.filter(pk=worker_id, company=tenant)
            .select_related("membership")
            .first()
        )
        if worker is None:
            raise ValidationError({"worker": "El trabajador no pertenece a la empresa activa."})
        return worker

    def get_range(self):
        params = self.request.query_params
        date_from = parse_report_date(params.get("date_from"), "date_from")
        date_to = parse_report_date(params.get("date_to"), "date_to")
        if date_from and date_to and date_from > date_to:
            raise ValidationError({"date_to": "La fecha final no puede ser anterior a la inicial."})
        return date_from, date_to


class SalesSummaryView(ReportView):
    def get(self, request):
        tenant = self.get_tenant()
        branch = self.get_branch(tenant)
        worker = self.get_worker(tenant)
        date_from, date_to = self.get_range()
        return Response(sales_summary(
            company=tenant, date_from=date_from, date_to=date_to, branch=branch, worker=worker,
            denied_branches=self.get_denied_branch_ids(tenant),
        ), status=status.HTTP_200_OK)


class ReportExportView(ReportView):
    def get(self, request):
        fmt = (request.query_params.get("fmt") or "pdf").lower()
        if fmt not in {"pdf", "excel"}:
            raise ValidationError({"fmt": "Usa pdf o excel."})

        tenant = self.get_tenant()
        branch = self.get_branch(tenant)
        worker = self.get_worker(tenant)
        date_from, date_to = self.get_range()

        denied_branches = self.get_denied_branch_ids(tenant)
        sales = sales_summary(
            company=tenant, date_from=date_from, date_to=date_to, branch=branch, worker=worker,
            denied_branches=denied_branches,
        )
        cash = cash_summary(
            company=tenant, date_from=date_from, date_to=date_to, branch=branch,
            denied_branches=denied_branches,
        )

        if fmt == "pdf":
            content = build_pdf(company=tenant, sales=sales, cash=cash, branch=branch, worker=worker)
            content_type = "application/pdf"
            extension = "pdf"
        else:
            content = build_excel(company=tenant, sales=sales, cash=cash)
            content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            extension = "xlsx"

        response = HttpResponse(content, content_type=content_type)
        filename = export_filename(tenant, sales, extension)
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class CashSummaryView(ReportView):
    def get(self, request):
        tenant = self.get_tenant()
        branch = self.get_branch(tenant)
        date_from, date_to = self.get_range()
        return Response(cash_summary(
            company=tenant, date_from=date_from, date_to=date_to, branch=branch,
            denied_branches=self.get_denied_branch_ids(tenant),
        ), status=status.HTTP_200_OK)


class TipsSummaryView(ReportView):
    # Shown next to the commissions, to whoever pays the workers.
    required_tenant_permission = "commissions.read"

    def get(self, request):
        tenant = self.get_tenant()
        branch = self.get_branch(tenant)
        date_from, date_to = self.get_range()
        return Response(tips_summary(
            company=tenant, date_from=date_from, date_to=date_to, branch=branch,
            denied_branches=self.get_denied_branch_ids(tenant),
        ), status=status.HTTP_200_OK)


class TipDeliveryView(ReportView):
    """Record that the tips owed to a worker in a period were handed over."""

    required_tenant_permission = "commissions.manage"

    def post(self, request):
        tenant = self.get_tenant()
        serializer = TipDeliveryInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        worker = WorkerProfile.objects.filter(pk=data["worker"], company=tenant).first()
        if worker is None:
            raise ValidationError({"worker": "El trabajador no pertenece a la empresa activa."})
        delivery = deliver_tips(
            company=tenant, worker=worker, expected=data["amount"], actor=request.user,
            tips=tips_in_period(
                company=tenant, date_from=data.get("date_from"), date_to=data.get("date_to"),
                denied_branches=self.get_denied_branch_ids(tenant),
            ),
        )
        return Response(
            {"id": str(delivery.id), "amount": str(delivery.amount)},
            status=status.HTTP_201_CREATED,
        )


class TipDeliveryUndoView(ReportView):
    required_tenant_permission = "commissions.manage"

    def post(self, request, delivery_id):
        tenant = self.get_tenant()
        undo_tip_delivery(
            company=tenant, delivery_id=delivery_id, actor=request.user,
            denied_branches=self.get_denied_branch_ids(tenant),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
