from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.billing.gateway import fake_add_payment, fake_authorize, reset_fake_state
from apps.billing.models import BillingPaymentMethod, Payment
from apps.billing.payment_methods import refresh_payment_method, start_checkout
from apps.billing.tests.utils import BillingScenarioMixin

TOKEN = "reconcile-token"


@override_settings(
    BILLING_GATEWAY="fake", BILLING_RECONCILE_TOKEN=TOKEN,
    AGENDA_WEB_BASE_URL="http://panel.test",
)
class ReconcileTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        reset_fake_state()
        self.build_billing_scenario(billing_exempt=False)
        start_checkout(self.company, actor=self.owner)
        self.method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(self.method.provider_reference)
        refresh_payment_method(self.company)
        fake_add_payment(self.method.provider_reference, amount="19990")
        self.public = APIClient()

    def test_command_records_pending_payments(self):
        out = StringIO()
        call_command("billing_reconcile", stdout=out)
        self.assertIn("1 método", out.getvalue())
        self.assertEqual(Payment.objects.filter(company=self.company).count(), 1)

    def test_endpoint_requires_token(self):
        url = "/api/v1/billing/reconcile/"
        self.assertEqual(self.public.post(url).status_code, 401)
        self.assertEqual(
            self.public.post(url, HTTP_X_BILLING_TOKEN="wrong").status_code, 401,
        )

    def test_endpoint_runs_with_token(self):
        response = self.public.post(
            "/api/v1/billing/reconcile/", HTTP_X_BILLING_TOKEN=TOKEN,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["checked"], 1)
        self.assertEqual(Payment.objects.filter(company=self.company).count(), 1)
