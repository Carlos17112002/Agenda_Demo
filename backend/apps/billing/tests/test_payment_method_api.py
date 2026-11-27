from django.test import TestCase, override_settings

from apps.billing.gateway import fake_authorize, reset_fake_state
from apps.billing.models import BillingPaymentMethod
from apps.billing.tests.utils import BillingScenarioMixin
from apps.identity.models import Membership


@override_settings(BILLING_GATEWAY="fake", AGENDA_WEB_BASE_URL="http://panel.test")
class PaymentMethodApiTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        reset_fake_state()
        self.build_billing_scenario(billing_exempt=False)

    def test_owner_runs_full_activation_flow(self):
        response = self.client.get("/api/v1/billing/payment-method/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["requires_payment_method"])

        response = self.client.post("/api/v1/billing/payment-method/checkout/")
        self.assertEqual(response.status_code, 201, response.data)
        checkout_url = response.data["checkout_url"]
        self.assertIn("/fake/checkout/", checkout_url)

        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)

        response = self.client.post("/api/v1/billing/payment-method/refresh/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["requires_payment_method"])
        self.assertEqual(response.data["card_last4"], "4242")
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 200)

        response = self.client.post("/api/v1/billing/payment-method/cancel/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["payment_method_status"], BillingPaymentMethod.Status.CANCELLED,
        )

    def test_reception_cannot_manage_payment_method(self):
        reception_client, _, _ = self.role_client(
            Membership.Role.RECEPTION, "reception-billing@example.com",
        )
        self.assertEqual(
            reception_client.get("/api/v1/billing/payment-method/").status_code, 200,
        )
        self.assertEqual(
            reception_client.post("/api/v1/billing/payment-method/checkout/").status_code, 403,
        )

    def test_fake_checkout_authorizes_and_redirects(self):
        from urllib.parse import urlparse

        response = self.client.post("/api/v1/billing/payment-method/checkout/")
        path = urlparse(response.data["checkout_url"]).path
        self.assertIn("/api/v1/billing/fake/checkout/", path)
        response = self.client.get(path)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/facturacion?retorno=1", response["Location"])
        method = BillingPaymentMethod.objects.get(company=self.company)
        self.assertEqual(method.status, BillingPaymentMethod.Status.PENDING)

    @override_settings(BILLING_GATEWAY="mercadopago", MERCADOPAGO_ACCESS_TOKEN="")
    def test_checkout_returns_503_when_gateway_unavailable(self):
        response = self.client.post("/api/v1/billing/payment-method/checkout/")
        self.assertEqual(response.status_code, 503)
