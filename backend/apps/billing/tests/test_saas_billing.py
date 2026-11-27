from django.test import TestCase

from apps.billing.models import BillingPaymentMethod
from apps.billing.tests.utils import (
    BillingScenarioMixin, authenticated_client, make_saas_admin,
)


class SaasBillingTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        self.build_billing_scenario(billing_exempt=False)
        self.admin = make_saas_admin()
        self.saas_client = authenticated_client(self.admin)

    def test_superadmin_sees_exempt_and_payment_method_fields(self):
        BillingPaymentMethod.objects.create(
            company=self.company, provider_reference="mp-console-1",
            status=BillingPaymentMethod.Status.AUTHORIZED, card_last4="4242",
        )
        response = self.saas_client.get("/api/v1/saas/companies/")
        self.assertEqual(response.status_code, 200)
        row = next(item for item in response.data["results"] if item["slug"] == self.company.slug)
        self.assertFalse(row["billing_exempt"])
        self.assertEqual(row["payment_method"]["card_last4"], "4242")

    def test_superadmin_grants_and_revokes_courtesy(self):
        response = self.saas_client.patch(
            f"/api/v1/saas/companies/{self.company.id}/billing/",
            {"billing_exempt": True, "billing_exempt_reason": "Cliente antiguo"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["billing_exempt"])
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 200)

        response = self.saas_client.patch(
            f"/api/v1/saas/companies/{self.company.id}/billing/",
            {"billing_exempt": False},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 402)

    def test_owner_cannot_toggle_courtesy(self):
        response = self.client.patch(
            f"/api/v1/saas/companies/{self.company.id}/billing/",
            {"billing_exempt": True}, format="json",
        )
        self.assertEqual(response.status_code, 403)
