from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Exists, Max, OuterRef, Q, Subquery, TextField
from django.db.models.functions import Cast
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.audit.services import record_event
from apps.billing.gating import enforce_tenant_billing
from apps.bookings.models import Booking
from apps.sales.models import Sale
from apps.tenancy.api import TenantModelViewSet
from apps.tenancy.models import Branch
from apps.tenancy.permissions import denied_branch_ids, has_tenant_permission

from .birthdays import with_birthday_within
from .models import Customer, CustomerMedicalRecord
from .serializers import (
    BirthdayCustomerSerializer, CustomerMedicalRecordSerializer, CustomerSerializer, FrequentCustomerSerializer,
    WinBackCustomerSerializer,
)

WIN_BACK_DEFAULT_DAYS = 60
FREQUENT_DEFAULT_DAYS = 90
FREQUENT_MIN_VISITS = 3
BIRTHDAY_DEFAULT_DAYS = 7
BIRTHDAY_MAX_DAYS = 60
MIN_PERIOD_DAYS = 7
MAX_PERIOD_DAYS = 730
# Customers with this tag are never suggested for a message.
DO_NOT_CONTACT_TAG = "No contactar"


class CustomerViewSet(TenantModelViewSet):
    serializer_class = CustomerSerializer
    audit_name = "customer"
    soft_delete = True
    permission_map = {
        "list": "customers.read", "retrieve": "customers.read", "history": "customers.read",
        "create": "customers.write", "update": "customers.write",
        "partial_update": "customers.write", "destroy": "customers.write",
        "frequent": "customers.read",
        "birthdays": "customers.read", "birthday_greeting": "customers.write",
        "win_back": "customers.read", "win_back_contact": "customers.write",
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

    @staticmethod
    def _period_days(raw, minimum=MIN_PERIOD_DAYS, maximum=MAX_PERIOD_DAYS):
        try:
            days = int(raw)
        except (TypeError, ValueError):
            days = -1
        if not minimum <= days <= maximum:
            raise ValidationError({"days": f"Indica entre {minimum} y {maximum} días."})
        return days

    def _booking_reader(self, request, tenant):
        """Membership of the caller, who must be allowed to read bookings."""
        membership = request.user.memberships.filter(company=tenant, active=True).first()
        if not (membership
                and self._has_permission_in_any_branch(membership, tenant, "bookings.read")):
            raise PermissionDenied("No tienes permiso para ver las reservas.")
        enforce_tenant_billing(tenant, "bookings.read")
        return membership

    @action(detail=False, methods=["get"])
    def frequent(self, request):
        """Customers with several visits in the last ``days`` days, most visits first."""
        tenant = self.get_tenant()
        membership = self._booking_reader(request, tenant)
        now = timezone.now()
        since = now - timedelta(
            days=self._period_days(request.query_params.get("days", FREQUENT_DEFAULT_DAYS)),
        )
        # Past bookings left open count as visits, as in the other customer lists.
        visits = Booking.objects.filter(
            company=tenant, customer=OuterRef("pk"), start_at__gte=since, start_at__lte=now,
        ).exclude(
            status__in=[Booking.Status.CANCELED, Booking.Status.NO_SHOW],
        ).exclude(
            branch_id__in=denied_branch_ids(membership, "bookings.read"),
        )
        last_visit = visits.order_by("-start_at")
        customers = (
            Customer.objects.filter(company=tenant, active=True)
            .annotate(
                visits=Subquery(
                    visits.order_by().values("customer").annotate(total=Count("id")).values("total"),
                ),
                last_booking_at=Subquery(last_visit.values("start_at")[:1]),
                last_service_name=Subquery(last_visit.values("service_name")[:1]),
            )
            .filter(visits__gte=FREQUENT_MIN_VISITS)
            .order_by("-visits", "-last_booking_at", "id")
        )
        page = self.paginate_queryset(customers)
        return self.get_paginated_response(FrequentCustomerSerializer(page, many=True).data)

    @action(detail=False, methods=["get"])
    def birthdays(self, request):
        """Customers whose birthday is today or in the next ``days`` days."""
        days = self._period_days(
            request.query_params.get("days", BIRTHDAY_DEFAULT_DAYS), 0, BIRTHDAY_MAX_DAYS,
        )
        today = timezone.localdate()
        customers = with_birthday_within(
            Customer.objects.filter(company=self.get_tenant(), active=True)
            .annotate(tags_text=Cast("tags", TextField()))
            .exclude(tags_text__icontains=f'"{DO_NOT_CONTACT_TAG}"'),
            today=today, days=days,
        )
        page = self.paginate_queryset(customers)
        return self.get_paginated_response(
            BirthdayCustomerSerializer(page, many=True, context={"today": today}).data,
        )

    @action(detail=True, methods=["post"], url_path="birthday-greeting")
    def birthday_greeting(self, request, pk=None):
        customer = self.get_object()
        with transaction.atomic():
            customer.birthday_greeted_at = timezone.now()
            customer.save(update_fields=["birthday_greeted_at", "updated_at"])
            record_event(
                company=customer.company, actor=request.user,
                action="customer.birthday_greeted", instance=customer,
            )
        return Response({"greeted_at": customer.birthday_greeted_at})

    @action(detail=False, methods=["get"], url_path="win-back")
    def win_back(self, request):
        """Customers who used to book and have not returned in ``days`` days."""
        tenant = self.get_tenant()
        membership = self._booking_reader(request, tenant)
        now = timezone.now()
        cutoff = now - timedelta(
            days=self._period_days(request.query_params.get("days", WIN_BACK_DEFAULT_DAYS)),
        )
        # Many teams never close past bookings, so only explicit absences are left out.
        kept = Booking.objects.filter(company=tenant, customer=OuterRef("pk")).exclude(
            status__in=[Booking.Status.CANCELED, Booking.Status.NO_SHOW],
        )
        last_visit = kept.filter(start_at__lt=cutoff).exclude(
            branch_id__in=denied_branch_ids(membership, "bookings.read"),
        ).order_by("-start_at")
        customers = (
            Customer.objects.filter(company=tenant, active=True)
            .annotate(
                tags_text=Cast("tags", TextField()),
                last_booking_at=Subquery(last_visit.values("start_at")[:1]),
                last_service_name=Subquery(last_visit.values("service_name")[:1]),
            )
            .filter(last_booking_at__isnull=False)
            .exclude(tags_text__icontains=f'"{DO_NOT_CONTACT_TAG}"')
            # Recent or upcoming bookings count in every branch, visible or not.
            .exclude(Exists(kept.filter(start_at__gte=cutoff)))
            .exclude(Exists(Sale.objects.filter(
                company=tenant, customer=OuterRef("pk"),
                status=Sale.Status.COMPLETED, completed_at__gte=cutoff,
            )))
            .order_by("-last_booking_at", "id")
        )
        page = self.paginate_queryset(customers)
        return self.get_paginated_response(WinBackCustomerSerializer(page, many=True).data)

    @action(detail=True, methods=["post"], url_path="win-back-contact")
    def win_back_contact(self, request, pk=None):
        customer = self.get_object()
        with transaction.atomic():
            customer.win_back_contacted_at = timezone.now()
            customer.save(update_fields=["win_back_contacted_at", "updated_at"])
            record_event(
                company=customer.company, actor=request.user,
                action="customer.win_back_contacted", instance=customer,
            )
        return Response({"win_back_contacted_at": customer.win_back_contacted_at})

    @staticmethod
    def _booking_summary(bookings):
        """Counts over every booking the member may read, not only the listed ones."""
        now = timezone.now()
        kept = ~Q(status__in=[Booking.Status.CANCELED, Booking.Status.NO_SHOW])
        # Many teams never close past bookings, so a past one counts as a visit.
        visited = kept & (Q(start_at__lte=now) | Q(status=Booking.Status.COMPLETED))
        return bookings.order_by().aggregate(
            visits=Count("id", filter=visited),
            no_shows=Count("id", filter=Q(status=Booking.Status.NO_SHOW)),
            canceled=Count("id", filter=Q(status=Booking.Status.CANCELED)),
            last_visit_at=Max("start_at", filter=visited),
        )

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        customer = self.get_object()
        tenant = self.get_tenant()
        membership = request.user.memberships.filter(company=tenant, active=True).first()
        events = []
        booking_summary = None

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
            booking_summary = self._booking_summary(
                bookings.exclude(branch_id__in=denied_branch_ids(membership, booking_permission)),
            )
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
        return Response({
            "events": events, "count": len(events), "booking_summary": booking_summary,
        })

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
