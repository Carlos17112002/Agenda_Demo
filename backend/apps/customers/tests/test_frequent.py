from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.tests.utils import BookingScenarioMixin, parse_api_datetime
from apps.customers.models import Customer
from apps.identity.models import Membership, PermissionGrant
from apps.tenancy.models import Branch
from apps.tenancy.tests.utils import make_context, make_membership, make_user, tenant_client

URL = "/api/v1/customers/frequent/"


class FrequentCustomersTests(BookingScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()

    def _book(self, *days_ago, customer=None, status=Booking.Status.COMPLETED, branch=None):
        for days in days_ago:
            start = timezone.now() - timedelta(days=days)
            end = start + timedelta(minutes=30)
            booking = Booking.objects.create(
                company=self.company, branch=branch or self.branch, service=self.service,
                worker=self.worker, customer=customer or self.customer, status=status,
                start_at=start, end_at=end, block_start=start, block_end=end,
                duration_minutes=30, price=self.service.price, service_name="Corte",
            )
        return booking

    def _visits(self, client=None, **params):
        response = (client or self.client).get(URL, params)
        self.assertEqual(response.status_code, 200, response.data)
        return [(item["display_name"], item["visits"]) for item in response.data["results"]]

    def _reception(self):
        user = make_user("recepcion@example.com")
        membership = make_membership(user, self.company, Membership.Role.RECEPTION)
        return tenant_client(user, make_context(user, self.company)), membership

    def test_orders_by_visits_and_requires_three(self):
        eva = Customer.objects.create(company=self.company, first_name="Eva")
        leo = Customer.objects.create(company=self.company, first_name="Leo")
        self._book(40, 20)
        last = self._book(5)
        self._book(60, 50, 40, 30, customer=eva)
        self._book(10, 5, customer=leo)
        self.assertEqual(self._visits(), [("Eva", 4), ("Luis Soto", 3)])
        item = self.client.get(URL).data["results"][1]
        self.assertEqual(parse_api_datetime(item["last_booking_at"]), last.start_at)
        self.assertEqual(item["last_service_name"], "Corte")

    def test_period_limits_the_count_and_is_validated(self):
        self._book(80, 70, 20)
        self.assertEqual(self._visits(), [("Luis Soto", 3)])
        self.assertEqual(self._visits(days=30), [])
        for days in ("0", "731", "abc"):
            self.assertEqual(self.client.get(URL, {"days": days}).status_code, 400, days)

    def test_only_real_visits_count(self):
        self._book(20, 10)
        self._book(8, status=Booking.Status.NO_SHOW)
        self._book(7, status=Booking.Status.CANCELED)
        self._book(-3, status=Booking.Status.CONFIRMED)
        self.assertEqual(self._visits(), [])
        self._book(6, status=Booking.Status.SCHEDULED)
        self.assertEqual(self._visits(), [("Luis Soto", 3)])

    def test_skips_inactive_customers_and_other_companies(self):
        self._book(20, 10, 5)
        other = BookingScenarioMixin()
        other.build_scenario(slug="agenda-b")
        self.assertEqual(self._visits(other.client), [])
        self.customer.active = False
        self.customer.save(update_fields=["active"])
        self.assertEqual(self._visits(), [])

    def test_honors_booking_permissions_and_denied_branches(self):
        north = Branch.objects.create(company=self.company, name="Norte", code="NORTE")
        client, membership = self._reception()
        self._book(20, 10, 5)
        self._book(4, branch=north)
        self.assertEqual(self._visits(client), [("Luis Soto", 4)])
        PermissionGrant.objects.create(
            membership=membership, permission="bookings.read", effect="deny", branch=north,
        )
        self.assertEqual(self._visits(client), [("Luis Soto", 3)])
        PermissionGrant.objects.create(
            membership=membership, permission="bookings.read", effect="deny",
        )
        self.assertEqual(client.get(URL).status_code, 403)
