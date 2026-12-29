from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.bookings.models import Booking
from apps.bookings.tests.utils import BookingScenarioMixin
from apps.notifications.models import Notification
from apps.notifications.services import queue_booking_notification, send_due_reminders


@override_settings(PUBLIC_BASE_URL="https://agenda.test")
class BookingReminderTests(BookingScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()

    def make_booking(self, hours_ahead=24.5, status=Booking.Status.SCHEDULED, email=None,
                     booked_hours_ago=0):
        if email is not None:
            self.customer.email = email
            self.customer.save(update_fields=["email"])
        start = timezone.now() + timedelta(hours=hours_ahead)
        booking = Booking.objects.create(
            company=self.company, branch=self.branch, customer=self.customer,
            service=self.service, worker=self.worker, start_at=start,
            end_at=start + timedelta(minutes=30), block_start=start,
            block_end=start + timedelta(minutes=30), status=status,
            source=Booking.Source.PUBLIC, service_name=self.service.name,
            duration_minutes=30, price=self.service.price,
        )
        booked_at = timezone.now() - timedelta(hours=booked_hours_ago)
        Booking.objects.filter(pk=booking.pk).update(created_at=booked_at)
        return booking

    def add_notification(self, booking, status, *, minutes_ago,
                         kind=Notification.Kind.BOOKING_REMINDER):
        notification = Notification.objects.create(
            company=self.company, booking=booking, kind=kind,
            recipient_email="luis@example.com", subject="Aviso", body="Aviso", status=status,
        )
        Notification.objects.filter(pk=notification.pk).update(
            created_at=timezone.now() - timedelta(minutes=minutes_ago))

    def run_command(self):
        with self.captureOnCommitCallbacks(execute=True):
            call_command("send_booking_reminders")

    def reminders(self):
        return Notification.objects.filter(kind=Notification.Kind.BOOKING_REMINDER)

    def test_sends_reminder_with_cancel_and_reschedule_links(self):
        booking = self.make_booking(email="luis@example.com")

        self.run_command()

        reminder = self.reminders().get()
        self.assertEqual(reminder.status, Notification.Status.SENT)
        self.assertEqual(reminder.recipient_email, "luis@example.com")
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertIn("Recordatorio", message.subject)
        self.assertIn(booking.public_code, message.body)
        detail_url = f"https://agenda.test/b/{self.company.slug}/reserva/{booking.public_code}/"
        self.assertIn(detail_url, message.body)
        self.assertIn(f"{detail_url}?reagendar=1", message.body)

    def test_is_idempotent_between_runs(self):
        self.make_booking(email="luis@example.com")

        self.run_command()
        self.run_command()

        self.assertEqual(self.reminders().count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_ignores_bookings_outside_the_window(self):
        self.make_booking(hours_ahead=30, email="luis@example.com")
        self.make_booking(hours_ahead=1, email="luis@example.com")

        self.run_command()

        self.assertEqual(self.reminders().count(), 0)

    def test_ignores_canceled_bookings(self):
        self.make_booking(status=Booking.Status.CANCELED, email="luis@example.com")

        self.run_command()

        self.assertEqual(self.reminders().count(), 0)

    def test_ignores_customers_without_email(self):
        self.make_booking(email="")

        self.run_command()

        self.assertEqual(self.reminders().count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(EMAIL_DELIVERY_DISABLED=True)
    def test_booking_notifications_are_not_queued_when_email_is_disabled(self):
        booking = self.make_booking(email="luis@example.com")

        notification = queue_booking_notification(
            booking, Notification.Kind.BOOKING_REMINDER,
        )

        self.assertIsNone(notification)
        self.assertEqual(self.reminders().count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_retries_after_a_failed_delivery(self):
        booking = self.make_booking(email="luis@example.com")
        self.add_notification(booking, Notification.Status.FAILED, minutes_ago=60)

        self.run_command()

        self.assertEqual(self.reminders().filter(status=Notification.Status.SENT).count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_waits_before_retrying_and_gives_up_after_three_failures(self):
        recent = self.make_booking(email="luis@example.com")
        self.add_notification(recent, Notification.Status.FAILED, minutes_ago=5)
        hopeless = self.make_booking(hours_ahead=20, booked_hours_ago=48)
        for minutes_ago in (180, 120, 60):
            self.add_notification(hopeless, Notification.Status.FAILED, minutes_ago=minutes_ago)

        self.run_command()

        self.assertEqual(len(mail.outbox), 0)

    def test_catches_up_when_the_scheduler_skipped_hours(self):
        self.make_booking(hours_ahead=9, email="luis@example.com", booked_hours_ago=48)

        self.run_command()
        self.run_command()

        self.assertEqual(len(mail.outbox), 1)

    def test_does_not_remind_bookings_made_on_short_notice(self):
        self.make_booking(hours_ahead=9, email="luis@example.com", booked_hours_ago=1)

        self.run_command()

        self.assertEqual(len(mail.outbox), 0)

    def test_reminds_again_after_moving_the_booking(self):
        booking = self.make_booking(hours_ahead=20, email="luis@example.com", booked_hours_ago=96)
        self.add_notification(booking, Notification.Status.SENT, minutes_ago=60 * 40)
        self.add_notification(booking, Notification.Status.SENT, minutes_ago=60 * 30,
                              kind=Notification.Kind.BOOKING_RESCHEDULED)

        self.run_command()
        self.run_command()

        self.assertEqual(len(mail.outbox), 1)

    def test_does_not_remind_after_moving_to_a_near_date(self):
        booking = self.make_booking(hours_ahead=20, email="luis@example.com", booked_hours_ago=96)
        self.add_notification(booking, Notification.Status.SENT, minutes_ago=10,
                              kind=Notification.Kind.BOOKING_RESCHEDULED)

        self.run_command()

        self.assertEqual(len(mail.outbox), 0)

    def test_reports_what_is_left_when_time_runs_out(self):
        self.make_booking(email="luis@example.com")

        result = send_due_reminders(max_seconds=0)

        self.assertEqual(result, {"queued": 0, "skipped": 0, "failed": 0, "remaining": 1})

    def post(self, token="secreto"):
        return APIClient().post("/api/v1/notifications/send-reminders/",
                                headers={"X-Reminders-Token": token})

    @override_settings(BOOKING_REMINDERS_TOKEN="secreto")
    def test_endpoint_sends_reminders_and_reports_failures(self):
        self.make_booking(email="luis@example.com")
        with patch("apps.notifications.services.send_mail", side_effect=OSError("smtp")):
            failed = self.post()
        self.reminders().update(created_at=timezone.now() - timedelta(hours=1))
        sent = self.post()

        self.assertEqual(failed.data, {"queued": 0, "skipped": 0, "failed": 1, "remaining": 0})
        self.assertEqual(sent.data, {"queued": 1, "skipped": 0, "failed": 0, "remaining": 0})
        self.assertEqual(len(mail.outbox), 1)

    def test_endpoint_requires_the_token(self):
        self.make_booking(email="luis@example.com")
        with override_settings(BOOKING_REMINDERS_TOKEN="secreto"):
            self.assertEqual(self.post("otro").status_code, 401)
            self.assertEqual(self.post("contraseña").status_code, 401)
        with override_settings(BOOKING_REMINDERS_TOKEN=""):
            self.assertEqual(self.post("").status_code, 401)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(BOOKING_REMINDERS_TOKEN="secreto", EMAIL_DELIVERY_DISABLED=True)
    def test_endpoint_says_when_email_is_disabled(self):
        self.assertEqual(self.post().status_code, 503)
