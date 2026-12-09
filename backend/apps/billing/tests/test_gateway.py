import hashlib
import hmac
import time
from datetime import timedelta
from decimal import Decimal

from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from apps.billing.gateway import get_gateway, reset_fake_state
from apps.billing.gateway.signature import verify_mercadopago_signature
from apps.billing.tests.utils import make_plan
from apps.tenancy.tests.utils import make_company


@override_settings(BILLING_GATEWAY="fake", AGENDA_WEB_BASE_URL="http://panel.test")
class FakeGatewayTests(TestCase):
    def setUp(self):
        reset_fake_state()
        self.gateway = get_gateway()
        self.company = make_company("gateway-fake")
        self.plan = make_plan("gateway-plan", price="19990")

    def test_create_preapproval_returns_checkout_url(self):
        start_at = timezone.now() + timedelta(days=14)
        session = self.gateway.create_preapproval(
            company=self.company, plan=self.plan, start_at=start_at,
            back_url="http://panel.test/facturacion?retorno=1",
            payer_email="owner@example.com",
        )
        self.assertTrue(session.reference.startswith("fake-"))
        self.assertIn(session.reference, session.checkout_url)
        remote = self.gateway.get_preapproval(session.reference)
        self.assertEqual(remote.status, "pending")
        self.assertEqual(remote.payer_email, "owner@example.com")
        self.assertEqual(remote.next_payment_at, start_at)


class SignatureTests(SimpleTestCase):
    def _sign(self, secret, request_id, data_id, ts=None):
        ts = ts or str(int(time.time()))
        manifest = f"id:{data_id};request-id:{request_id};ts:{ts};"
        digest = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
        return f"ts={ts},v1={digest}", ts

    def test_accepts_valid_signature(self):
        header, _ = self._sign("s3cret", "req-1", "123")
        self.assertTrue(
            verify_mercadopago_signature(header, "req-1", "123", "s3cret")
        )

    def test_rejects_tampered_signature(self):
        self.assertFalse(
            verify_mercadopago_signature("ts=1700000000,v1=deadbeef", "req-1", "123", "s3cret")
        )

    def test_rejects_missing_header(self):
        self.assertFalse(verify_mercadopago_signature("", "req-1", "123", "s3cret"))


from unittest.mock import patch

from apps.billing.gateway.base import GatewayError
from apps.billing.gateway.mercadopago import MercadoPagoGateway


class MercadoPagoGatewayTests(TestCase):
    def setUp(self):
        self.company = make_company("gateway-mp")
        self.plan = make_plan("gateway-mp-plan", price="19990", billing_period="monthly")
        self.gateway = MercadoPagoGateway(access_token="token", mode="sandbox")

    def test_create_preapproval_maps_payload_and_sandbox_url(self):
        response = {"id": "mp-1", "init_point": "https://mp/init", "sandbox_init_point": "https://mp/sandbox"}
        with patch.object(self.gateway, "_request", return_value=response) as request_mock:
            session = self.gateway.create_preapproval(
                company=self.company, plan=self.plan,
                start_at=timezone.now(), back_url="http://panel.test/facturacion?retorno=1",
                payer_email="owner@example.com",
            )
        self.assertEqual(session.reference, "mp-1")
        self.assertEqual(session.checkout_url, "https://mp/sandbox")
        payload = request_mock.call_args.kwargs["payload"]
        self.assertEqual(payload["auto_recurring"]["transaction_amount"], 19990)
        self.assertEqual(payload["auto_recurring"]["frequency"], 1)
        self.assertEqual(payload["auto_recurring"]["frequency_type"], "months")
        self.assertEqual(payload["external_reference"], str(self.company.id))

    def test_create_preapproval_accepts_recurring_total_for_replacement(self):
        response = {
            "id": "mp-replacement",
            "init_point": "https://mp/init",
            "sandbox_init_point": "https://mp/sandbox",
        }
        with patch.object(self.gateway, "_request", return_value=response) as request_mock:
            self.gateway.create_preapproval(
                company=self.company, plan=self.plan,
                start_at=timezone.now(), back_url="http://panel.test/facturacion?retorno=1",
                transaction_amount=Decimal("34980"),
            )
        payload = request_mock.call_args.kwargs["payload"]
        self.assertEqual(payload["auto_recurring"]["transaction_amount"], 34980)

    def test_get_preapproval_maps_status_and_card(self):
        response = {
            "id": "mp-2", "status": "authorized", "payer_email": "owner@example.com",
            "payment_method_id": "visa", "next_payment_date": "2026-12-01T12:00:00.000-03:00",
        }
        with patch.object(self.gateway, "_request", return_value=response):
            remote = self.gateway.get_preapproval("mp-2")
        self.assertEqual(remote.status, "authorized")
        self.assertEqual(remote.card_brand, "visa")
        self.assertIsNotNone(remote.next_payment_at)

    def test_cancel_preapproval_puts_cancelled(self):
        with patch.object(self.gateway, "_request", return_value={}) as request_mock:
            self.gateway.cancel_preapproval("mp-3")
        request_mock.assert_called_once_with(
            "PUT", "/preapproval/mp-3", payload={"status": "cancelled"},
        )

    def test_list_payments_maps_authorized_payments(self):
        response = {"results": [
            {"id": "auth-1", "preapproval_id": "mp-4", "status": "processed",
             "transaction_amount": 19990, "debit_date": "2026-11-30T10:00:00Z"},
            {"id": "auth-2", "preapproval_id": "mp-4", "status": "rejected",
             "transaction_amount": 19990, "debit_date": "2026-12-30T10:00:00Z"},
        ]}
        with patch.object(self.gateway, "_request", return_value=response):
            payments = self.gateway.list_payments("mp-4")
        self.assertEqual([p.status for p in payments], ["approved", "rejected"])
        self.assertEqual(payments[0].reference, "auth-1")

    def test_missing_token_raises_gateway_error(self):
        gateway = MercadoPagoGateway(access_token="", mode="sandbox")
        with self.assertRaises(GatewayError):
            gateway.get_preapproval("mp-5")
