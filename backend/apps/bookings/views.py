from datetime import datetime, time, timedelta
from datetime import timezone as dt_timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response

from apps.identity.models import Membership
from apps.sales.booking_payments import (
    booking_payment_summary,
    keep_booking_deposit,
    record_booking_payment,
    undo_booking_payment,
)
from apps.sales.models import CustomerPackage, Tip
from apps.sales.serializers import (
    BookingPaymentInputSerializer,
    PackageOptionSerializer,
    PaymentSerializer,
    ReasonSerializer,
    TipInputSerializer,
    TipSerializer,
)
from apps.sales.tips import cancel_tip, record_tip
from apps.tenancy.api import TenantModelViewSet
from apps.tenancy.models import Branch

from .availability import branch_timezone, worker_slots
from .models import Booking, BookingSurvey
from .serializers import (
    AvailabilityQuerySerializer,
    BookingCreateSerializer,
    BookingNotesSerializer,
    BookingPackageSerializer,
    BookingSerializer,
    BookingSeriesCreateSerializer,
    PackageOptionsQuerySerializer,
    RescheduleSerializer,
    TransitionSerializer,
)
from .services import (
    cancel_booking_series_from,
    create_booking,
    create_booking_series,
    reschedule_booking,
    set_booking_package,
    transition_booking,
)


def _parse_day(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _uuid_or_404(value, message):
    try:
        return UUID(value)
    except ValueError as error:
        raise NotFound(message) from error


def _day_bounds(day, tz):
    return (datetime.combine(day, time.min, tzinfo=tz),
            datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz))


