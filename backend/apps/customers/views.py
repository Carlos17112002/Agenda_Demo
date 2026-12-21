from django.db import transaction
from django.db.models import TextField
from django.db.models.functions import Cast
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.response import Response

from apps.audit.services import record_event
from apps.billing.gating import enforce_tenant_billing
from apps.bookings.models import Booking
from apps.sales.models import Sale
from apps.tenancy.api import TenantModelViewSet
from apps.tenancy.models import Branch
from apps.tenancy.permissions import has_tenant_permission

from .models import Customer, CustomerMedicalRecord
from .serializers import CustomerMedicalRecordSerializer, CustomerSerializer


class CustomerViewSet(TenantModelViewSet):
    serializer_class = CustomerSerializer
    audit_name = "customer"
    soft_delete = True
    permission_map = {
        "list": "customers.read", "retrieve": "customers.read", "history": "customers.read",
        "create": "customers.write", "update": "customers.write",
        "partial_update": "customers.write", "destroy": "customers.write",
    }
    search_fields = ["first_name", "last_name", "email", "phone", "document_id"]
    ordering_fields = ["last_name", "first_name", "created_at"]

    def queryset_for_tenant(self, tenant):
        queryset = Customer.objects.filter(company=tenant).select_related("preferred_worker")
        active = self.request.query_params.get("active")
        if active in {"true", "false"}:
            queryset = queryset.filter(active=active == "true")
        tag = self.request.query_params.get("tag", "").strip()
        if tag:
            queryset = queryset.annotate(tags_text=Cast("tags", TextField())).filter(
                tags_text__icontains=f'"{tag}"',
            )
        return queryset

    def get_required_tenant_permission(self):
        if self.action == "medical_record":
            return (
                "customers.medical.read"
                if self.request.method == "GET"
                else "customers.medical.write"
            )
        return super().get_required_tenant_permission()

    @staticmethod
    def _module_enabled(tenant, permission):
        try:
            enforce_tenant_billing(tenant, permission)
        except APIException:
            return False
        return True

    @staticmethod
    def _has_permission_in_any_branch(membership, tenant, permission):
        return any(
            has_tenant_permission(membership, permission, branch_id)
            for branch_id in Branch.objects.filter(company=tenant).values_list("id", flat=True)
        )

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        customer = self.get_object()
        tenant = self.get_tenant()
        membership = request.user.memberships.filter(company=tenant, active=True).first()
        events = []

        booking_permission = (
            "bookings.own.read" if membership and membership.role == "worker"
            else "bookings.read"
        )
        can_read_bookings = bool(
            membership
            and self._has_permission_in_any_branch(membership, tenant, booking_permission)
            and self._module_enabled(tenant, booking_permission)
        )
        if can_read_bookings:
            bookings = Booking.objects.filter(company=tenant, customer=customer).select_related(
                "branch", "worker",
            )
            if membership.role == "worker":
                bookings = bookings.filter(worker__membership=membership)
            visible_bookings = [
                booking for booking in bookings.order_by("-start_at")[:200]
                if has_tenant_permission(membership, booking_permission, booking.branch_id)
            ]
            for booking in visible_bookings[:50]:
                events.append({
                    "id": str(booking.id), "kind": "booking", "occurred_at": booking.start_at.isoformat(),
                    "title": booking.service_name, "branch": str(booking.branch_id),
                    "branch_name": booking.branch.name, "status": booking.status,
                    "status_display": booking.get_status_display(),
                    "detail": str(booking.worker), "amount": str(booking.price),
                })

        if (membership and self._has_permission_in_any_branch(membership, tenant, "sales.read")
                and self._module_enabled(tenant, "sales.read")):
            sales = (Sale.objects.filter(company=tenant, customer=customer)
                     .exclude(status=Sale.Status.DRAFT)
                     .select_related("branch").prefetch_related("lines")
                     .order_by("-created_at")[:50])
            visible_sales = [
                sale for sale in sales
                if has_tenant_permission(membership, "sales.read", sale.branch_id)
            ]
            for sale in visible_sales[:50]:
                events.append({
                    "id": str(sale.id), "kind": "sale",
                    "occurred_at": (sale.completed_at or sale.created_at).isoformat(),
                    "title": f"Venta {sale.number}", "branch": str(sale.branch_id),
                    "branch_name": sale.branch.name, "status": sale.status,
                    "status_display": sale.get_status_display(), "detail": "Venta",
                    "amount": str(sale.total),
                })

        from datetime import datetime
        events.sort(
            key=lambda event: datetime.fromisoformat(event["occurred_at"]).timestamp(),
            reverse=True,
        )
        events = events[:50]
        return Response({"events": events, "count": len(events)})

    @action(detail=True, methods=["get", "put", "patch"], url_path="medical-record")
    def medical_record(self, request, pk=None):
        customer = self.get_object()
        record = CustomerMedicalRecord.objects.filter(
            company=customer.company, customer=customer,
        ).first()

        if request.method == "GET":
            if record:
                record_event(
                    company=customer.company, actor=request.user,
                    action="customer.medical_record_viewed", instance=record,
                )
                return Response(CustomerMedicalRecordSerializer(record).data)
            return Response({
                "id": None, "allergies": "", "relevant_history": "", "notes": "",
                "consented": False, "consent_version": "", "consented_at": None,
                "updated_at": None,
            })

        serializer = CustomerMedicalRecordSerializer(
            record, data=request.data, partial=request.method == "PATCH",
        )
        serializer.is_valid(raise_exception=True)
        consent_given = serializer.validated_data.get(
            "consent_given", bool(record and record.consented),
        )
        with transaction.atomic():
            if record is None:
                record = serializer.save(
                    company=customer.company,
                    customer=customer,
                    consent_version="medical-v1",
                    consented_at=timezone.now(),
                    consented_by=request.user,
                    updated_by=request.user,
                )
                action_name = "customer.medical_record_created"
            else:
                was_consented = record.consented
                serializer.instance = record
                record = serializer.save(updated_by=request.user)
                if not consent_given:
                    action_name = "customer.medical_consent_revoked"
                else:
                    if not was_consented:
                        record.consented_by = request.user
                        record.consented_at = timezone.now()
                        record.consent_version = "medical-v1"
                        record.save(update_fields=[
                            "consented_by", "consented_at", "consent_version", "updated_at",
                        ])
                    action_name = "customer.medical_record_updated"
            record_event(
                company=customer.company, actor=request.user,
                action=action_name, instance=record,
            )
        return Response(CustomerMedicalRecordSerializer(record).data)
