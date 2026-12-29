from datetime import timezone as dt_timezone

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.catalog.models import Service
from apps.legal.models import ServiceConsentAcceptance, ServiceConsentTemplate
from apps.tenancy.branding import branding_payload
from apps.tenancy.models import Branch, Company
from apps.workforce.models import WorkerProfile

from .availability import branch_timezone, worker_slots
from .models import Booking, BookingSurvey
from .receipt_pdf import generate_booking_receipt_pdf
from .serializers import (
    AvailabilityQuerySerializer,
    PublicBookingCreateSerializer,
    PublicBookingSerializer,
    PublicRescheduleSerializer,
    TransitionSerializer,
)
from .services import (
    InvalidBookingState,
    create_booking,
    create_booking_series,
    public_reschedule_allowed,
    reschedule_booking,
    resolve_public_customer,
    transition_booking,
)


class PublicRateThrottle(AnonRateThrottle):
    scope = "public"


class InvalidSurveyLink(NotFound):
    default_detail = "La encuesta no existe o el enlace no es válido."
    default_code = "invalid_survey_link"


class UnavailableConsentTemplate(NotFound):
    default_detail = "El consentimiento no está disponible para esta cita."
    default_code = "unavailable_consent_template"


class PublicBaseView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PublicRateThrottle]


class PublicBookingSurveyView(PublicBaseView):
    def _survey(self, token):
        survey = BookingSurvey.objects.select_related(
            "booking", "booking__company", "booking__service",
        ).filter(token=token).first()
        if survey is None:
            raise InvalidSurveyLink()
        if survey.expires_at <= timezone.now():
            return None
        return survey

    def get(self, request, token):
        survey = self._survey(token)
        if survey is None:
            return Response({"detail": "El enlace de esta encuesta venció."}, status=status.HTTP_410_GONE)
        return Response({
            "company_name": survey.booking.company.name,
            "service_name": survey.booking.service_name,
            "expires_at": survey.expires_at.isoformat(),
            "submitted": survey.submitted_at is not None,
            "rating": survey.rating,
        })

    def post(self, request, token):
        survey = self._survey(token)
        if survey is None:
            return Response({"detail": "El enlace de esta encuesta venció."}, status=status.HTTP_410_GONE)
        serializer = BookingSurveyResponseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            survey = BookingSurvey.objects.select_for_update().get(pk=survey.pk)
            if survey.submitted_at is not None:
                return Response(
                    {"detail": "Esta encuesta ya fue respondida."},
                    status=status.HTTP_409_CONFLICT,
                )
            survey.rating = serializer.validated_data["rating"]
            survey.comment = serializer.validated_data.get("comment", "")
            survey.submitted_at = timezone.now()
            survey.save(update_fields=["rating", "comment", "submitted_at", "updated_at"])
        return Response({"submitted": True, "rating": survey.rating}, status=status.HTTP_201_CREATED)


class BookingSurveyResponseSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(required=False, allow_blank=True, max_length=1000)


def public_company(slug):
    company = Company.objects.filter(
        slug__iexact=slug, status__in=[Company.Status.TRIAL, Company.Status.ACTIVE],
    ).first()
    if company is None:
        raise NotFound("Empresa no encontrada.")
    from apps.billing.gating import current_subscription
    from apps.billing.models import Subscription
    subscription = current_subscription(company)
    if subscription is None:
        if Subscription.objects.filter(company=company).exists():
            raise NotFound("Empresa no encontrada.")
    elif not subscription.is_usable() or not subscription.has_feature("bookings"):
        raise NotFound("Empresa no encontrada.")
    return company


