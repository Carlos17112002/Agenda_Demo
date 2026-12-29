from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError

from apps.audit.services import record_event
from apps.customers.models import Customer
from apps.mobile.push import push_booking_event
from apps.notifications.models import Notification
from apps.notifications.services import queue_booking_notification
from apps.sales.packages import ensure_not_expired, reserve_package_session
from apps.workforce.models import WorkerProfile

from .availability import (
    active_overlaps,
    branch_timezone,
    required_resources,
    resource_is_full,
    resource_usage,
    validate_search_date,
    validate_target,
    worker_slots,
)
from .models import Booking, BookingSeries, BookingSurvey


class BookingConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "El horario seleccionado ya no está disponible."
    default_code = "booking_conflict"


class InvalidBookingState(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "La reserva no permite esta acción en su estado actual."
    default_code = "invalid_booking_state"


def _aware(branch, value):
    if timezone.is_naive(value):
        return timezone.make_aware(value, branch_timezone(branch))
    return value


def _local_day(branch, value):
    return value.astimezone(branch_timezone(branch)).date()


def _matches_slot(company, branch, service, worker, start_at, exclude_pk=None):
    day = _local_day(branch, start_at)
    target = start_at.astimezone(dt_timezone.utc)
    slots = worker_slots(company=company, branch=branch, service=service, worker=worker,
                         day=day, exclude_pk=exclude_pk)
    return any(slot["start_at"].astimezone(dt_timezone.utc) == target for slot in slots)


def _require_future_start(branch, start_at):
    if start_at <= timezone.now():
        raise ValidationError({"start_at": "La reserva debe ser futura."})
    validate_search_date(branch, _local_day(branch, start_at))


def _reserve_resources(service, branch, block_start, block_end, *, by_staff, exclude_pk=None):
    """Lock the resources of a booking and reject the block when one has no free unit.

    Must run inside the booking transaction, after the worker lock.
    """
    for resource in required_resources(service, branch).select_for_update(of=("self",)):
        usage = resource_usage(resource, block_start, block_end, exclude_pk)
        if resource_is_full(resource.quantity, usage, block_start, block_end):
            if by_staff:
                raise BookingConflict(f"El recurso «{resource.name}» no está disponible en ese horario.")
            raise BookingConflict()


def public_confirm_allowed(booking):
    return booking.status == Booking.Status.SCHEDULED and booking.start_at > timezone.now()


def public_reschedule_allowed(booking):
    if booking.status not in Booking.ACTIVE_STATUSES:
        return False
    cutoff = timedelta(hours=getattr(settings, "PUBLIC_RESCHEDULE_CUTOFF_HOURS", 2))
    return booking.start_at - timezone.now() > cutoff


def create_booking(*, company, branch, service, worker, customer, start_at,
                   source=Booking.Source.STAFF, actor=None, notes="",
                   recurrence_series=None, recurrence_index=None, customer_package=None):
    validate_target(company, branch, service, worker)
    if customer.company_id != company.id or not customer.active:
        raise ValidationError({"customer": "El cliente no pertenece a la empresa o está inactivo."})
    start_at = _aware(branch, start_at)
    _require_future_start(branch, start_at)

    duration = service.duration_minutes
    end_at = start_at + timedelta(minutes=duration)
    block_start = start_at - timedelta(minutes=service.buffer_before_minutes)
    block_end = end_at + timedelta(minutes=service.buffer_after_minutes)

    with transaction.atomic():
        # Serializes bookings per worker; PostgreSQL enforces the lock, SQLite is single-writer.
        worker = WorkerProfile.objects.select_for_update().get(pk=worker.pk)
        _reserve_resources(service, branch, block_start, block_end,
                           by_staff=source == Booking.Source.STAFF)
        if not _matches_slot(company, branch, service, worker, start_at):
            raise BookingConflict()
        if active_overlaps(company, worker, block_start, block_end):
            raise BookingConflict()
        if customer_package is not None:
            customer_package = reserve_package_session(
                customer_package=customer_package, company=company, customer=customer,
                service=service, day=_local_day(branch, start_at),
            )
        booking = Booking.objects.create(
            company=company, branch=branch, customer=customer, service=service, worker=worker,
            start_at=start_at, end_at=end_at, block_start=block_start, block_end=block_end,
            status=Booking.Status.SCHEDULED, source=source, notes=notes or "",
            service_name=service.name, duration_minutes=duration, price=service.price,
            buffer_before_minutes=service.buffer_before_minutes,
            buffer_after_minutes=service.buffer_after_minutes,
            recurrence_series=recurrence_series, recurrence_index=recurrence_index,
            customer_package=customer_package,
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
        )
        from apps.inventory.services import snapshot_service_recipe
        snapshot_service_recipe(booking=booking)
        record_event(company=company, actor=actor, action="booking.created", instance=booking,
                     metadata={"source": source, "start_at": start_at.isoformat(),
                               "worker_id": str(worker.id),
                               "recurrence_series": str(recurrence_series.id) if recurrence_series else None,
                               "recurrence_index": recurrence_index,
                               "customer_package": (str(customer_package.id)
                                                    if customer_package else None)})
        queue_booking_notification(booking, Notification.Kind.BOOKING_CREATED)
        push_booking_event(booking, Notification.Kind.BOOKING_CREATED)
    return booking


def create_booking_series(*, company, branch, service, worker, customer, start_at,
                          interval_weeks, occurrence_count, actor=None, notes="",
                          source=Booking.Source.STAFF, customer_package=None):
    """Create a finite weekly series atomically, preserving each local wall-clock time."""
    validate_target(company, branch, service, worker)
    if customer.company_id != company.id or not customer.active:
        raise ValidationError({"customer": "El cliente no pertenece a la empresa o está inactivo."})
    start_at = _aware(branch, start_at)
    _require_future_start(branch, start_at)
    tz = branch_timezone(branch)
    local_start = start_at.astimezone(tz)
    last_day = local_start.date() + timedelta(weeks=interval_weeks * (occurrence_count - 1))
    today = timezone.localdate(timezone=tz)
    from .availability import MAX_LOOKAHEAD_DAYS
    if last_day > today + timedelta(days=MAX_LOOKAHEAD_DAYS):
        raise ValidationError({
            "occurrence_count": f"La última cita debe quedar dentro de {MAX_LOOKAHEAD_DAYS} días.",
        })

    actor_user = actor if getattr(actor, "is_authenticated", False) else None
    with transaction.atomic():
        series = BookingSeries.objects.create(
            company=company, branch=branch, customer=customer, service=service, worker=worker,
            start_at=start_at, interval_weeks=interval_weeks, occurrence_count=occurrence_count,
            notes=notes or "", created_by=actor_user,
        )
        bookings = []
        for index in range(occurrence_count):
            occurrence_day = local_start.date() + timedelta(weeks=interval_weeks * index)
            occurrence_start = datetime.combine(occurrence_day, local_start.timetz().replace(tzinfo=None), tzinfo=tz)
            bookings.append(create_booking(
                company=company, branch=branch, service=service, worker=worker,
                customer=customer, start_at=occurrence_start, actor=actor, notes=notes,
                source=source,
                recurrence_series=series, recurrence_index=index + 1,
                customer_package=customer_package,
            ))
        record_event(
            company=company, actor=actor, action="booking_series.created", instance=series,
            metadata={"interval_weeks": interval_weeks, "occurrence_count": occurrence_count,
                      "booking_ids": [str(booking.id) for booking in bookings]},
        )
    return series, bookings


def cancel_booking_series_from(*, series, from_index, actor=None, reason=""):
    with transaction.atomic():
        current_series = BookingSeries.objects.select_for_update().get(pk=series.pk)
        occurrences = list(
            Booking.objects.select_for_update().filter(
                recurrence_series=current_series,
                recurrence_index__gte=from_index,
                status__in=Booking.ACTIVE_STATUSES,
            ).order_by("start_at")
        )
        canceled = [
            transition_booking(booking=booking, action="cancel", actor=actor, reason=reason)
            for booking in occurrences
        ]
        if not current_series.occurrences.filter(status__in=Booking.ACTIVE_STATUSES).exists():
            current_series.status = BookingSeries.Status.CANCELED
            current_series.save(update_fields=["status", "updated_at"])
        record_event(
            company=current_series.company, actor=actor, action="booking_series.canceled_from",
            instance=current_series,
            metadata={"from_recurrence_index": from_index, "reason": reason,
                      "canceled_booking_ids": [str(booking.id) for booking in canceled]},
        )
    return canceled


def reschedule_booking(*, booking, start_at, worker=None, actor=None, reason=""):
    if booking.status not in Booking.ACTIVE_STATUSES:
        raise InvalidBookingState("Solo se pueden reprogramar reservas agendadas o confirmadas.")
    worker = worker or booking.worker
    validate_target(booking.company, booking.branch, booking.service, worker)
    start_at = _aware(booking.branch, start_at)
    _require_future_start(booking.branch, start_at)

    with transaction.atomic():
        current = (Booking.objects.select_for_update(of=("self",))
                   .select_related("company", "branch", "service", "customer", "worker")
                   .get(pk=booking.pk))
        if current.status not in Booking.ACTIVE_STATUSES:
            raise InvalidBookingState("Solo se pueden reprogramar reservas agendadas o confirmadas.")
        if current.start_at == start_at and current.worker_id == worker.id:
            return current
        worker = WorkerProfile.objects.select_for_update().get(pk=worker.pk)
        end_at = start_at + timedelta(minutes=current.duration_minutes)
        block_start = start_at - timedelta(minutes=current.buffer_before_minutes)
        block_end = end_at + timedelta(minutes=current.buffer_after_minutes)
        _reserve_resources(current.service, current.branch, block_start, block_end,
                           by_staff=actor is not None, exclude_pk=current.pk)
        if not _matches_slot(current.company, current.branch, current.service, worker,
                             start_at, exclude_pk=current.pk):
            raise BookingConflict()

        if active_overlaps(current.company, worker, block_start, block_end, exclude_pk=current.pk):
            raise BookingConflict()

        if current.customer_package_id is not None:
            ensure_not_expired(current.customer_package, _local_day(current.branch, start_at))

        previous = {"start_at": current.start_at.isoformat(), "worker_id": str(current.worker_id)}
        current.worker = worker
        current.start_at = start_at
        current.end_at = end_at
        current.block_start = block_start
        current.block_end = block_end
        current.save(update_fields=["worker", "start_at", "end_at", "block_start", "block_end", "updated_at"])
        record_event(company=current.company, actor=actor, action="booking.rescheduled", instance=current,
                     metadata={"previous": previous, "start_at": start_at.isoformat(),
                               "worker_id": str(worker.id), "reason": reason})
        queue_booking_notification(current, Notification.Kind.BOOKING_RESCHEDULED)
        push_booking_event(current, Notification.Kind.BOOKING_RESCHEDULED)
    return current


TRANSITIONS = {
    "confirm": (Booking.Status.CONFIRMED, {Booking.Status.SCHEDULED},
                Notification.Kind.BOOKING_CONFIRMED),
    "cancel": (Booking.Status.CANCELED, {Booking.Status.SCHEDULED, Booking.Status.CONFIRMED},
               Notification.Kind.BOOKING_CANCELED),
    "complete": (Booking.Status.COMPLETED, {Booking.Status.SCHEDULED, Booking.Status.CONFIRMED}, None),
    "no_show": (Booking.Status.NO_SHOW, {Booking.Status.SCHEDULED, Booking.Status.CONFIRMED}, None),
}


def transition_booking(*, booking, action, actor=None, reason=""):
    target, allowed, notification_kind = TRANSITIONS[action]
    with transaction.atomic():
        current = (Booking.objects.select_for_update(of=("self",))
                   .select_related("company", "branch", "service", "customer", "worker")
                   .get(pk=booking.pk))
        if current.status == target:
            return current
        if current.status not in allowed:
            raise InvalidBookingState(
                f"No se puede ejecutar '{action}' sobre una reserva en estado {current.get_status_display().lower()}."
            )
        if action == "complete":
            from apps.inventory.services import consume_booking_recipe
            consume_booking_recipe(booking=current, actor=actor)
            BookingSurvey.objects.get_or_create(
                company=current.company,
                booking=current,
                defaults={"expires_at": timezone.now() + timedelta(days=30)},
            )
            from apps.sales.services import accrue_booking_commission
            accrue_booking_commission(booking=current, actor=actor)
        current.status = target
        fields = ["status", "updated_at"]
        if target == Booking.Status.CANCELED:
            current.canceled_at = timezone.now()
            current.canceled_reason = (reason or "").strip()[:240]
            fields += ["canceled_at", "canceled_reason"]
        current.save(update_fields=fields)
        record_event(company=current.company, actor=actor, action=f"booking.{action}", instance=current,
                     metadata={"reason": reason})
        if notification_kind:
            queue_booking_notification(current, notification_kind)
            push_booking_event(current, notification_kind)
    return current


def set_booking_package(*, booking, customer_package, actor=None):
    """Cover a booking with a plan of its customer, or give the session back with ``None``."""
    with transaction.atomic():
        current = (Booking.objects.select_for_update(of=("self",))
                   .select_related("company", "branch", "service", "customer", "worker",
                                   "customer_package", "recurrence_series")
                   .get(pk=booking.pk))
        previous = current.customer_package
        if previous == customer_package:
            return current
        if current.status == Booking.Status.CANCELED:
            raise InvalidBookingState("La cita está cancelada; su sesión ya volvió al plan.")
        from apps.sales.models import BookingCommission
        if BookingCommission.objects.filter(booking=current).exists():
            raise InvalidBookingState(
                "La comisión de esta cita ya se calculó; no se puede cambiar el plan."
            )
        if customer_package is not None:
            from apps.sales.booking_payments import booking_paid_total
            if booking_paid_total(current):
                raise InvalidBookingState(
                    "Esta reserva tiene pagos registrados. Quítalos antes de usar un plan."
                )
            customer_package = reserve_package_session(
                customer_package=customer_package, company=current.company,
                customer=current.customer, service=current.service,
                day=_local_day(current.branch, current.start_at),
            )
        current.customer_package = customer_package
        current.save(update_fields=["customer_package", "updated_at"])
        record_event(
            company=current.company, actor=actor, instance=current,
            action="booking.package_used" if customer_package else "booking.package_returned",
            metadata={"previous": str(previous.id) if previous else None,
                      "customer_package": str(customer_package.id) if customer_package else None},
        )
    return current


def resolve_public_customer(*, company, first_name, last_name="", email="", phone=""):
    normalized = email.strip()
    customer = (Customer.objects.filter(company=company, email__iexact=normalized)
                .order_by("created_at").first())
    if customer:
        if not customer.active:
            raise ValidationError({"email": "El cliente está inactivo; contacta a la empresa."})
        return customer
    return Customer.objects.create(
        company=company, first_name=first_name.strip(), last_name=last_name.strip(),
        email=normalized, phone=phone.strip(),
    )
