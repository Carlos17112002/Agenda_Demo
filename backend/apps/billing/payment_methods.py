from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_event

from .gateway import GatewayError, get_gateway
from .gating import current_payment_method, current_subscription
from .models import BillingPaymentMethod, Payment, Subscription
from .notifications import (
    send_card_registered_email, send_payment_failed_email,
    send_payment_received_email,
)
from .services import (
    InvalidSubscriptionState, cancel_subscription, open_subscription,
    record_payment, start_subscription,
)

REMOTE_STATUS = {
    "authorized": BillingPaymentMethod.Status.AUTHORIZED,
    "paused": BillingPaymentMethod.Status.PAUSED,
    "cancelled": BillingPaymentMethod.Status.CANCELLED,
    "pending": BillingPaymentMethod.Status.PENDING,
}


def _back_url():
    return f"{settings.AGENDA_WEB_BASE_URL}/facturacion?retorno=1"


def _owner_email(company):
    membership = (company.memberships.filter(role="owner", active=True)
                  .select_related("user").first())
    return membership.user.email if membership else ""


def _cancel_pending_checkouts(company, gateway):
    pending_methods = BillingPaymentMethod.objects.filter(
        company=company,
        status=BillingPaymentMethod.Status.PENDING,
    )
    for method in pending_methods:
        gateway.cancel_preapproval(method.provider_reference)
        method.status = BillingPaymentMethod.Status.CANCELLED
        method.raw = {}
        method.save(update_fields=["status", "raw", "updated_at"])


def start_checkout(company, *, actor=None):
    from .addons import recurring_subscription_total

    subscription = open_subscription(company)
    if subscription is None:
        last = (Subscription.objects.filter(company=company).select_related("plan")
                .order_by("-started_at").first())
        if last is None:
            raise InvalidSubscriptionState("La empresa no tiene un plan asignado.")
        subscription = start_subscription(
            company, last.plan, trial_days=0, actor=actor,
        )
    gateway = get_gateway()
    current_method = current_payment_method(company)
    _cancel_pending_checkouts(company, gateway)
    now = timezone.now()
    trial_active = (
        subscription.status == Subscription.Status.TRIALING
        and subscription.trial_ends_at
        and subscription.trial_ends_at > now
    )
    if current_method and current_method.next_payment_at:
        start_at = max(current_method.next_payment_at, now + timedelta(minutes=5))
    else:
        start_at = subscription.trial_ends_at if trial_active else now + timedelta(minutes=5)
    session = gateway.create_preapproval(
        company=company,
        plan=subscription.plan,
        start_at=start_at,
        back_url=_back_url(),
        payer_email=_owner_email(company),
        transaction_amount=recurring_subscription_total(subscription),
    )
    method = BillingPaymentMethod.objects.create(
        company=company,
        provider_reference=session.reference,
        next_payment_at=start_at,
        payer_email=_owner_email(company),
    )
    record_event(
        company=company, actor=actor, action="billing.checkout_started",
        instance=method, metadata={"reference": session.reference},
    )
    return {"checkout_url": session.checkout_url, "reference": session.reference}


def _activate_after_authorization(company):
    subscription = open_subscription(company, for_update=True)
    if subscription is None:
        return None
    now = timezone.now()
    if (subscription.status == Subscription.Status.TRIALING
            and subscription.trial_ends_at
            and subscription.trial_ends_at > now):
        subscription.status = Subscription.Status.ACTIVE
        subscription.current_period_start = subscription.trial_ends_at
        subscription.current_period_end = subscription.trial_ends_at
    else:
        subscription.status = Subscription.Status.PAST_DUE
        subscription.current_period_start = now
        subscription.current_period_end = now
    subscription.save(update_fields=[
        "status", "current_period_start", "current_period_end", "updated_at",
    ])
    return subscription


def _save_remote_status(method, remote, next_status):
    method.status = next_status
    method.next_payment_at = remote.next_payment_at or method.next_payment_at
    method.payer_email = remote.payer_email or method.payer_email
    method.card_brand = remote.card_brand or method.card_brand
    method.card_last4 = remote.card_last4 or method.card_last4
    method.last_synced_at = timezone.now()
    method.raw = {}
    method.save(update_fields=[
        "status", "next_payment_at", "payer_email", "card_brand", "card_last4",
        "last_synced_at", "raw", "updated_at",
    ])


