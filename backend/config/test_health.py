from unittest.mock import patch

from django.db import OperationalError
from django.test import TestCase, override_settings


class HealthCheckTests(TestCase):
    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend",
        EMAIL_DELIVERY_DISABLED=False,
    )
    def test_reports_database_readiness(self):
        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"status": "ok", "database": True, "email_delivery": "development"},
        )

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend",
        EMAIL_DELIVERY_DISABLED=False,
    )
    @patch("config.urls.connection.ensure_connection", side_effect=OperationalError)
    def test_returns_service_unavailable_when_database_is_down(self, _ensure_connection):
        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {"status": "error", "database": False, "email_delivery": "development"},
        )

    @override_settings(EMAIL_DELIVERY_DISABLED=True)
    def test_reports_degraded_status_when_email_is_disabled(self):
        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"status": "degraded", "database": True, "email_delivery": "disabled"},
        )
