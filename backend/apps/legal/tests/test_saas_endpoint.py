from django.test import TestCase

from apps.audit.models import AuditEvent
from apps.billing.tests.utils import authenticated_client, make_saas_admin
from apps.legal.models import LegalProfile
from apps.tenancy.tests.utils import make_user

URL = "/api/v1/saas/legal/"


class SaasLegalEndpointTests(TestCase):
    def test_regular_user_is_forbidden(self):
        client = authenticated_client(make_user("regular@example.com"))
        self.assertEqual(client.get(URL).status_code, 403)

    def test_superadmin_reads_default_profile(self):
        client = authenticated_client(make_saas_admin())
        response = client.get(URL)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["legal_name"], "AGENDA")

    def test_superadmin_updates_profile_and_audits(self):
        client = authenticated_client(make_saas_admin())
        response = client.patch(URL, {
            "legal_name": "AGENDA SpA",
            "tax_id": "76.123.456-7",
            "address": "Av. Siempre Viva 742, Santiago",
            "contact_email": "legal@agenda.cl",
            "phone": "+56 9 1111 2222",
        }, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        profile = LegalProfile.get_solo()
        self.assertEqual(profile.legal_name, "AGENDA SpA")
        self.assertEqual(profile.contact_email, "legal@agenda.cl")
        self.assertTrue(AuditEvent.objects.filter(action="legal.profile_updated").exists())

    def test_blank_legal_name_is_rejected(self):
        client = authenticated_client(make_saas_admin())
        response = client.patch(URL, {"legal_name": "   "}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("legal_name", response.data)
