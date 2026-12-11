from unittest.mock import patch

from django.db import OperationalError
from django.test import TestCase


class HealthCheckTests(TestCase):
    def test_reports_database_readiness(self):
        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "database": True})

    @patch("config.urls.connection.ensure_connection", side_effect=OperationalError)
    def test_returns_service_unavailable_when_database_is_down(self, _ensure_connection):
        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "error", "database": False})
