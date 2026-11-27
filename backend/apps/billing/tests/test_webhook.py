import hashlib
import hmac
import time
from unittest.mock import patch

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.billing.gateway import fake_add_payment, fake_authorize, reset_fake_state
from apps.billing.models import BillingPaymentMethod, Payment
from apps.billing.payment_methods import refresh_payment_method, start_checkout
from apps.billing.tests.utils import BillingScenarioMixin

SECRET = "webhook-secret"


def signed_headers(data_id, request_id="req-1"):
    ts = str(int(time.time()))
    manifest = f"id:{data_id};request-id:{request_id};ts:{ts};"
    digest = hmac.new(SECRET.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    return {
        "HTTP_X_REQUEST_ID": request_id,
        "HTTP_X_SIGNATURE": f"ts={ts},v1={digest}",
    }


@override_settings(
    BILLING_GATEWAY="fake", MERCADOPAGO_WEBHOOK_SECRET=SECRET,
    AGENDA_WEB_BASE_URL="http://panel.test",
)
class MercadoPagoWebhookTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        reset_fake_state()
        self.build_billing_scenario(billing_exempt=False)
        start_checkout(self.company, actor=self.owner)
        self.method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(self.method.provider_reference)
        refresh_payment_method(self.company)
        self.client = APIClient()

    def test_rejects_invalid_signature(self):
        response = self.client.post(
            "/api/v1/billing/mercadopago/webhook/",
            {"type": "subscription_authorized_payment", "data": {"id": "auth-1"}},
            format="json", HTTP_X_SIGNATURE="ts=1,v1=bad", HTTP_X_REQUEST_ID="req-1",
        )
        self.assertEqual(response.status_code, 401)

    def test_preapproval_event_syncs_method(self):
        response = self.client.post(
            "/api/v1/billing/mercadopago/webhook/",
            {"type": "subscription_preapproval",
             "data": {"id": self.method.provider_reference}},
            format="json", **signed_headers(self.method.provider_reference),
        )
        self.assertEqual(response.status_code, 200)
        self.method.refresh_from_db()
        self.assertEqual(self.method.status, BillingPaymentMethod.Status.AUTHORIZED)

    def test_authorized_payment_event_records_payment(self):
        payment = fake_add_payment(self.method.provider_reference, amount="19990")
        response = self.client.post(
            "/api/v1/billing/mercadopago/webhook/",
            {"type": "subscription_authorized_payment", "data": {"id": payment.reference}},
            format="json", **signed_headers(payment.reference),
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            Payment.objects.filter(company=self.company, reference=payment.reference).exists()
        )
