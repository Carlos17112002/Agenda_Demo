from datetime import timedelta
from zoneinfo import ZoneInfo

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.billing.tests.utils import make_plan
from apps.bookings.tests.test_public_portal import BookingScenarioMixin
from apps.bookings.tests.utils import local_dt
from apps.identity.models import Membership
from apps.legal.models import LegalAcceptance
from apps.tenancy.models import Company
from apps.tenancy.tests.utils import (
    make_company, make_context, make_membership, make_user, tenant_client,
)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class SelfSignupConsentTests(TestCase):
    def setUp(self):
        mail.outbox.clear()
        self.client = APIClient()
        self.payload = {
            "company_name": "Estudio Norte", "email": "norte@example.com",
            "password": "Strong-Horse-Battery-483!", "first_name": "Ana",
        }

    def test_consent_is_required(self):
        response = self.client.post("/api/v1/auth/register-company/", self.payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("consent", response.data)
        self.assertFalse(Company.objects.filter(slug="estudio-norte").exists())

    def test_false_consent_is_rejected(self):
        response = self.client.post(
            "/api/v1/auth/register-company/",
            {**self.payload, "consent": False}, format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["consent"][0],
            "Debes aceptar los términos y la política de privacidad.",
        )

    def test_signup_records_acceptance(self):
        plan = make_plan("signup-consent")
        response = self.client.post(
            "/api/v1/auth/register-company/",
            {**self.payload, "consent": True, "plan": plan.code}, format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        acceptance = LegalAcceptance.objects.get(kind=LegalAcceptance.Kind.SELF_SIGNUP)
        company = Company.objects.get(slug="estudio-norte")
        self.assertEqual(acceptance.company, company)
        self.assertEqual(acceptance.terms_version, "1.0")
        self.assertEqual(acceptance.user.email, "norte@example.com")
        self.assertEqual(len(mail.outbox), 1)


class SaasProvisioningConsentTests(TestCase):
    def test_consent_required_and_acceptance_recorded(self):
        from apps.billing.tests.utils import authenticated_client, make_saas_admin

        admin = make_saas_admin()
        client = authenticated_client(admin)
        payload = {
            "company_name": "Spa Serena", "slug": "spa-serena",
            "email": "serena@example.com", "first_name": "Carla",
        }

        rejected = client.post("/api/v1/saas/companies/", payload, format="json")
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(
            rejected.data["consent"][0],
            "Debes declarar que cuentas con la autorización del cliente.",
        )

        created = client.post(
            "/api/v1/saas/companies/", {**payload, "consent": True}, format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        acceptance = LegalAcceptance.objects.get(
            kind=LegalAcceptance.Kind.SAAS_PROVISIONING,
        )
        self.assertEqual(acceptance.user, admin)
        self.assertEqual(str(acceptance.company_id), created.data["company_id"])


class PublicBookingConsentTests(BookingScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario(slug="consent-booking")
        self.day = timezone.localdate(timezone=ZoneInfo("America/Santiago")) + timedelta(days=7)
        self.public = APIClient()

    def payload(self):
        start = local_dt(self.day, 10)
        return {
            "branch": str(self.branch.id), "service": str(self.service.id),
            "worker": str(self.worker.id), "start_at": start.isoformat(),
            "first_name": "María", "last_name": "López",
            "email": "maria@example.com", "phone": "+56911111111",
        }

    def test_booking_requires_consent(self):
        response = self.public.post(
            "/api/v1/public/consent-booking/bookings/", self.payload(), format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["consent"][0],
            "Debes aceptar los términos y la política de privacidad.",
        )
        self.assertEqual(LegalAcceptance.objects.count(), 0)

    def test_booking_records_acceptance_with_booking(self):
        response = self.public.post(
            "/api/v1/public/consent-booking/bookings/",
            {**self.payload(), "consent": True}, format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        acceptance = LegalAcceptance.objects.get(kind=LegalAcceptance.Kind.PUBLIC_BOOKING)
        self.assertIsNone(acceptance.user)
        self.assertEqual(acceptance.booking.public_code, response.data["public_code"])


class AcceptEndpointTests(TestCase):
    def setUp(self):
        self.company = make_company("acepta-app", "Acepta App")
        self.user = make_user("app-user@example.com")
        make_membership(self.user, self.company, Membership.Role.OWNER)
        self.context = make_context(self.user, self.company)
        self.client = tenant_client(self.user, self.context)

    def test_accept_is_idempotent_and_ignores_client_company(self):
        first = self.client.post(
            "/api/v1/legal/accept/", {"company": "otra"}, format="json",
        )
        second = self.client.post("/api/v1/legal/accept/", {}, format="json")

        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(first.data["accepted_at"], second.data["accepted_at"])
        acceptance = LegalAcceptance.objects.get(
            company=self.company, user=self.user, kind=LegalAcceptance.Kind.APP_FIRST_LOGIN,
        )
        self.assertEqual(acceptance.company, self.company)

    def test_requires_tenant_context(self):
        client = APIClient()
        client.force_authenticate(user=self.user)
        self.assertEqual(client.post("/api/v1/legal/accept/", {}).status_code, 403)
