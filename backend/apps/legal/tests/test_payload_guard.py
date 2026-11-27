from django.test import TestCase
from rest_framework.test import APIClient


class PublicLegalPayloadGuardTests(TestCase):
    def test_no_private_settings_leak(self):
        response = APIClient().get("/api/v1/public/legal/")
        body = response.content.decode().lower()
        forbidden = [
            "secret",
            "mercadopago",
            "access_token",
            "webhook_secret",
            "billing_reconcile",
            "database_url",
            "password",
            "smtp",
        ]
        for token in forbidden:
            self.assertNotIn(token, body, token)
