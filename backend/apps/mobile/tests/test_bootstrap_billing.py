from django.test import TestCase

from apps.billing.tests.utils import BillingScenarioMixin


class BootstrapBillingTests(BillingScenarioMixin, TestCase):
    def test_bootstrap_includes_billing_and_blocks_nothing(self):
        self.build_billing_scenario(billing_exempt=False)
        response = self.client.get("/api/v1/mobile/bootstrap/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["billing"]["requires_payment_method"])
        self.assertEqual(response.data["billing"]["plan"]["code"], self.plan.code)

    def test_bootstrap_includes_legal_status(self):
        self.build_billing_scenario(billing_exempt=False)
        response = self.client.get("/api/v1/mobile/bootstrap/")
        self.assertEqual(response.status_code, 200, response.data)
        legal = response.data["legal"]
        self.assertFalse(legal["accepted"])
        self.assertEqual(legal["terms_version"], "1.0")
        self.assertEqual(legal["privacy_version"], "1.0")
        self.assertIsNone(legal["accepted_at"])
        self.assertIn("/legal/privacidad", legal["links"]["privacy"])