def company_payload(company, request=None):
    branches = Branch.objects.filter(company=company, active=True).order_by("name")
    services = (Service.objects.filter(company=company, active=True)
                .prefetch_related("branches").order_by("name"))
    workers = (WorkerProfile.objects.filter(company=company, active=True, branches__isnull=False)
               .prefetch_related("branches").distinct().order_by("last_name", "first_name"))

    services_payload = []
    for service in services:
        branch_ids = [str(branch.id) for branch in service.branches.all()]
        services_payload.append({
            "id": str(service.id), "name": service.name, "description": service.description,
            "duration_minutes": service.duration_minutes, "price": str(service.price),
            "branch_ids": branch_ids, "all_branches": not branch_ids,
        })
    workers_payload = [
        {
            "id": str(worker.id), "display_name": str(worker), "color": worker.color,
            "branch_ids": [str(branch.id) for branch in worker.branches.all()],
        }
        for worker in workers
    ]
    return {
        "name": company.name,
        "slug": company.slug,
        "branding": branding_payload(company, request),
        "branches": [
            {"id": str(branch.id), "name": branch.name, "address": branch.address,
             "timezone": branch.timezone}
            for branch in branches
        ],
        "services": services_payload,
        "workers": workers_payload,
    }


def slots_payload(branch, day, slots):
    tz = branch_timezone(branch)
    return {
        "date": day.isoformat(),
        "timezone": branch.timezone,
        "slots": [
            {
                "start_at": slot["start_at"].astimezone(dt_timezone.utc).isoformat(),
                "end_at": slot["end_at"].astimezone(dt_timezone.utc).isoformat(),
                "label": slot["start_at"].astimezone(tz).strftime("%H:%M"),
            }
            for slot in slots
        ],
    }


class PublicCompanyView(PublicBaseView):
    def get(self, request, slug):
        return Response(company_payload(public_company(slug), request))


class PublicAvailabilityView(PublicBaseView):
    def get(self, request, slug):
        company = public_company(slug)
        serializer = AvailabilityQuerySerializer(data=request.query_params, context={"company": company})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        slots = worker_slots(company=company, branch=data["branch"], service=data["service"],
                             worker=data["worker"], day=data["date"], exclude_pk=data["exclude_pk"])
        return Response(slots_payload(data["branch"], data["date"], slots))


class PublicBookingCreateView(PublicBaseView):
    def post(self, request, slug):
        company = public_company(slug)
        serializer = PublicBookingCreateSerializer(data=request.data, context={"company": company})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            customer = resolve_public_customer(
                company=company, first_name=data["first_name"], last_name=data.get("last_name", ""),
                email=data["email"], phone=data.get("phone", ""),
            )
            if "interval_weeks" in data:
                _, bookings = create_booking_series(
                    company=company, branch=data["branch"], service=data["service"],
                    worker=data["worker"], customer=customer, start_at=data["start_at"],
                    interval_weeks=data["interval_weeks"],
                    occurrence_count=data["occurrence_count"],
                    source=Booking.Source.PUBLIC, actor=None, notes=data.get("notes", ""),
                )
            else:
                bookings = [create_booking(
                    company=company, branch=data["branch"], service=data["service"],
                    worker=data["worker"], customer=customer, start_at=data["start_at"],
                    source=Booking.Source.PUBLIC, actor=None, notes=data.get("notes", ""),
                )]
            from apps.legal.models import LegalAcceptance
            from apps.legal.services import record_acceptance

            for booking in bookings:
                record_acceptance(
                    company=company, kind=LegalAcceptance.Kind.PUBLIC_BOOKING,
                    booking=booking, request=request,
                )
        response_data = dict(PublicBookingSerializer(bookings[0]).data)
        if len(bookings) > 1:
            response_data["recurrence_bookings"] = PublicBookingSerializer(
                bookings, many=True,
            ).data
        return Response(response_data, status=status.HTTP_201_CREATED)


def find_public_booking(company, code):
    booking = (Booking.objects.filter(company=company, public_code__iexact=code)
               .select_related("branch", "customer", "service", "worker").first())
    if booking is None:
        raise NotFound("Reserva no encontrada.")
    return booking


class PublicBookingDetailView(PublicBaseView):
    def get(self, request, slug, code):
        company = public_company(slug)
        return Response(PublicBookingSerializer(find_public_booking(company, code)).data)


class PublicBookingConsentSerializer(serializers.Serializer):
    template = serializers.UUIDField()
    accepted = serializers.BooleanField()


