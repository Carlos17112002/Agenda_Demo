"""Tips left for the worker who attended a booking."""

from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.audit.services import record_event
from apps.bookings.models import Booking

from .errors import SalesError
from .models import PaymentRecord, Tip, TipDelivery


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
        if tip.delivery_id:
            raise SalesError(
                "Esta propina ya se entregó. Deshaz primero la entrega en Comisiones.",
            )
        tip.status = Tip.Status.CANCELED
        tip.canceled_at = timezone.now()
        tip.save(update_fields=["status", "canceled_at", "updated_at"])
        record_event(
            company=tip.company, actor=actor, action="tip.canceled", instance=tip,
            metadata={"booking_id": str(tip.booking_id), "amount": str(tip.amount)},
        )
    return tip


def deliver_tips(*, company, tips, worker, expected, actor=None):
    """Mark as handed over what the business owes ``worker`` among ``tips``.

    ``expected`` is the amount the person saw: if tips were added or removed since,
    nothing is saved, so the record always matches the money handed over.
    """
    with transaction.atomic():
        pending = list(
            tips.filter(worker=worker, status=Tip.Status.ACTIVE, delivery__isnull=True)
            .exclude(method=PaymentRecord.Method.CASH)
            .order_by("id").select_for_update(of=("self",))
        )
        total = sum((tip.amount for tip in pending), Decimal("0"))
        if not pending:
            raise SalesError("Este trabajador no tiene propinas por entregar en el período.")
        if total != expected:
            raise SalesError("Las propinas cambiaron. Revisa el monto e inténtalo de nuevo.")
        delivery = TipDelivery.objects.create(
            company=company, worker=worker, amount=total,
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
        )
        Tip.objects.filter(pk__in=[tip.pk for tip in pending]).update(
            delivery=delivery, updated_at=timezone.now(),
        )
        record_event(
            company=company, actor=actor, action="tip.delivered", instance=delivery,
            metadata={"worker_id": str(worker.id), "amount": str(total), "tips": len(pending)},
        )
    return delivery


def undo_tip_delivery(*, company, delivery_id, denied_branches=(), actor=None):
    with transaction.atomic():
        delivery = TipDelivery.objects.select_for_update().filter(
            pk=delivery_id, company=company,
        ).first()
        if delivery is None or delivery.tips.filter(branch_id__in=denied_branches).exists():
            raise NotFound("La entrega no existe o ya se deshizo.")
        record_event(
            company=company, actor=actor, action="tip.delivery_undone", instance=delivery,
            metadata={"worker_id": str(delivery.worker_id), "amount": str(delivery.amount)},
        )
        delivery.tips.update(delivery=None, updated_at=timezone.now())
        delivery.delete()
