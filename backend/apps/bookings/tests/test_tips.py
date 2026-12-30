from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.identity.models import Membership, PermissionGrant
from apps.reports.services import sales_summary
from apps.sales.models import CashSession, Tip
from apps.tenancy.tests.utils import (
    make_company, make_context, make_membership, make_user, tenant_client,
)

from .test_packages import PackageScenarioMixin

SUMMARY = "/api/v1/reports/tips-summary/"


class TipTests(PackageScenarioMixin, TestCase):
    def setUp(self):
        self.build_packages()
        self.booking = self.create_booking().data["id"]
        self.url = f"/api/v1/bookings/{self.booking}/tips/"

    def tip(self, amount="2000", method="card", client=None):
        return (client or self.client).post(
            self.url, {"amount": amount, "method": method}, format="json",
        )

    def undo(self, tip_id, client=None):
        return (client or self.client).post(f"{self.url}{tip_id}/undo/", {}, format="json")

    def summary(self, client=None, **params):
        response = (client or self.client).get(SUMMARY, params)
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def test_records_the_tip_for_the_worker_of_the_booking(self):
        response = self.tip()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual([(row["worker_name"], row["amount"], row["method_display"])
                          for row in response.data], [("Ana Paz", "2000.00", "Tarjeta")])
        self.assertEqual(len(self.client.get(self.url).data), 1)
        self.assertTrue(AuditEvent.objects.filter(action="tip.recorded").exists())

    def test_summary_separates_cash_from_what_is_owed(self):
        self.tip("2000", "card")
        self.tip("1500", "transfer")
        self.tip("1000", "cash")
        data = self.summary()
        expected = {"count": 3, "total": "4500.00", "cash": "1000.00", "to_deliver": "3500.00"}
        self.assertEqual(data["totals"], expected)
        self.assertEqual(data["by_worker"], [
            {"worker": str(self.worker.id), "worker_name": "Ana Paz", **expected},
        ])

    def test_tips_are_not_sales_nor_drawer_cash(self):
        self.client.post("/api/v1/cash-sessions/", {
            "branch": str(self.branch.id), "opening_amount": "1000",
        }, format="json")
        self.tip("1000", "cash")
        self.assertEqual(CashSession.objects.get().expected_cash, Decimal("1000"))
        self.assertEqual(sales_summary(company=self.company)["totals"]["sales"], 0)
        payments = self.client.get(f"/api/v1/bookings/{self.booking}/payments/").data
        self.assertEqual(payments["balance"], "15000.00")

    def test_undo(self):
        tip = self.tip().data[0]["id"]
        self.assertEqual(self.undo(tip).data, [])
        self.assertEqual(self.undo(tip).status_code, 404)
        self.assertEqual(Tip.objects.get().status, Tip.Status.CANCELED)
        self.assertEqual(self.summary()["totals"],
                         {"count": 0, "total": "0.00", "cash": "0.00", "to_deliver": "0.00"})

    def test_rejects_wrong_values_and_bookings_that_did_not_happen(self):
        self.assertEqual(self.tip("0").status_code, 400)
        self.assertEqual(self.tip("1000", "cheque").status_code, 400)
        self.act(self.booking, "no-show")
        self.assertEqual(self.tip().status_code, 409)

    def test_a_booking_covered_by_a_plan_accepts_tips(self):
        package = self.bought()
        self.act(self.booking, "package", customer_package=package)
        self.assertEqual(self.tip().status_code, 201)

    def test_summary_filters_by_local_day_and_branch(self):
        self.tip()
        today = timezone.localdate()
        tomorrow = today + timedelta(days=1)
        self.assertEqual(self.summary(date_from=today, date_to=today)["totals"]["count"], 1)
        self.assertEqual(self.summary(date_from=tomorrow)["totals"]["count"], 0)
        self.assertEqual(self.summary(branch=str(self.branch.id))["totals"]["count"], 1)

    def test_roles(self):
        reception, _ = self.member("recepcion@example.com", Membership.Role.RECEPTION)
        accounting, _ = self.member("contador@example.com", Membership.Role.ACCOUNTING)
        worker, membership = self.member("ana@example.com", Membership.Role.WORKER)
        self.worker.membership = membership
        self.worker.save()
        tip = self.tip(client=reception)
        self.assertEqual(tip.status_code, 201)
        self.assertEqual(reception.get(SUMMARY).status_code, 403)
        self.assertEqual(self.summary(client=accounting)["totals"]["count"], 1)
        for client in (accounting, worker):
            self.assertEqual(self.tip(client=client).status_code, 403)
            self.assertEqual(self.undo(tip.data[0]["id"], client=client).status_code, 403)

    def test_denied_branch_and_other_company(self):
        tip = self.tip().data[0]["id"]
        manager, membership = self.member("jefa@example.com", Membership.Role.MANAGER)
        for permission in ("sales.write", "commissions.read"):
            PermissionGrant.objects.create(
                membership=membership, permission=permission, effect="deny", branch=self.branch,
            )
        self.assertEqual(self.tip(client=manager).status_code, 404)
        self.assertEqual(self.summary(client=manager)["totals"]["count"], 0)

        other = make_company("agenda-b", "Agenda B")
        user = make_user("owner-b@example.com")
        make_membership(user, other, Membership.Role.OWNER)
        stranger = tenant_client(user, make_context(user, other))
        self.assertEqual(stranger.get(self.url).status_code, 404)
        self.assertEqual(self.undo(tip, client=stranger).status_code, 404)
        self.assertEqual(self.summary(client=stranger)["totals"]["count"], 0)
