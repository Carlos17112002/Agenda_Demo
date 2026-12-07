from apps.tenancy.models import Branch
from apps.workforce.models import WorkerProfile

from .gating import (
    current_subscription,
    latest_payment_method,
    requires_payment_method,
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
    plan_limits = []
    if subscription and plan:
        for code, label in (
            ("branches", "Sucursales activas"),
            ("workers", "Trabajadores activos"),
        ):
            limit = subscription.feature_limit(code)
            if code == "branches":
                used = Branch.objects.filter(company=company, active=True).count()
            else:
                used = WorkerProfile.objects.filter(company=company, active=True).count()
            plan_limits.append({
                "code": code,
                "label": label,
                "limit": limit,
                "used": used,
                "remaining": None if limit is None else max(0, limit - used),
                "at_limit": limit is not None and used >= limit,
            })

    return {
        "requires_payment_method": requires_payment_method(company, subscription),
        "exempt": company.billing_exempt,
        "plan_limits": plan_limits,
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