def _apply_remote_status(method, remote):
    previous = method.status
    next_status = REMOTE_STATUS.get(remote.status, method.status)
    if next_status == BillingPaymentMethod.Status.AUTHORIZED and previous != next_status:
        with transaction.atomic():
            gateway = get_gateway()
            replaced_methods = BillingPaymentMethod.objects.select_for_update().filter(
                company=method.company,
                status__in=[
                    BillingPaymentMethod.Status.AUTHORIZED,
                    BillingPaymentMethod.Status.PAUSED,
                ],
            ).exclude(pk=method.pk)
            for existing in replaced_methods:
                try:
                    gateway.cancel_preapproval(existing.provider_reference)
                except GatewayError as replacement_error:
                    try:
                        gateway.cancel_preapproval(method.provider_reference)
                    except GatewayError as cleanup_error:
                        raise GatewayError(
                            "No se pudo confirmar la cancelación de la tarjeta anterior "
                            "ni de la nueva. Contacta soporte antes del próximo cobro."
                        ) from cleanup_error
                    raise replacement_error
                existing.status = BillingPaymentMethod.Status.CANCELLED
                existing.raw = {}
                existing.save(update_fields=["status", "raw", "updated_at"])
            _save_remote_status(method, remote, next_status)
    else:
        _save_remote_status(method, remote, next_status)
    if (method.status == BillingPaymentMethod.Status.AUTHORIZED
            and previous != BillingPaymentMethod.Status.AUTHORIZED):
        _activate_after_authorization(method.company)
        send_card_registered_email(method.company)
        record_event(
            company=method.company, actor=None, action="billing.method_authorized",
            instance=method, metadata={"reference": method.provider_reference},
        )


def refresh_payment_method(company):
    method = (BillingPaymentMethod.objects.filter(company=company)
              .order_by("-created_at").first())
    if method is None:
        return None
    if method.status != BillingPaymentMethod.Status.CANCELLED:
        _apply_remote_status(method, get_gateway().get_preapproval(method.provider_reference))
    return method


def sync_method_amount(company):
    method = current_payment_method(company)
    subscription = current_subscription(company)
    if method is None or subscription is None:
        return False
    from .addons import recurring_subscription_total

    try:
        get_gateway().update_preapproval_amount(
            method.provider_reference, recurring_subscription_total(subscription),
        )
    except GatewayError:
        return False
    return True


def _mark_payment_failed(company):
    subscription = open_subscription(company, for_update=True)
    if subscription is None or subscription.status == Subscription.Status.PAST_DUE:
        return
    subscription.status = Subscription.Status.PAST_DUE
    subscription.save(update_fields=["status", "updated_at"])
    record_event(
        company=company, actor=None, action="billing.payment_failed",
        instance=subscription, metadata={"plan": subscription.plan.code},
    )
    send_payment_failed_email(company)


def record_gateway_payment(company, remote_payment):
    if Payment.objects.filter(
        company=company, reference=remote_payment.reference,
        status=Payment.Status.COMPLETED,
    ).exists():
        return False
    subscription = open_subscription(company)
    if subscription is None:
        return False
    from .addons import apply_addon_renewals, recurring_invoice_items

    line_items = recurring_invoice_items(subscription)
    payment = record_payment(
        subscription,
        amount=remote_payment.amount,
        method=Payment.Method.CARD,
        reference=remote_payment.reference,
        paid_at=remote_payment.paid_at,
        description=f"Suscripción {subscription.plan.name}",
        line_items=line_items,
    )
    apply_addon_renewals(subscription)
    invoice = payment.invoices.first()
    if invoice is not None:
        send_payment_received_email(company, payment, invoice)
    return True


def reconcile_method(method):
    if method.status == BillingPaymentMethod.Status.CANCELLED:
        return 0
    gateway = get_gateway()
    _apply_remote_status(method, gateway.get_preapproval(method.provider_reference))
    if method.status not in {
        BillingPaymentMethod.Status.AUTHORIZED,
        BillingPaymentMethod.Status.PAUSED,
    }:
        return 0
    recorded = 0
    for remote_payment in gateway.list_payments(method.provider_reference):
        if remote_payment.status == "approved":
            if record_gateway_payment(method.company, remote_payment):
                recorded += 1
        elif remote_payment.status == "rejected":
            _mark_payment_failed(method.company)
    return recorded


def maybe_reconcile(company, min_age_minutes=None):
    minutes = (
        settings.BILLING_RECONCILE_INTERVAL_MINUTES
        if min_age_minutes is None else min_age_minutes
    )
    method = (BillingPaymentMethod.objects.filter(
        company=company,
        status__in=[
            BillingPaymentMethod.Status.AUTHORIZED,
            BillingPaymentMethod.Status.PAUSED,
        ],
    ).order_by("-created_at").first())
    if method is None:
        return False
    if (method.last_synced_at
            and method.last_synced_at > timezone.now() - timedelta(minutes=minutes)):
        return False
    try:
        reconcile_method(method)
    except GatewayError:
        return False
    return True


def cancel_payment_method(company, *, actor=None):
    gateway = get_gateway()
    _cancel_pending_checkouts(company, gateway)
    method = current_payment_method(company)
    if method is None:
        return None
    gateway.cancel_preapproval(method.provider_reference)
    method.status = BillingPaymentMethod.Status.CANCELLED
    method.last_synced_at = timezone.now()
    method.raw = {}
    method.save(update_fields=["status", "raw", "last_synced_at", "updated_at"])
    subscription = current_subscription(company)
    if subscription is not None:
        cancel_subscription(subscription, immediate=False, actor=actor)
    record_event(
        company=company, actor=actor, action="billing.method_cancelled",
        instance=method, metadata={"reference": method.provider_reference},
    )
    return method
