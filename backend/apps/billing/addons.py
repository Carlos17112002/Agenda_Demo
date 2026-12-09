from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.services import record_event
from .gateway import GatewayError, get_gateway
from .gating import current_payment_method, current_subscription
from .models import (
    AddonCheckout, BillingAddon, BillingPaymentMethod, Plan, Subscription,
    SubscriptionAddon,
)
from .models import add_billing_period
from .payment_methods import _owner_email
from .services import record_addon_proration

MAX_ADDON_PURCHASE_QUANTITY = 50


def _period_multiplier(subscription):
    return 12 if subscription.plan.billing_period == Plan.BillingPeriod.YEARLY else 1


def recurring_addon_total(subscription, *, quantity_overrides=None):
    quantity_overrides = quantity_overrides or {}
    rows = SubscriptionAddon.objects.filter(
        subscription=subscription,
    ).select_related("addon")
    total = Decimal("0")
    multiplier = _period_multiplier(subscription)
    for row in rows:
        quantity = quantity_overrides.get(
            row.pk, row.quantity - row.cancel_at_renewal_quantity,
        )
        total += row.unit_monthly_price * quantity * multiplier
    return total


def recurring_subscription_total(subscription, *, extra_addon=None):
    total = subscription.plan.price + recurring_addon_total(subscription)
    if extra_addon:
        addon, quantity, unit_price = extra_addon
        total += unit_price * quantity * _period_multiplier(subscription)
    return total


def recurring_invoice_items(subscription):
    multiplier = _period_multiplier(subscription)
    items = [{
        "description": f"Suscripción {subscription.plan.name} ({subscription.plan.billing_period})",
        "quantity": 1,
        "unit_amount": subscription.plan.price,
        "total": subscription.plan.price,
    }]
    rows = SubscriptionAddon.objects.filter(
        subscription=subscription,
    ).select_related("addon").order_by("addon__code", "unit_monthly_price")
    grouped = {}
    for row in rows:
        quantity = row.quantity - row.cancel_at_renewal_quantity
        if not quantity:
            continue
        key = (row.addon_id, row.unit_monthly_price)
        grouped.setdefault(key, {"addon": row.addon, "quantity": 0, "unit_price": row.unit_monthly_price})
        grouped[key]["quantity"] += quantity
    for detail in grouped.values():
        unit_amount = detail["unit_price"] * multiplier
        items.append({
            "description": f"{detail['addon'].name} ({subscription.plan.billing_period})",
            "quantity": detail["quantity"],
            "unit_amount": unit_amount,
            "total": unit_amount * detail["quantity"],
        })
    return items


def _purchase_period(subscription, now):
    authorized_during_trial = (
        subscription.current_period_start
        and subscription.current_period_end
        and subscription.current_period_start == subscription.current_period_end
        and subscription.trial_ends_at == subscription.current_period_end
    )
    if subscription.status == Subscription.Status.TRIALING or authorized_during_trial:
        period_end = (
            subscription.trial_ends_at
            if subscription.status == Subscription.Status.TRIALING
            else subscription.current_period_end
        )
        if not period_end or period_end <= now:
            raise ValidationError({"detail": "El período de prueba ya finalizó."})
        full_period_end = add_billing_period(now, subscription.plan.billing_period)
        full_period_seconds = (full_period_end - now).total_seconds()
        return now, period_end, min(1.0, (period_end - now).total_seconds() / full_period_seconds)

    period_start = subscription.current_period_start
    period_end = subscription.current_period_end
    if not period_start or not period_end or period_end <= now or period_end <= period_start:
        raise ValidationError({"detail": "No se puede calcular el prorrateo del período actual."})
    return period_start, period_end, (period_end - now).total_seconds() / (
        period_end - period_start
    ).total_seconds()


def calculate_proration(unit_monthly_price, quantity, fraction, multiplier):
    amount = unit_monthly_price * quantity * multiplier * Decimal(str(fraction))
    return amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _company_payment_method(company):
    method = current_payment_method(company)
    if method is None or method.status != BillingPaymentMethod.Status.AUTHORIZED:
        raise ValidationError({
            "detail": "Registra o actualiza una tarjeta autorizada antes de comprar cupos extra.",
        })
    return method


