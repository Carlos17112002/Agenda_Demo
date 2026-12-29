from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.bookings.models import Booking
from apps.bookings.tests.utils import BookingScenarioMixin, parse_api_datetime
from apps.customers.models import Customer
from apps.identity.models import Membership, PermissionGrant
from apps.sales.models import Sale
from apps.tenancy.models import Branch
from apps.tenancy.tests.utils import make_context, make_membership, make_user, tenant_client

URL = "/api/v1/customers/win-back/"


class WinBackTests(BookingScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()

    def _book(self, days_ago, customer=None, status=Booking.Status.COMPLETED, branch=None, **extra):
        start = timezone.now() - timedelta(days=days_ago)
        end = start + timedelta(minutes=30)
        return Booking.objects.create(
            company=self.company, branch=branch or self.branch, service=self.service,
            worker=self.worker, customer=customer or self.customer, status=status,
            start_at=start, end_at=end, block_start=start, block_end=end,
            duration_minutes=30, price=self.service.price,
            **{"service_name": "Corte", **extra},
        )

    def _names(self, client=None, **params):
        response = (client or self.client).get(URL, params)
        self.assertEqual(response.status_code, 200, response.data)
        return [item["display_name"] for item in response.data["results"]]

    def _member_client(self, email, role):
        user = make_user(email)
        membership = make_membership(user, self.company, role)
        return tenant_client(user, make_context(user, self.company)), membership

    def test_lists_lapsed_customers_with_their_last_visit(self):
        self._book(200, service_name="Color")
        last = self._book(90)
        recent = Customer.objects.create(company=self.company, first_name="Reciente")
        self._book(10, customer=recent)
        Customer.objects.create(company=self.company, first_name="Sin citas")

        response = self.client.get(URL)

        self.assertEqual(response.data["count"], 1)
        item = response.data["results"][0]
        self.assertEqual(item["display_name"], "Luis Soto")
        self.assertEqual(item["last_service_name"], "Corte")
        self.assertEqual(parse_api_datetime(item["last_booking_at"]), last.start_at)
        self.assertIsNone(item["win_back_contacted_at"])

    def test_days_change_the_cutoff_and_are_validated(self):
        self._book(40)
        self.assertEqual(self._names(), [])
        self.assertEqual(self._names(days=30), ["Luis Soto"])
        for days in ("0", "6", "731", "abc", ""):
            self.assertEqual(self.client.get(URL, {"days": days}).status_code, 400, days)

    def test_upcoming_booking_hides_the_customer_unless_canceled(self):
        self._book(90)
        upcoming = self._book(-5, status=Booking.Status.SCHEDULED)
        self.assertEqual(self._names(), [])
        upcoming.status = Booking.Status.CANCELED
        upcoming.save(update_fields=["status"])
        self.assertEqual(self._names(), ["Luis Soto"])

    def test_recent_purchase_hides_the_customer(self):
        self._book(90)
        sale = Sale.objects.create(
            company=self.company, branch=self.branch, customer=self.customer,
            status=Sale.Status.COMPLETED, completed_at=timezone.now() - timedelta(days=3),
        )
        self.assertEqual(self._names(), [])
        sale.status = Sale.Status.CANCELED
        sale.save(update_fields=["status"])
        self.assertEqual(self._names(), ["Luis Soto"])

    def test_absences_do_not_count_as_visits(self):
        self._book(90, status=Booking.Status.NO_SHOW)
        self._book(80, status=Booking.Status.CANCELED)
        self.assertEqual(self._names(), [])

    def test_unclosed_past_bookings_count_as_visits(self):
        self._book(90, status=Booking.Status.SCHEDULED)
        self.assertEqual(self._names(), ["Luis Soto"])

    def test_skips_inactive_and_do_not_contact_customers(self):
        self._book(90)
        self.customer.tags = ["VIP", "no contactar"]
        self.customer.save(update_fields=["tags"])
        self.assertEqual(self._names(), [])
        self.customer.tags = []
        self.customer.active = False
        self.customer.save(update_fields=["tags", "active"])
        self.assertEqual(self._names(), [])

    def test_is_isolated_by_company(self):
        self._book(90)
        other = BookingScenarioMixin()
        other.build_scenario(slug="agenda-b")
        self.assertEqual(self._names(other.client), [])
        response = other.client.post(f"/api/v1/customers/{self.customer.id}/win-back-contact/")
        self.assertEqual(response.status_code, 404)

    def test_requires_customer_and_booking_permissions(self):
        worker_client, _ = self._member_client("worker@example.com", Membership.Role.WORKER)
        self.assertEqual(worker_client.get(URL).status_code, 403)
        client, membership = self._member_client("recepcion@example.com", Membership.Role.RECEPTION)
        self.assertEqual(client.get(URL).status_code, 200)
        PermissionGrant.objects.create(
            membership=membership, permission="bookings.read", effect="deny",
        )
        self.assertEqual(client.get(URL).status_code, 403)

    def test_denied_branch_is_not_shown_but_still_counts_as_recent(self):
        other = Branch.objects.create(company=self.company, name="Norte", code="NORTE")
        client, membership = self._member_client("recepcion@example.com", Membership.Role.RECEPTION)
        PermissionGrant.objects.create(
            membership=membership, permission="bookings.read", effect="deny", branch=other,
        )
        self._book(90, branch=other)
        self.assertEqual(self._names(client), [])
        self._book(120)
        self.assertEqual(self._names(client), ["Luis Soto"])
        self._book(5, branch=other)
        self.assertEqual(self._names(client), [])

    def test_contact_is_recorded_and_audited(self):
        self._book(90)
        response = self.client.post(f"/api/v1/customers/{self.customer.id}/win-back-contact/")
        self.assertEqual(response.status_code, 200, response.data)
        self.customer.refresh_from_db()
        self.assertIsNotNone(self.customer.win_back_contacted_at)
        self.assertIsNotNone(self.client.get(URL).data["results"][0]["win_back_contacted_at"])
        self.assertTrue(AuditEvent.objects.filter(
            action="customer.win_back_contacted", entity_id=str(self.customer.id),
        ).exists())

    def test_booking_detail_includes_the_customer_phone(self):
        self.customer.phone = "+56 9 1234 5678"
        self.customer.save(update_fields=["phone"])
        booking = self._book(1)
        response = self.client.get(f"/api/v1/bookings/{booking.id}/")
        self.assertEqual(response.data["customer_phone"], "+56 9 1234 5678")
