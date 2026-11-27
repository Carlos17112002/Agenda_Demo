from django.test import TestCase

from apps.legal.models import LegalAcceptance, LegalProfile
from apps.legal.services import acceptance_status, record_acceptance
from apps.tenancy.tests.utils import make_company, make_user


class LegalProfileTests(TestCase):
    def test_get_solo_creates_one_profile_and_reuses_it(self):
        first = LegalProfile.get_solo()
        second = LegalProfile.get_solo()
        self.assertEqual(first.pk, 1)
        self.assertEqual(second.pk, 1)
        self.assertEqual(LegalProfile.objects.count(), 1)
        self.assertEqual(first.legal_name, "AGENDA")

    def test_save_forces_singleton_pk(self):
        profile = LegalProfile(legal_name="AGENDA SpA")
        profile.save()
        profile.save()
        self.assertEqual(LegalProfile.objects.count(), 1)
        self.assertEqual(LegalProfile.get_solo().legal_name, "AGENDA SpA")


class LegalAcceptanceTests(TestCase):
    def test_record_acceptance_is_idempotent_per_user_and_version(self):
        company = make_company("legal-accept", "Legal Accept")
        user = make_user("acepta@example.com")

        first = record_acceptance(
            company=company, user=user, kind=LegalAcceptance.Kind.APP_FIRST_LOGIN,
        )
        second = record_acceptance(
            company=company, user=user, kind=LegalAcceptance.Kind.APP_FIRST_LOGIN,
        )

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(LegalAcceptance.objects.count(), 1)
        status = acceptance_status(company=company, user=user)
        self.assertTrue(status["accepted"])
        self.assertEqual(status["terms_version"], "1.0")
        self.assertIn("/legal/terminos", status["links"]["terms"])

    def test_public_booking_acceptance_can_have_no_user(self):
        company = make_company("legal-booking", "Legal Booking")
        acceptance = record_acceptance(
            company=company, kind=LegalAcceptance.Kind.PUBLIC_BOOKING,
        )
        self.assertIsNone(acceptance.user)
        self.assertEqual(acceptance.company_id, company.id)
