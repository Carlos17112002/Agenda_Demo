from datetime import date, datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.customers.birthdays import next_birthday
from apps.customers.models import Customer
from apps.identity.models import Membership
from apps.tenancy.tests.utils import (
    make_company, make_context, make_membership, make_user, tenant_client,
)

URL = "/api/v1/customers/birthdays/"


class NextBirthdayTests(SimpleTestCase):
    def test_same_day_next_year_and_leap_day(self):
        self.assertEqual(next_birthday(date(1990, 5, 3), date(2026, 5, 3)), date(2026, 5, 3))
        self.assertEqual(next_birthday(date(1990, 5, 2), date(2026, 5, 3)), date(2027, 5, 2))
        self.assertEqual(next_birthday(date(1992, 2, 29), date(2027, 1, 1)), date(2027, 2, 28))
        self.assertEqual(next_birthday(date(1992, 2, 29), date(2027, 3, 1)), date(2028, 2, 29))


class BirthdayListTests(TestCase):
    def setUp(self):
        self.company = make_company("agenda-a", "Agenda A")
        self.owner = make_user("owner@example.com")
        make_membership(self.owner, self.company, Membership.Role.OWNER)
        self.client = tenant_client(self.owner, make_context(self.owner, self.company))

    def add(self, name, birth_date, **extra):
        return Customer.objects.create(
            company=extra.pop("company", self.company), first_name=name,
            birth_date=birth_date, **extra,
        )

    def names(self, today, days=7, client=None):
        with patch("apps.customers.views.timezone.localdate", return_value=today):
            response = (client or self.client).get(URL, {"days": days})
        self.assertEqual(response.status_code, 200, response.data)
        return [(row["first_name"], row["birthday"]) for row in response.data["results"]]

    def test_window_and_order(self):
        self.add("Hoy", date(1990, 5, 3))
        self.add("Ultimo", date(2001, 5, 10))
        self.add("Fuera", date(1985, 5, 11))
        self.add("Ayer", date(1985, 5, 2))
        self.add("Sin fecha", None)
        today = date(2026, 5, 3)
        self.assertEqual(self.names(today), [("Hoy", "2026-05-03"), ("Ultimo", "2026-05-10")])
        self.assertEqual(self.names(today, 0), [("Hoy", "2026-05-03")])

    def test_window_across_the_new_year(self):
        self.add("Enero", date(1990, 1, 2))
        self.add("Diciembre", date(1990, 12, 30))
        self.assertEqual(self.names(date(2026, 12, 29)),
                         [("Diciembre", "2026-12-30"), ("Enero", "2027-01-02")])

    def test_leap_day(self):
        self.add("Bisiesto", date(1992, 2, 29))
        self.assertEqual(self.names(date(2027, 2, 28), 0), [("Bisiesto", "2027-02-28")])
        self.assertEqual(self.names(date(2027, 3, 1), 0), [])
        self.assertEqual(self.names(date(2028, 2, 28), 0), [])
        self.assertEqual(self.names(date(2028, 2, 29), 0), [("Bisiesto", "2028-02-29")])

    def test_leaves_out_inactive_do_not_contact_and_other_companies(self):
        day = date(1990, 5, 3)
        self.add("Inactivo", day, active=False)
        self.add("No escribir", day, tags=["No contactar"])
        self.add("Ajeno", day, company=make_company("agenda-b", "Agenda B"))
        self.assertEqual(self.names(date(2026, 5, 3)), [])

    def test_does_not_reveal_the_year_of_birth(self):
        self.add("Ana", timezone.localdate())
        row = self.client.get(URL).data["results"][0]
        self.assertEqual(set(row), {"id", "first_name", "display_name", "phone",
                                    "birthday", "greeted_at"})

    def test_rejects_wrong_periods(self):
        for days in ("-1", "61", "x"):
            self.assertEqual(self.client.get(URL, {"days": days}).status_code, 400)

    def test_greeting_is_recorded_and_forgotten_the_next_year(self):
        customer = self.add("Ana", timezone.localdate())
        url = f"/api/v1/customers/{customer.id}/birthday-greeting/"
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertIsNotNone(self.client.get(URL).data["results"][0]["greeted_at"])
        self.assertTrue(AuditEvent.objects.filter(action="customer.birthday_greeted").exists())
        Customer.objects.update(birthday_greeted_at=datetime(2020, 1, 1, tzinfo=ZoneInfo("UTC")))
        self.assertIsNone(self.client.get(URL).data["results"][0]["greeted_at"])

    def test_permissions(self):
        customer = self.add("Ana", timezone.localdate())
        user = make_user("bodega@example.com")
        make_membership(user, self.company, Membership.Role.INVENTORY)
        client = tenant_client(user, make_context(user, self.company))
        self.assertEqual(client.get(URL).status_code, 403)
        self.assertEqual(
            client.post(f"/api/v1/customers/{customer.id}/birthday-greeting/").status_code, 403)
