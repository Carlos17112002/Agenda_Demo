from datetime import timedelta

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import AuditEvent
from apps.bookings.models import Booking
from apps.bookings.services import transition_booking
from apps.notifications.models import Notification
from apps.notifications.services import queue_booking_notification
from apps.tenancy.tests.utils import make_company

from .utils import BookingScenarioMixin


@override_settings(PUBLIC_BASE_URL="https://agenda.test")
class PublicConfirmTests(BookingScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()
        self.public = APIClient()
        self.booking = Booking.objects.get(pk=self.create_booking().data["id"])

    def url(self, suffix="", slug=None):
        slug = slug or self.company.slug
        return f"/api/v1/public/{slug}/bookings/{self.booking.public_code}/{suffix}"

    def test_customer_confirms_once_and_repeating_is_harmless(self):
        self.assertTrue(self.public.get(self.url()).data["can_confirm"])

        first = self.public.post(self.url("confirm/"))
        second = self.public.post(self.url("confirm/"))

        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(first.data["status"], "confirmed")
        self.assertFalse(first.data["can_confirm"])
        self.assertEqual(second.status_code, 200)
        self.assertEqual(Notification.objects.filter(
            kind=Notification.Kind.BOOKING_CONFIRMED).count(), 1)
        event = AuditEvent.objects.get(action="booking.confirm")
        self.assertIsNone(event.actor)

    def test_opening_the_link_does_not_confirm(self):
        page = f"/b/{self.company.slug}/reserva/{self.booking.public_code}/?confirmar=1"
        response = self.public.get(page)

        self.assertContains(response, 'id="confirm-attendance"')
        self.assertContains(response, f'/api/v1/public/{self.company.slug}/bookings/CODE/confirm/')
        self.assertEqual(self.public.get(self.url("confirm/")).status_code, 405)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.SCHEDULED)

    def test_canceled_or_started_bookings_cannot_be_confirmed(self):
        transition_booking(booking=self.booking, action="cancel")
        self.assertEqual(self.public.post(self.url("confirm/")).status_code, 409)

        past = timezone.now() - timedelta(minutes=5)
        Booking.objects.filter(pk=self.booking.pk).update(
            status=Booking.Status.SCHEDULED, start_at=past, block_start=past,
        )
        self.assertFalse(self.public.get(self.url()).data["can_confirm"])
        self.assertEqual(self.public.post(self.url("confirm/")).status_code, 409)

    def test_code_only_works_within_its_company(self):
        other = make_company("agenda-b", "Agenda B")
        self.assertEqual(self.public.post(self.url("confirm/", slug=other.slug)).status_code, 404)

    def test_emails_carry_the_link_only_while_unconfirmed(self):
        link = f"https://agenda.test/b/{self.company.slug}/reserva/{self.booking.public_code}/?confirmar=1"
        created = Notification.objects.get(kind=Notification.Kind.BOOKING_CREATED)
        self.assertIn(link, created.body)

        reminder = queue_booking_notification(self.booking, Notification.Kind.BOOKING_REMINDER)
        self.assertIn(link, reminder.body)

        confirmed = transition_booking(booking=self.booking, action="confirm")
        for kind in (Notification.Kind.BOOKING_CONFIRMED, Notification.Kind.BOOKING_REMINDER):
            self.assertNotIn(link, queue_booking_notification(confirmed, kind).body)
        self.assertEqual(len(mail.outbox), 0)  # nothing is sent before commit
