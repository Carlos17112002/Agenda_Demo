"""Money received for a booking: deposits first, then the rest.

Each booking has at most one active sale. It stays as a draft while something is owed and is
completed with the last payment, so sales reports count it once and the cash drawer counts
every payment on the day it was received.
"""

from decimal import Decimal

from django.db import transaction
from rest_framework.exceptions import NotFound, ValidationError

from apps.audit.services import record_event
from apps.bookings.models import Booking

from .errors import InvalidSaleState
from .models import PaymentRecord, Sale, SaleLine
from .services import (
    _ensure_refundable,
    _lock_open_session,
    _open_drawer,
    _refund,
    cancel_sale,
    complete_sale,
)


def active_booking_sale(booking):
    return Sale.objects.filter(booking=booking).exclude(status=Sale.Status.CANCELED).first()


def booking_paid_total(booking):
    sale = active_booking_sale(booking)
    return sale.paid_total if sale is not None else Decimal("0")


def booking_payment_summary(booking):
    sale = active_booking_sale(booking)
    total = sale.total if sale is not None else booking.price
    paid = sale.paid_total if sale is not None else Decimal("0")
    payments = [] if sale is None else list(
        sale.payments.filter(status=PaymentRecord.Status.COMPLETED)
        .select_related("sale", "cash_session", "created_by").order_by("created_at")
    )
    return {
        "sale_number": sale.number if sale is not None else None,
        # A kept deposit lowers the line itself, which a discount never does.
        "kept": (sale is not None and sale.status == Sale.Status.COMPLETED
                 and sale.subtotal < booking.price),
        "total": total, "paid": paid, "balance": total - paid, "payments": payments,
    }


def _lock_booking(booking):
    return (Booking.objects.select_for_update(of=("self",))
            .select_related("company", "branch", "customer", "service").get(pk=booking.pk))


def _create_booking_sale(booking, user):
    # Built from the booking, not the catalog: its price was agreed when it was scheduled and
    # the service may have been deactivated since.
    sale = Sale.objects.create(
        company=booking.company, branch=booking.branch, customer=booking.customer,
        booking=booking, notes=f"Reserva {booking.public_code}", created_by=user,
    )
    SaleLine.objects.create(
        company=booking.company, sale=sale, kind=SaleLine.Kind.SERVICE,
        service=booking.service, description=booking.service_name,
        quantity=Decimal("1"), unit_price=booking.price,
    )
    return sale


def record_booking_payment(*, booking, method, amount, reference="", actor=None):
    user = actor if getattr(actor, "is_authenticated", False) else None
    with transaction.atomic():
        current = _lock_booking(booking)
        if current.status == Booking.Status.CANCELED:
            raise InvalidSaleState("La reserva está cancelada; no admite nuevos pagos.")
        if current.customer_package_id is not None:
            raise InvalidSaleState("Esta reserva ya está pagada con un plan de sesiones.")
        sale = active_booking_sale(current)
        if sale is None:
            if current.price <= 0:
                raise InvalidSaleState("Esta reserva no tiene un precio por cobrar.")
            sale = _create_booking_sale(current, user)
        else:
            sale = Sale.objects.select_for_update().get(pk=sale.pk)
        balance = sale.balance
        if sale.status != Sale.Status.DRAFT or balance <= 0:
            raise InvalidSaleState("Esta reserva ya está pagada.")
        if amount > balance:
            raise ValidationError({
                "amount": f"El monto supera lo que falta por pagar ({balance:.0f}).",
            })
        session = None
        if method == PaymentRecord.Method.CASH:
            session = _open_drawer(current.company, current.branch)
        if amount == balance:
            complete_sale(sale=sale, actor=actor, payments=[{
                "method": method, "amount": amount, "reference": reference,
                "cash_session": session,
            }])
        else:
            if session is not None:
                session = _lock_open_session(session, current.company, current.branch)
            PaymentRecord.objects.create(
                company=current.company, sale=sale, cash_session=session, method=method,
                amount=amount, reference=reference, created_by=user,
            )
        record_event(
            company=current.company, actor=actor, action="booking.payment_recorded",
            instance=current, metadata={"sale_id": str(sale.id), "method": method,
                                        "amount": str(amount), "balance": str(balance - amount)},
        )
    return current


def keep_booking_deposit(*, booking, actor=None):
    """Turn the deposit of a customer who canceled or did not come into income."""
    with transaction.atomic():
        current = _lock_booking(booking)
        if current.status not in (Booking.Status.CANCELED, Booking.Status.NO_SHOW):
            raise InvalidSaleState(
                "Solo se conserva el abono de una reserva cancelada o con inasistencia."
            )
        sale = active_booking_sale(current)
        if sale is not None:
            sale = Sale.objects.select_for_update().get(pk=sale.pk)
        if sale is None or sale.status != Sale.Status.DRAFT or sale.paid_total <= 0:
            raise InvalidSaleState("Esta reserva no tiene un abono por conservar.")
        paid = sale.paid_total
        # The sale is worth what was received; a discount would distort the reports.
        sale.lines.update(
            unit_price=paid, description=f"Abono no devuelto: {current.service_name}"[:180],
        )
        sale.discount = Decimal("0")
        sale.save(update_fields=["discount", "updated_at"])
        complete_sale(sale=sale, payments=[], actor=actor)
        record_event(
            company=current.company, actor=actor, action="booking.deposit_kept",
            instance=current, metadata={"sale_id": str(sale.id), "amount": str(paid)},
        )
    return current


def undo_booking_payment(*, booking, payment_id, reason="", actor=None):
    """Take one payment back; without any other payment the sale is canceled too."""
    with transaction.atomic():
        current = _lock_booking(booking)
        sale = active_booking_sale(current)
        if sale is None:
            raise NotFound("El pago no existe o ya se quitó.")
        sale = Sale.objects.select_for_update().get(pk=sale.pk)
        payments = list(sale.payments.filter(status=PaymentRecord.Status.COMPLETED))
        payment = next((item for item in payments if item.pk == payment_id), None)
        if payment is None:
            raise NotFound("El pago no existe o ya se quitó.")
        _ensure_refundable(
            payment, "Este pago en efectivo es de una caja ya cerrada; no se puede quitar.",
        )
        if len(payments) == 1:
            cancel_sale(sale=sale, actor=actor, reason=reason or "Se quitó el pago de la reserva.")
        else:
            _refund(payment)
            if sale.status == Sale.Status.COMPLETED:
                sale.status = Sale.Status.DRAFT
                sale.completed_at = None
                sale.save(update_fields=["status", "completed_at", "updated_at"])
                sale.lines.update(unit_price=current.price, description=current.service_name)
        record_event(
            company=current.company, actor=actor, action="booking.payment_undone",
            instance=current, metadata={"sale_id": str(sale.id), "payment_id": str(payment.id),
                                        "amount": str(payment.amount), "reason": reason},
        )
    return current
