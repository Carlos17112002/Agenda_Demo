from rest_framework.exceptions import APIException

from .models import PlanFeature, Subscription


class SubscriptionInactive(APIException):
    status_code = 402
    default_detail = "La suscripción de la empresa no está vigente."
    default_code = "subscription_inactive"


class PlanFeatureUnavailable(APIException):
    status_code = 403
    default_detail = "El plan actual no incluye este módulo."
    default_code = "plan_feature_unavailable"


class PlanLimitReached(APIException):
    status_code = 402
    default_detail = "Se alcanzó el límite del plan actual."
    default_code = "plan_limit_reached"


class PaymentMethodRequired(APIException):
    status_code = 402
    default_detail = "Registra un método de pago para usar la empresa."
    default_code = "payment_method_required"

    def __init__(self, module_label=None):
        if module_label is None:
            super().__init__()
        else:
            super().__init__(f"Registra una tarjeta para seguir usando {module_label}.")


MODULE_FEATURES = {
    "bookings": PlanFeature.Code.BOOKINGS,
    "customers": PlanFeature.Code.CUSTOMERS,
    "catalog": PlanFeature.Code.CATALOG,
    "workforce": PlanFeature.Code.WORKFORCE,
    "inventory": PlanFeature.Code.INVENTORY,
    "purchases": PlanFeature.Code.INVENTORY,
    "sales": PlanFeature.Code.SALES,
    "cash": PlanFeature.Code.SALES,
    "expenses": PlanFeature.Code.SALES,
    "payments": PlanFeature.Code.SALES,
    "reports": PlanFeature.Code.REPORTS,
}

LIMIT_LABELS = {
    PlanFeature.Code.BRANCHES: "sucursales activas",
    PlanFeature.Code.WORKERS: "trabajadores activos",
}

MODULE_LABELS = {
    "bookings": "la agenda",
    "customers": "el módulo de clientes",
    "catalog": "el catálogo de servicios",
    "workforce": "el módulo de equipo",
    "inventory": "el módulo de inventario",
    "purchases": "el módulo de compras",
    "sales": "el módulo de ventas",
    "cash": "la caja",
    "expenses": "los gastos",
    "payments": "los pagos",
    "reports": "los informes",
    "branches": "las sucursales",
}


def current_subscription(company):
    return (Subscription.objects.filter(company=company, ended_at__isnull=True)
            .select_related("plan").prefetch_related("plan__features").first())


def current_payment_method(company):
    from .models import BillingPaymentMethod

    return (BillingPaymentMethod.objects.filter(
        company=company,
        status__in=[
            BillingPaymentMethod.Status.AUTHORIZED,
            BillingPaymentMethod.Status.PAUSED,
        ],
    ).order_by("-created_at").first())


def latest_payment_method(company):
    from .models import BillingPaymentMethod

    return BillingPaymentMethod.objects.filter(company=company).order_by(
        "-created_at",
    ).first()


def requires_payment_method(company, subscription=None):
    if company.billing_exempt:
        return False
    subscription = subscription or current_subscription(company)
    if subscription is None or subscription.plan.price <= 0:
        return False
    if subscription.cancel_at_period_end:
        return False
    return current_payment_method(company) is None


def enforce_tenant_billing(company, permission):
    """Subscription, plan-module and payment-method gate.

    La cortesía exime solo del cobro: la suscripción vencida y los módulos
    fuera del plan siguen aplicándose.
    """
    subscription = current_subscription(company)
    if permission.startswith("subscription."):
        return subscription
    if subscription is None:
        if Subscription.objects.filter(company=company).exists():
            raise SubscriptionInactive("La suscripción de la empresa finalizó.")
        return None
    if not subscription.is_usable():
        raise SubscriptionInactive()
    module = permission.split(".", 1)[0]
    if requires_payment_method(company, subscription):
        module_label = MODULE_LABELS.get(module, "este módulo")
        raise PaymentMethodRequired(module_label)
    feature = MODULE_FEATURES.get(module)
    if feature and not subscription.has_feature(feature):
        raise PlanFeatureUnavailable(
            f"El plan {subscription.plan.name} no incluye este módulo."
        )
    return subscription


def enforce_plan_limit(company, code, current_count, *, additional=1):
    subscription = current_subscription(company)
    if subscription is None or not subscription.is_usable():
        return
    limit = subscription.feature_limit(code)
    if limit is not None and current_count + additional > limit:
        label = LIMIT_LABELS.get(code, "registros")
        raise PlanLimitReached(
            f"El plan {subscription.plan.name} permite hasta {limit} {label}."
        )
