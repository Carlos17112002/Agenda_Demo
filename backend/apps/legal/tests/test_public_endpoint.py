from django.test import TestCase
from rest_framework.test import APIClient

from apps.legal.models import LegalProfile
from apps.tenancy.models import Company


class PublicLegalEndpointTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_public_payload_is_readable_without_auth(self):
        profile = LegalProfile.get_solo()
        profile.tax_id = "76.123.456-7"
        profile.contact_email = "contacto@agenda.cl"
        profile.save()

        response = self.client.get("/api/v1/public/legal/")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.data["legal_name"], "AGENDA")
        self.assertEqual(response.data["terms_version"], "1.0")
        self.assertEqual(response.data["cookie_version"], "1.0")
        self.assertEqual(response.data["effective_date"], "2026-11-27")
        self.assertTrue(response.data["complete"])

    def test_literal_route_wins_over_company_slug(self):
        Company.objects.create(name="Legal SL", slug="legal", status="active")

        response = self.client.get("/api/v1/public/legal/")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertIn("terms_version", response.data)

    def test_payload_never_includes_private_settings(self):
        response = self.client.get("/api/v1/public/legal/")
        keys = set(response.data.keys())
        self.assertEqual(keys, {
            "legal_name", "tax_id", "address", "contact_email", "phone",
            "terms_version", "privacy_version", "cookie_version",
            "effective_date", "updated_at", "complete",
        })
