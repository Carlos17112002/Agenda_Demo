from django.core.management.base import BaseCommand

from apps.billing.gateway import GatewayError
from apps.billing.models import BillingPaymentMethod
from apps.billing.payment_methods import reconcile_method


class Command(BaseCommand):
    help = "Concilia los métodos de pago autorizados con Mercado Pago."

    def handle(self, *args, **options):
        methods = BillingPaymentMethod.objects.filter(
            status__in=[
                BillingPaymentMethod.Status.AUTHORIZED,
                BillingPaymentMethod.Status.PAUSED,
            ],
        ).select_related("company")
        checked = 0
        recorded = 0
        for method in methods:
            checked += 1
            try:
                recorded += reconcile_method(method)
            except GatewayError as exc:
                self.stderr.write(f"{method.provider_reference}: {exc}")
        self.stdout.write(
            f"{checked} método(s) revisado(s), {recorded} pago(s) registrado(s)."
        )
