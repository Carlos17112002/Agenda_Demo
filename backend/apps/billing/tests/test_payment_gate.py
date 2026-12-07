from decimal import Decimal

from django.test import TestCase

from apps.billing.models import BillingPaymentMethod
from apps.billing.services import change_plan
from apps.billing.tests.utils import BillingScenarioMixin, make_plan


class PaymentGateTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        self.build_billing_scenario(billing_exempt=False)

    def test_blocks_business_endpoint_without_method(self):
        response = self.client.get("/api/v1/customers/")
        self.assertEqual(response.status_code, 402)
        self.assertEqual(response.data["detail"].code, "payment_method_required")
        self.assertEqual(
            str(response.data["detail"]),
            "Registra una tarjeta para seguir usando el módulo de clientes.",
        )

    def test_courtesy_company_bypasses_requirement(self):
        self.company.billing_exempt = True
        self.company.save(update_fields=["billing_exempt"])
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 200)

    def test_authorized_method_unlocks_panel(self):
        BillingPaymentMethod.objects.create(
            company=self.company, provider_reference="mp-gate-1",
            status=BillingPaymentMethod.Status.AUTHORIZED,
        )
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 200)

    def test_free_plan_does_not_require_method(self):
        free = make_plan("gratis-gate", price="0")
        change_plan(self.subscription, free, actor=self.owner)
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 200)

    def test_billing_endpoints_stay_reachable(self):
        self.assertEqual(self.client.get("/api/v1/subscription/").status_code, 200)
        self.assertEqual(
            self.client.get("/api/v1/subscription/payments/").status_code, 200,
        )

    def test_expired_subscription_keeps_billing_reachable(self):
        self.subscription.trial_ends_at = self.subscription.started_at
        self.subscription.save(update_fields=["trial_ends_at"])
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 402)
        self.assertEqual(self.client.get("/api/v1/subscription/").status_code, 200)

    def test_public_portal_is_not_blocked_by_missing_method(self):
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 402)
        response = self.client.get(f"/api/v1/public/{self.company.slug}/")
        self.assertEqual(response.status_code, 200, response.data)

    def test_cancelled_subscription_does_not_require_method(self):
        self.subscription.cancel_at_period_end = True
        self.subscription.save(update_fields=["cancel_at_period_end"])
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 200)
        from apps.billing.snapshot import billing_snapshot

        data = billing_snapshot(self.company)
        self.assertFalse(data["requires_payment_method"])
        self.assertIsNone(data["next_charge_at"])

    def test_snapshot_reports_requirement_and_plan(self):
        from apps.billing.snapshot import billing_snapshot

        data = billing_snapshot(self.company)
        self.assertTrue(data["requires_payment_method"])
        self.assertFalse(data["exempt"])
        self.assertEqual(data["plan"]["code"], self.plan.code)
        self.assertEqual(Decimal(data["plan"]["price"]), Decimal("19990"))
        self.assertGreater(data["days_remaining"], 0)