class PublicBookingConsentView(PublicBaseView):
    def get(self, request, slug, code):
        company = public_company(slug)
        booking = find_public_booking(company, code)
        templates = ServiceConsentTemplate.objects.filter(
            company=company, service=booking.service, active=True,
        ).order_by("name", "-created_at")
        acceptances = set(
            ServiceConsentAcceptance.objects.filter(
                company=company, booking=booking,
            ).values_list("template_id", flat=True)
        )
        return Response({
            "consents": [{
                "id": str(template.id), "name": template.name,
                "version": template.version, "content": template.content,
                "accepted": template.id in acceptances,
            } for template in templates],
        })

    def post(self, request, slug, code):
        company = public_company(slug)
        booking = find_public_booking(company, code)
        if booking.status not in Booking.ACTIVE_STATUSES or booking.start_at <= timezone.now():
            return Response(
                {"detail": "Los consentimientos solo se pueden aceptar antes de la cita."},
                status=status.HTTP_409_CONFLICT,
            )
        serializer = PublicBookingConsentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        template = ServiceConsentTemplate.objects.filter(
            company=company, service=booking.service, active=True,
            pk=serializer.validated_data["template"],
        ).first()
        if template is None:
            raise UnavailableConsentTemplate()
        if serializer.validated_data["accepted"] is not True:
            return Response(
                {"detail": "Debes aceptar el consentimiento para registrarlo."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        acceptance, created = ServiceConsentAcceptance.objects.get_or_create(
            company=company, booking=booking, template=template,
            defaults={
                "customer": booking.customer,
                "version": template.version,
                "content_snapshot": template.content,
                "ip_address": request.META.get("REMOTE_ADDR") or None,
                "user_agent": request.META.get("HTTP_USER_AGENT", "")[:240],
            },
        )
        return Response({
            "id": str(acceptance.id), "accepted": True, "version": acceptance.version,
            "accepted_at": acceptance.accepted_at.isoformat(),
        }, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class PublicBookingReceiptView(PublicBaseView):
    def get(self, request, slug, code):
        company = public_company(slug)
        booking = find_public_booking(company, code)
        response = HttpResponse(
            generate_booking_receipt_pdf(booking), content_type="application/pdf",
        )
        response["Content-Disposition"] = (
            f'attachment; filename="comprobante-reserva-{booking.public_code}.pdf"'
        )
        response["Cache-Control"] = "private, no-store"
        return response


class PublicBookingConfirmView(PublicBaseView):
    """The customer confirms attendance; repeating the request is harmless."""

    def post(self, request, slug, code):
        company = public_company(slug)
        booking = find_public_booking(company, code)
        if booking.status not in Booking.ACTIVE_STATUSES:
            raise InvalidBookingState("La reserva ya no se puede confirmar.")
        if booking.start_at <= timezone.now():
            raise InvalidBookingState("La reserva ya comenzó y no se puede confirmar en línea.")
        booking = transition_booking(
            booking=booking, action="confirm", actor=None, reason="Confirmada por el cliente",
        )
        return Response(PublicBookingSerializer(booking).data)


class PublicBookingCancelView(PublicBaseView):
    def post(self, request, slug, code):
        company = public_company(slug)
        booking = find_public_booking(company, code)
        serializer = TransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if booking.status not in Booking.ACTIVE_STATUSES:
            raise InvalidBookingState("La reserva ya no se puede cancelar.")
        if booking.start_at <= timezone.now():
            raise InvalidBookingState("La reserva ya comenzó y no se puede cancelar en línea.")
        booking = transition_booking(
            booking=booking, action="cancel", actor=None,
            reason=serializer.validated_data.get("reason", ""),
        )
        return Response(PublicBookingSerializer(booking).data)


class PublicBookingRescheduleView(PublicBaseView):
    def post(self, request, slug, code):
        company = public_company(slug)
        booking = find_public_booking(company, code)
        serializer = PublicRescheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if booking.status not in Booking.ACTIVE_STATUSES:
            raise InvalidBookingState("La reserva ya no se puede reprogramar.")
        if not public_reschedule_allowed(booking):
            cutoff = getattr(settings, "PUBLIC_RESCHEDULE_CUTOFF_HOURS", 2)
            raise InvalidBookingState(
                f"Faltan menos de {cutoff} horas para tu reserva; contacta a la sucursal para cambiarla."
            )
        booking = reschedule_booking(
            booking=booking, start_at=serializer.validated_data["start_at"],
            actor=None, reason="Reagendado por el cliente",
        )
        return Response(PublicBookingSerializer(booking).data)