def create_addon_checkout(company, addon_code, quantity, *, actor):
    if quantity < 1 or quantity > MAX_ADDON_PURCHASE_QUANTITY:
        raise ValidationError({
            "quantity": f"Elige entre 1 y {MAX_ADDON_PURCHASE_QUANTITY} cupos.",
        })
    subscription = current_subscription(company)
    if subscription is None or subscription.ended_at or not subscription.is_usable():
        raise ValidationError({"detail": "La suscripción no está vigente."})
    if company.billing_exempt:
        raise ValidationError({
            "detail": "Esta empresa tiene una cortesía de facturación y no puede comprar complementos.",
        })
    _company_payment_method(company)
    addon = BillingAddon.objects.filter(code=addon_code, active=True).first()
    if addon is None:
        raise ValidationError({"addon": "El complemento no está disponible."})
    if subscription.feature_limit(addon.code) is None:
        raise ValidationError({
            "addon": "El plan no tiene un límite para este tipo de cupo.",
        })
    if addon.currency != subscription.plan.currency:
        raise ValidationError({
            "addon": "La moneda del complemento debe coincidir con la moneda del plan.",
        })

    now = timezone.now()
    period_start, period_end, fraction = _purchase_period(subscription, now)
    multiplier = _period_multiplier(subscription)
    proration = calculate_proration(addon.monthly_price, quantity, fraction, multiplier)
    if proration <= 0:
        raise ValidationError({"quantity": "El prorrateo calculado debe ser mayor que cero."})

    checkout = AddonCheckout.objects.create(
        company=company,
        subscription=subscription,
        addon=addon,
        quantity=quantity,
        unit_monthly_price=addon.monthly_price,
        prorated_amount=proration,
        currency=addon.currency,
        period_start=now,
        period_end=period_end,
        created_by=actor,
    )
    back_url = f"{settings.AGENDA_WEB_BASE_URL}/facturacion?complemento={checkout.pk}"
    notification_url = (
        f"{settings.PUBLIC_BASE_URL}/api/v1/billing/mercadopago/webhook/"
    )
    try:
        session = get_gateway().create_addon_checkout(
            company=company,
            checkout=checkout,
            addon=addon,
            back_url=back_url,
            notification_url=notification_url,
            payer_email=_owner_email(company),
        )
    except GatewayError:
        checkout.status = AddonCheckout.Status.FAILED
        checkout.save(update_fields=["status"])
        raise
    checkout.provider_reference = session.reference
    checkout.save(update_fields=["provider_reference"])
    record_event(
        company=company,
        actor=actor,
        action="billing.addon_checkout_started",
        instance=checkout,
        metadata={
            "addon": addon.code,
            "quantity": quantity,
            "prorated_amount": str(proration),
            "currency": addon.currency,
        },
    )
    return {
        "checkout_id": str(checkout.pk),
        "checkout_url": session.checkout_url,
        "addon": addon.code,
        "quantity": quantity,
        "prorated_amount": str(proration),
        "recurring_addition": str(
            addon.monthly_price * quantity * multiplier,
        ),
        "currency": addon.currency,
        "period_end": period_end.isoformat(),
    }


@transaction.atomic
def process_addon_payment(remote_payment):
    if not remote_payment.external_reference:
        return False
    try:
        checkout = (AddonCheckout.objects.select_for_update()
                    .select_related("company", "subscription__plan", "addon")
                    .get(pk=remote_payment.external_reference))
    except (AddonCheckout.DoesNotExist, ValueError):
        return False
    if checkout.status == AddonCheckout.Status.PAID:
        return False
    if checkout.status != AddonCheckout.Status.PENDING:
        return False
    if remote_payment.status != "approved":
        if remote_payment.status == "rejected":
            checkout.status = AddonCheckout.Status.FAILED
            checkout.save(update_fields=["status"])
        return False
    if (
        remote_payment.amount != checkout.prorated_amount
        or remote_payment.currency != checkout.currency
    ):
        raise GatewayError("El pago del complemento no coincide con el monto esperado.")

    subscription = Subscription.objects.select_for_update().select_related(
        "plan",
    ).get(pk=checkout.subscription_id)
    method = current_payment_method(checkout.company)
    if method is None or method.status != BillingPaymentMethod.Status.AUTHORIZED:
        raise GatewayError(
            "La suscripción no tiene una tarjeta autorizada para activar el cobro recurrente."
        )
    amount = recurring_subscription_total(
        subscription,
        extra_addon=(checkout.addon, checkout.quantity, checkout.unit_monthly_price),
    )
    get_gateway().update_preapproval_amount(method.provider_reference, amount)

    row = SubscriptionAddon.objects.create(
        company=checkout.company,
        subscription=subscription,
        addon=checkout.addon,
        quantity=checkout.quantity,
        unit_monthly_price=checkout.unit_monthly_price,
    )
    record_addon_proration(
        subscription,
        checkout=checkout,
        reference=remote_payment.reference,
        paid_at=remote_payment.paid_at,
    )
    checkout.status = AddonCheckout.Status.PAID
    checkout.payment_reference = remote_payment.reference
    checkout.paid_at = remote_payment.paid_at
    checkout.save(update_fields=["status", "payment_reference", "paid_at"])
    record_event(
        company=checkout.company,
        actor=None,
        action="billing.addon_activated",
        instance=row,
        metadata={
            "addon": checkout.addon.code,
            "quantity": checkout.quantity,
            "payment_reference": remote_payment.reference,
        },
    )
    return True


