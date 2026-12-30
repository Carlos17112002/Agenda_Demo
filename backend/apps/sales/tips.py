"""Tips left for the worker who attended a booking."""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.audit.services import record_event
from apps.bookings.models import Booking

from .errors import SalesError
from .models import Tip


def record_tip(*, booking, method, amount, actor=None):
    with transaction.atomic():
        current = (Booking.objects.select_for_update(of=("self",))
                   .select_related("company", "branch", "worker").get(pk=booking.pk))
        if current.status in (Booking.Status.CANCELED, Booking.Status.NO_SHOW):
            raise SalesError("Una reserva cancelada o con inasistencia no admite propinas.")
        tip = Tip.objects.create(
            company=current.company, booking=current, worker=current.worker,
            branch=current.branch, method=method, amount=amount,
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
        )
        record_event(
            company=current.company, actor=actor, action="tip.recorded", instance=tip,
            metadata={"booking_id": str(current.id), "method": method, "amount": str(amount)},
        )
    return tip


def cancel_tip(*, booking, tip_id, actor=None):
    with transaction.atomic():
        tip = Tip.objects.select_for_update().filter(
            pk=tip_id, booking=booking, status=Tip.Status.ACTIVE,
        ).first()
        if tip is None:
            raise NotFound("La propina no existe o ya se quitó.")
        tip.status = Tip.Status.CANCELED
        tip.canceled_at = timezone.now()
        tip.save(update_fields=["status", "canceled_at", "updated_at"])
        record_event(
            company=tip.company, actor=actor, action="tip.canceled", instance=tip,
            metadata={"booking_id": str(tip.booking_id), "amount": str(tip.amount)},
        )
    return tip
