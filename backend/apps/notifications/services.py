import time
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Count, Max
from django.urls import reverse
from django.utils import timezone

from .models import Notification


SUBJECTS = {
    Notification.Kind.BOOKING_CREATED: "Reserva recibida",
    Notification.Kind.BOOKING_CONFIRMED: "Reserva confirmada",
    Notification.Kind.BOOKING_RESCHEDULED: "Reserva reprogramada",
    Notification.Kind.BOOKING_CANCELED: "Reserva cancelada",
    Notification.Kind.BOOKING_REMINDER: "Recordatorio de tu reserva",
}

REMINDER_LEAD = timedelta(hours=24)
REMINDER_WINDOW = timedelta(hours=1)
REMINDER_MIN_LEAD = timedelta(hours=2)
REMINDER_RETRY_AFTER = timedelta(minutes=30)
REMINDER_MAX_ATTEMPTS = 3


def booking_public_links(booking):
    """Cancel and reschedule links served by the public booking page."""
    page = reverse("public-booking-page-reservation", args=[booking.company.slug, booking.public_code])
    base = settings.PUBLIC_BASE_URL.rstrip("/")
    return f"{base}{page}", f"{base}{page}?reagendar=1"


def booking_confirm_link(booking):
    """Reservation page with the attendance button in focus.

    Confirming needs a tap there: mail scanners open links on their own.
    """
    return f"{booking_public_links(booking)[0]}?confirmar=1"


def _local_range(booking):
    tz = ZoneInfo(booking.branch.timezone or settings.TIME_ZONE)
    start = booking.start_at.astimezone(tz)
    end = booking.end_at.astimezone(tz)
    day = start.strftime("%d-%m-%Y")
    return f"{day} de {start:%H:%M} a {end:%H:%M} ({booking.branch.timezone})"


def _compose(booking, kind):
    subject = f"{SUBJECTS[kind]} · {booking.service_name} · {booking.company.name}"[:200]
    if kind == Notification.Kind.BOOKING_REMINDER:
        intro = f"Te recordamos tu reserva {booking.public_code} en {booking.company.name}."
    else:
        intro = f"Tu reserva {booking.public_code} en {booking.company.name} está {SUBJECTS[kind].lower()}."
    lines = [
        f"Hola {booking.customer.first_name},",
        "",
        intro,
        "",
        f"Servicio: {booking.service_name}",
        f"Profesional: {booking.worker}",
        f"Sucursal: {booking.branch.name}" + (f" — {booking.branch.address}" if booking.branch.address else ""),
        f"Fecha: {_local_range(booking)}",
        f"Duración: {booking.duration_minutes} minutos",
    ]
    if kind == Notification.Kind.BOOKING_CANCELED and booking.canceled_reason:
        lines.append(f"Motivo: {booking.canceled_reason}")
    lines.append("")
    if booking.status == booking.Status.SCHEDULED and kind != Notification.Kind.BOOKING_CANCELED:
        lines += ["Confirma tu asistencia aquí:", booking_confirm_link(booking), ""]
    if kind == Notification.Kind.BOOKING_REMINDER:
        cancel_url, reschedule_url = booking_public_links(booking)
        lines += ["¿No puedes asistir? Cancela o reagenda aquí:",
                  f"Cancelar: {cancel_url}", f"Reagendar: {reschedule_url}"]
    else:
        lines.append("Si necesitas cambiar tu reserva, contacta a la sucursal.")
    lines += ["", f"Código de reserva: {booking.public_code}"]
    return subject, "\n".join(lines)


def deliver_notification(notification_id):
    """Send a pending notification; returns whether it went out."""
    notification = Notification.objects.filter(pk=notification_id).first()
    if notification is None or notification.status != Notification.Status.PENDING:
        return False
    try:
        send_mail(notification.subject, notification.body, settings.DEFAULT_FROM_EMAIL,
                  [notification.recipient_email], fail_silently=False)
    except Exception as exc:  # delivered later by console/file backend in development
        notification.status = Notification.Status.FAILED
        notification.error = str(exc)[:500]
        notification.save(update_fields=["status", "error", "updated_at"])
        return False
    notification.status = Notification.Status.SENT
    notification.sent_at = timezone.now()
    notification.save(update_fields=["status", "sent_at", "updated_at"])
    return True


def queue_booking_notification(booking, kind, deliver=True):
    """Persist an email record and send it only after the surrounding transaction commits.

    With `deliver=False` the caller sends it.
    """
    if settings.EMAIL_DELIVERY_DISABLED:
        return None
    recipient = (booking.customer.email or "").strip()
    if not recipient:
        return None
    subject, body = _compose(booking, kind)
    notification = Notification.objects.create(
        company=booking.company, booking=booking, kind=kind,
        recipient_email=recipient, subject=subject, body=body,
    )
    if deliver:
        transaction.on_commit(lambda: deliver_notification(notification.pk))
    return notification


def _reminder_is_due(booking, now):
    """Whether this booking still needs a reminder for its current date."""
    history = Notification.objects.filter(booking=booking)
    rescheduled_at = (history.filter(kind=Notification.Kind.BOOKING_RESCHEDULED)
                      .aggregate(last=Max("created_at"))["last"])
    # A booking made on short notice was just confirmed: a reminder adds nothing.
    if (rescheduled_at or booking.created_at) > booking.start_at - REMINDER_LEAD:
        return False
    reminders = history.filter(kind=Notification.Kind.BOOKING_REMINDER)
    if rescheduled_at:
        reminders = reminders.filter(created_at__gt=rescheduled_at)
    if reminders.exclude(status=Notification.Status.FAILED).exists():
        return False
    failures = reminders.aggregate(total=Count("pk"), last=Max("created_at"))
    if failures["total"] >= REMINDER_MAX_ATTEMPTS:
        return False
    return failures["last"] is None or failures["last"] <= now - REMINDER_RETRY_AFTER


def send_due_reminders(now=None, max_seconds=None):
    """Remind once, about a day ahead, of each active booking.

    The scheduler may skip hours, so every run also catches up with bookings
    that entered the 24-25 hour window earlier, until REMINDER_MIN_LEAD before
    they start. Failed deliveries are retried by later runs. With `max_seconds`
    the run stops early and reports how many bookings are left as `remaining`.
    """
    from apps.bookings.models import Booking

    now = now or timezone.now()
    started = time.monotonic()
    candidates = list(Booking.objects.filter(
        status__in=Booking.ACTIVE_STATUSES,
        start_at__gte=now + REMINDER_MIN_LEAD, start_at__lt=now + REMINDER_LEAD + REMINDER_WINDOW,
    ).exclude(customer__email="").order_by("start_at", "pk").values_list("pk", flat=True))

    result = {"queued": 0, "skipped": 0, "failed": 0, "remaining": 0}
    for position, pk in enumerate(candidates):
        if max_seconds is not None and time.monotonic() - started >= max_seconds:
            result["remaining"] = len(candidates) - position
            break
        with transaction.atomic():
            booking = (Booking.objects.select_for_update(of=("self",))
                       .select_related("company", "branch", "customer", "worker", "service")
                       .get(pk=pk))
            notification = None
            if booking.status in Booking.ACTIVE_STATUSES and _reminder_is_due(booking, now):
                notification = queue_booking_notification(
                    booking, Notification.Kind.BOOKING_REMINDER, deliver=False,
                )
        if notification is None:
            result["skipped"] += 1
        elif deliver_notification(notification.pk):
            result["queued"] += 1
        else:
            result["failed"] += 1
    return result