@transaction.atomic
def cancel_addon_quantity(company, addon_code, quantity, *, actor):
    if quantity < 1 or quantity > MAX_ADDON_PURCHASE_QUANTITY:
        raise ValidationError({
            "quantity": f"Elige entre 1 y {MAX_ADDON_PURCHASE_QUANTITY} cupos.",
        })
    subscription = Subscription.objects.select_for_update().select_related("plan").filter(
        company=company, ended_at__isnull=True,
    ).first()
    if subscription is None:
        raise ValidationError({"detail": "La empresa no tiene una suscripción vigente."})
    _company_payment_method(company)
    addon = BillingAddon.objects.filter(code=addon_code, active=True).first()
    if addon is None:
        raise ValidationError({"addon": "El complemento no está disponible."})
    rows = list(SubscriptionAddon.objects.select_for_update().filter(
        subscription=subscription, addon=addon,
    ).order_by("created_at", "pk"))
    remaining = quantity
    overrides = {}
    for row in rows:
        available = row.quantity - row.cancel_at_renewal_quantity
        cancel_count = min(available, remaining)
        overrides[row.pk] = row.quantity - row.cancel_at_renewal_quantity - cancel_count
        remaining -= cancel_count
        if remaining == 0:
            break
    if remaining:
        raise ValidationError({"quantity": "No tienes esa cantidad de cupos adicionales activos."})

    from apps.tenancy.models import Branch
    from apps.workforce.models import WorkerProfile

    limit = subscription.plan.features.filter(
        code=addon_code, enabled=True,
    ).values_list("limit_value", flat=True).first()
    if limit is not None:
        new_addon_total = sum(overrides.values()) + sum(
            row.quantity - row.cancel_at_renewal_quantity
            for row in rows if row.pk not in overrides
        )
        used = (
            Branch.objects.filter(company=company, active=True).count()
            if addon_code == BillingAddon.Code.BRANCHES
            else WorkerProfile.objects.filter(company=company, active=True).count()
        )
        if used > limit + new_addon_total:
            raise ValidationError({
                "quantity": (
                    "Desactiva primero sucursales o trabajadores para que el cupo del plan "
                    "alcance cuando se retire este complemento."
                ),
            })

    method = _company_payment_method(company)
    total = subscription.plan.price
    multiplier = _period_multiplier(subscription)
    for row in rows:
        total += row.unit_monthly_price * overrides.get(
            row.pk, row.quantity - row.cancel_at_renewal_quantity,
        ) * multiplier
    get_gateway().update_preapproval_amount(method.provider_reference, total)
    for row in rows:
        new_quantity = overrides.get(row.pk)
        if new_quantity is None:
            continue
        row.cancel_at_renewal_quantity = row.quantity - new_quantity
        row.save(update_fields=["cancel_at_renewal_quantity", "updated_at"])
    record_event(
        company=company,
        actor=actor,
        action="billing.addon_cancellation_scheduled",
        instance=subscription,
        metadata={"addon": addon_code, "quantity": quantity},
    )
    return {
        "addon": addon_code,
        "cancelled_at_renewal": quantity,
        "recurring_total": str(total),
    }


def billing_addon_snapshot(company):
    subscription = current_subscription(company)
    if subscription is None:
        return {"addons": [], "pending_checkouts": []}
    quantities = {}
    for row in SubscriptionAddon.objects.filter(
        subscription=subscription,
    ).select_related("addon"):
        detail = quantities.setdefault(row.addon.code, {
            "code": row.addon.code,
            "name": row.addon.name,
            "quantity": 0,
            "cancel_at_renewal_quantity": 0,
            "monthly_price": str(row.unit_monthly_price),
            "currency": row.addon.currency,
        })
        detail["quantity"] += row.quantity
        detail["cancel_at_renewal_quantity"] += row.cancel_at_renewal_quantity
    addons = BillingAddon.objects.filter(active=True).order_by("code")
    result = []
    for addon in addons:
        detail = quantities.get(addon.code, {
            "code": addon.code,
            "name": addon.name,
            "quantity": 0,
            "cancel_at_renewal_quantity": 0,
            "monthly_price": str(addon.monthly_price),
            "currency": addon.currency,
        })
        detail["unit_price_for_new_purchase"] = str(addon.monthly_price)
        detail["active"] = addon.active
        result.append(detail)
    checkouts = AddonCheckout.objects.filter(
        company=company, subscription=subscription,
    ).order_by("-created_at")[:10]
    return {
        "addons": result,
        "pending_checkouts": [
            {
                "id": str(row.pk),
                "addon": row.addon.code,
                "status": row.status,
                "quantity": row.quantity,
                "prorated_amount": str(row.prorated_amount),
                "currency": row.currency,
                "created_at": row.created_at.isoformat(),
            }
            for row in checkouts
        ],
    }


def apply_addon_renewals(subscription):
    rows = SubscriptionAddon.objects.select_for_update().filter(
        subscription=subscription, cancel_at_renewal_quantity__gt=0,
    )
    for row in rows:
        row.quantity -= row.cancel_at_renewal_quantity
        row.cancel_at_renewal_quantity = 0
        if row.quantity == 0:
            row.delete()
        else:
            row.save(update_fields=[
                "quantity", "cancel_at_renewal_quantity", "updated_at",
            ])
