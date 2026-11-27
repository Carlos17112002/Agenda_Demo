from .gating import (
    current_subscription, latest_payment_method, requires_payment_method,
)


def _iso(value):
    return value.isoformat() if value else None


def billing_snapshot(company):
    subscription = current_subscription(company)
    method = latest_payment_method(company)
    plan = subscription.plan if subscription else None
    trial_active = bool(
        subscription and subscription.status == subscription.Status.TRIALING
        and subscription.trial_ends_at
    )
    next_charge = None
    if subscription and subscription.cancel_at_period_end:
        next_charge = None
    elif method and method.next_payment_at and method.status != method.Status.CANCELLED:
        next_charge = method.next_payment_at
    elif trial_active:
        next_charge = subscription.trial_ends_at
    elif subscription:
        next_charge = subscription.current_period_end
    return {
        "requires_payment_method": requires_payment_method(company, subscription),
        "exempt": company.billing_exempt,
        "plan": {
            "code": plan.code,
            "name": plan.name,
            "price": str(plan.price),
            "currency": plan.currency,
            "billing_period": plan.billing_period,
        } if plan else None,
        "subscription_status": (
            str(subscription.effective_status()) if subscription else None
        ),
        "trial_ends_at": _iso(subscription.trial_ends_at) if subscription else None,
        "next_charge_at": _iso(next_charge),
        "card_last4": (method.card_last4 or None) if method else None,
        "payment_method_status": method.status if method else None,
        "days_remaining": subscription.days_remaining() if subscription else None,
    }