class BookingViewSet(TenantModelViewSet):
    """Staff calendar, conflict-safe booking commands and per-worker availability."""

    branch_scope_fields = ("branch_id",)
    serializer_class = BookingSerializer
    audit_name = "booking"
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_map = {
        "list": "bookings.read", "retrieve": "bookings.read", "availability": "bookings.read",
        "create": "bookings.write", "partial_update": "bookings.write",
        "update": "bookings.write", "destroy": "bookings.write",
        "reschedule": "bookings.write", "confirm": "bookings.write",
        "cancel": "bookings.write", "complete": "bookings.write", "no_show": "bookings.write",
        "recurring": "bookings.write", "cancel_series": "bookings.write",
        "survey": "bookings.read",
        "package_options": "bookings.read", "package": "bookings.write",
        # Money follows the sales permissions, not the ones of the agenda.
        "payments": "sales.read", "record_payment": "sales.write", "undo_payment": "sales.write",
        "keep_deposit": "sales.write",
        "tips": "sales.read", "add_tip": "sales.write", "undo_tip": "sales.write",
    }
    search_fields = ["customer__first_name", "customer__last_name", "customer__email",
                     "service_name", "public_code"]
    ordering_fields = ["start_at", "created_at", "status", "worker__last_name"]

    def _membership(self):
        tenant = getattr(self.request, "tenant", None)
        if tenant is None:
            from apps.tenancy.authentication import resolve_tenant
            tenant = resolve_tenant(self.request, self.request.user)
        if tenant is None:
            return None
        return self.request.user.memberships.filter(company=tenant, active=True).first()

    def _is_worker(self):
        membership = self._membership()
        return membership is not None and membership.role == Membership.Role.WORKER

    def get_required_tenant_permission(self):
        required = super().get_required_tenant_permission()
        if required and required.startswith("bookings.") and self._is_worker():
            return "bookings.own." + required.split(".", 1)[1]
        return required

    def get_serializer_class(self):
        if self.action == "create":
            return BookingCreateSerializer
        if self.action == "partial_update":
            return BookingNotesSerializer
        return BookingSerializer

    def queryset_for_tenant(self, tenant):
        queryset = (Booking.objects.filter(company=tenant)
                    .select_related("branch", "customer", "service", "worker", "recurrence_series",
                                    "customer_package"))
        membership = self._membership()
        if membership and membership.role == Membership.Role.WORKER:
            queryset = queryset.filter(worker__membership=membership)

        params = self.request.query_params
        branch_id = params.get("branch")
        if branch_id:
            queryset = queryset.filter(branch_id=branch_id)
        if params.get("worker"):
            queryset = queryset.filter(worker_id=params["worker"])
        if params.get("service"):
            queryset = queryset.filter(service_id=params["service"])
        if params.get("customer"):
            queryset = queryset.filter(customer_id=params["customer"])
        if params.get("series"):
            queryset = queryset.filter(recurrence_series_id=params["series"])
        if params.get("status") in Booking.Status.values:
            queryset = queryset.filter(status=params["status"])

        branch = None
        if branch_id:
            branch = Branch.objects.filter(pk=branch_id, company=tenant).first()
        tz = branch_timezone(branch) if branch else ZoneInfo(settings.TIME_ZONE)
        exact_day = _parse_day(params.get("date"))
        if exact_day:
            start, end = _day_bounds(exact_day, tz)
            queryset = queryset.filter(start_at__gte=start, start_at__lt=end)
        date_from = _parse_day(params.get("date_from"))
        if date_from:
            queryset = queryset.filter(start_at__gte=_day_bounds(date_from, tz)[0])
        date_to = _parse_day(params.get("date_to"))
        if date_to:
            queryset = queryset.filter(start_at__lt=_day_bounds(date_to, tz)[1])
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = BookingCreateSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        membership = self._membership()
        if self._is_worker():
            if not data["worker"].membership_id or data["worker"].membership_id != membership.id:
                raise PermissionDenied("Solo puedes agendar reservas para tu propio perfil.")
        booking = create_booking(
            company=self.get_tenant(), branch=data["branch"], service=data["service"],
            worker=data["worker"], customer=data["customer"], start_at=data["start_at"],
            source=Booking.Source.STAFF, actor=request.user, notes=data.get("notes", ""),
            customer_package=data.get("customer_package"),
        )
        return Response(BookingSerializer(booking).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="recurring")
    def recurring(self, request):
        serializer = BookingSeriesCreateSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        membership = self._membership()
        if self._is_worker() and (
            not data["worker"].membership_id or data["worker"].membership_id != membership.id
        ):
            raise PermissionDenied("Solo puedes crear una serie para tu propio perfil.")
        series, bookings = create_booking_series(
            company=self.get_tenant(), branch=data["branch"], customer=data["customer"],
            service=data["service"], worker=data["worker"], start_at=data["start_at"],
            interval_weeks=data["interval_weeks"], occurrence_count=data["occurrence_count"],
            actor=request.user, notes=data.get("notes", ""),
            customer_package=data.get("customer_package"),
        )
        return Response({
            "id": str(series.id), "status": series.status,
            "interval_weeks": series.interval_weeks,
            "occurrence_count": series.occurrence_count,
            "bookings": BookingSerializer(bookings, many=True).data,
        }, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = BookingNotesSerializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        self._audit("updated", instance)
        return Response(BookingSerializer(instance).data)

    @action(detail=False, methods=["get"])
    def availability(self, request):
        serializer = AvailabilityQuerySerializer(
            data=request.query_params, context={"request": request, "company": self.get_tenant()},
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        membership = self._membership()
        if membership and membership.role == Membership.Role.WORKER:
            if data["worker"].membership_id != membership.id:
                raise PermissionDenied("Solo puedes consultar tu propia disponibilidad.")
        slots = worker_slots(company=self.get_tenant(), branch=data["branch"],
                             service=data["service"], worker=data["worker"], day=data["date"])
        tz = branch_timezone(data["branch"])
        return Response({
            "date": data["date"].isoformat(),
            "timezone": data["branch"].timezone,
            "slots": [
                {
                    "start_at": slot["start_at"].astimezone(dt_timezone.utc).isoformat(),
                    "end_at": slot["end_at"].astimezone(dt_timezone.utc).isoformat(),
                    "label": slot["start_at"].astimezone(tz).strftime("%H:%M"),
                }
                for slot in slots
            ],
        })

    @action(detail=False, methods=["get"], url_path="package-options")
    def package_options(self, request):
        """Plans of a customer that can cover a service on a given day."""
        serializer = PackageOptionsQuerySerializer(
            data=request.query_params, context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        options = CustomerPackage.objects.filter(company=self.get_tenant()).usable(
            customer=data["customer"], service=data["service"], on_date=data["date"],
        )
        if self._is_worker():
            # Workers only learn about the plans of customers they attend.
            options = options.filter(customer__in=Booking.objects.filter(
                worker__membership=self._membership()).values("customer_id"))
        return Response(PackageOptionSerializer(options, many=True).data)

    @action(detail=True, methods=["post"])
    def package(self, request, pk=None):
        booking = self.get_object()
        serializer = BookingPackageSerializer(
            data=request.data, context=self.get_serializer_context(),
        )
        serializer.is_valid(raise_exception=True)
        booking = set_booking_package(
            booking=booking, actor=request.user,
            customer_package=serializer.validated_data["customer_package"],
        )
        return Response(BookingSerializer(booking).data)

    def _payments_response(self, booking, code=status.HTTP_200_OK):
        summary = booking_payment_summary(booking)
        return Response({
            "sale_number": summary["sale_number"], "kept": summary["kept"],
            **{key: f"{summary[key]:.2f}" for key in ("total", "paid", "balance")},
            "payments": PaymentSerializer(summary["payments"], many=True).data,
        }, status=code)

    @action(detail=True, methods=["get"])
    def payments(self, request, pk=None):
        return self._payments_response(self.get_object())

    @payments.mapping.post
    def record_payment(self, request, pk=None):
        booking = self.get_object()
        serializer = BookingPaymentInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record_booking_payment(booking=booking, actor=request.user, **serializer.validated_data)
        return self._payments_response(booking, status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"],
            url_path=r"payments/(?P<payment_id>[0-9a-f-]{36})/undo")
    def undo_payment(self, request, pk=None, payment_id=None):
        booking = self.get_object()
        serializer = ReasonSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        undo_booking_payment(
            booking=booking, actor=request.user,
            payment_id=_uuid_or_404(payment_id, "El pago no existe o ya se quitó."),
            reason=serializer.validated_data.get("reason", ""),
        )
        return self._payments_response(booking)

    @action(detail=True, methods=["post"], url_path="payments/keep")
    def keep_deposit(self, request, pk=None):
        booking = self.get_object()
        keep_booking_deposit(booking=booking, actor=request.user)
        return self._payments_response(booking)

    def _tips_response(self, booking, code=status.HTTP_200_OK):
        tips = booking.tips.filter(status=Tip.Status.ACTIVE).select_related("worker")
        return Response(TipSerializer(tips, many=True).data, status=code)

    @action(detail=True, methods=["get"])
    def tips(self, request, pk=None):
        return self._tips_response(self.get_object())

    @tips.mapping.post
    def add_tip(self, request, pk=None):
        booking = self.get_object()
        serializer = TipInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record_tip(booking=booking, actor=request.user, **serializer.validated_data)
        return self._tips_response(booking, status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path=r"tips/(?P<tip_id>[0-9a-f-]{36})/undo")
    def undo_tip(self, request, pk=None, tip_id=None):
        booking = self.get_object()
        cancel_tip(booking=booking, actor=request.user,
                   tip_id=_uuid_or_404(tip_id, "La propina no existe o ya se quitó."))
        return self._tips_response(booking)

    def _transition(self, request, action_name):
        booking = self.get_object()
        serializer = TransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = transition_booking(booking=booking, action=action_name, actor=request.user,
                                     reason=serializer.validated_data.get("reason", ""))
        return Response(BookingSerializer(booking).data)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        return self._transition(request, "confirm")

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._transition(request, "cancel")

    @action(detail=True, methods=["post"], url_path="cancel-series")
    def cancel_series(self, request, pk=None):
        booking = self.get_object()
        if booking.recurrence_series_id is None:
            return Response({"detail": "La reserva no pertenece a una serie recurrente."},
                            status=status.HTTP_400_BAD_REQUEST)
        if booking.status not in Booking.ACTIVE_STATUSES:
            return Response({"detail": "La cita seleccionada ya no está activa."},
                            status=status.HTTP_409_CONFLICT)
        serializer = TransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        canceled = cancel_booking_series_from(
            series=booking.recurrence_series, from_index=booking.recurrence_index,
            actor=request.user, reason=serializer.validated_data.get("reason", ""),
        )
        return Response({"canceled_count": len(canceled),
                         "bookings": BookingSerializer(canceled, many=True).data})

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        return self._transition(request, "complete")

    @action(detail=True, methods=["get"])
    def survey(self, request, pk=None):
        booking = self.get_object()
        survey = BookingSurvey.objects.filter(
            company=booking.company, booking=booking,
        ).first()
        if survey is None:
            return Response({"detail": "La encuesta estará disponible cuando la reserva se complete."},
                            status=status.HTTP_404_NOT_FOUND)
        return Response({
            "token": str(survey.token),
            "url": f"{settings.AGENDA_WEB_BASE_URL}/encuesta/{survey.token}",
            "expires_at": survey.expires_at.isoformat(),
            "submitted": survey.submitted_at is not None,
            "rating": survey.rating,
            "comment": survey.comment,
        })

    @action(detail=True, methods=["post"], url_path="no-show")
    def no_show(self, request, pk=None):
        return self._transition(request, "no_show")

    @action(detail=True, methods=["post"])
    def reschedule(self, request, pk=None):
        booking = self.get_object()
        serializer = RescheduleSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        worker = serializer.validated_data.get("worker")
        membership = self._membership()
        if membership and membership.role == Membership.Role.WORKER:
            target = worker or booking.worker
            if target.membership_id != membership.id:
                raise PermissionDenied("Solo puedes reprogramar reservas de tu propio perfil.")
        booking = reschedule_booking(
            booking=booking, start_at=serializer.validated_data["start_at"], worker=worker,
            actor=request.user, reason=serializer.validated_data.get("reason", ""),
        )
        return Response(BookingSerializer(booking).data)
