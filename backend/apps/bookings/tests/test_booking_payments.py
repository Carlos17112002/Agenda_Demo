from decimal import Decimal

from django.test import TestCase

from apps.audit.models import AuditEvent
from apps.bookings.models import Booking
from apps.identity.models import Membership, PermissionGrant
from apps.sales.models import CashSession, PaymentRecord, Sale
from apps.tenancy.tests.utils import (
    make_company, make_context, make_membership, make_user, tenant_client,
)

from .test_packages import PackageScenarioMixin
from .utils import local_dt


class BookingPaymentTests(PackageScenarioMixin, TestCase):
    """The booking costs 15000."""

    def setUp(self):
        self.build_packages()
        self.booking = self.create_booking().data["id"]
        self.url = f"/api/v1/bookings/{self.booking}/payments/"

    def pay(self, amount, method="transfer", client=None, **extra):
        return (client or self.client).post(
            self.url, {"amount": amount, "method": method, **extra}, format="json",
        )

    def undo(self, payment_id, client=None):
        return (client or self.client).post(f"{self.url}{payment_id}/undo/", {}, format="json")

    def open_cash(self):
        response = self.client.post("/api/v1/cash-sessions/", {
            "branch": str(self.branch.id), "opening_amount": "1000",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return CashSession.objects.get(pk=response.data["id"])

    def assertMoney(self, response, paid, balance):
        self.assertIn(response.status_code, (200, 201), response.data)
        self.assertEqual((response.data["paid"], response.data["balance"]), (paid, balance))

    def test_unpaid_booking_owes_its_price(self):
        response = self.client.get(self.url)
        self.assertMoney(response, "0.00", "15000.00")
        self.assertEqual(response.data["payments"], [])
        self.assertFalse(Sale.objects.exists())

    def test_deposit_then_rest_is_one_sale(self):
        first = self.pay("5000", reference="Banco 123")
        self.assertEqual(first.status_code, 201)
        self.assertMoney(first, "5000.00", "10000.00")
        self.assertEqual(first.data["payments"][0]["reference"], "Banco 123")
        self.assertEqual(Sale.objects.get().status, Sale.Status.DRAFT)

        second = self.pay("10000", "card")
        self.assertMoney(second, "15000.00", "0.00")
        self.assertEqual([p["amount"] for p in second.data["payments"]], ["5000.00", "10000.00"])
        sale = Sale.objects.get()
        self.assertEqual(sale.status, Sale.Status.COMPLETED)
        self.assertEqual(sale.customer, self.customer)
        self.assertTrue(AuditEvent.objects.filter(action="booking.payment_recorded").exists())
        self.assertEqual(self.pay("1").status_code, 409)

    def test_reports_count_the_sale_once_when_fully_paid(self):
        from apps.reports.services import sales_summary
        self.pay("5000")
        self.assertEqual(sales_summary(company=self.company)["totals"]["sales"], 0)
        self.pay("10000")
        totals = sales_summary(company=self.company)["totals"]
        self.assertEqual((totals["sales"], Decimal(totals["total"]), Decimal(totals["paid"])),
                         (1, Decimal("15000"), Decimal("15000")))

    def test_rejects_wrong_amounts(self):
        self.assertEqual(self.pay("0").status_code, 400)
        self.assertEqual(self.pay("15001").status_code, 400)
        self.assertFalse(Sale.objects.exists())
        self.pay("5000")
        self.assertEqual(self.pay("10001").status_code, 400)

    def test_cash_deposit_enters_the_open_drawer(self):
        self.assertEqual(self.pay("5000", "cash").status_code, 409)
        self.assertFalse(Sale.objects.exists())
        drawer = self.open_cash()
        self.assertMoney(self.pay("5000", "cash"), "5000.00", "10000.00")
        self.assertEqual(drawer.expected_cash, Decimal("6000"))
        self.assertMoney(self.pay("10000", "cash"), "15000.00", "0.00")
        drawer = CashSession.objects.get()
        self.assertEqual(drawer.expected_cash, Decimal("16000"))

    def test_undo_the_only_payment_cancels_the_sale(self):
        payment = self.pay("5000").data["payments"][0]["id"]
        self.assertMoney(self.undo(payment), "0.00", "15000.00")
        self.assertEqual(Sale.objects.get().status, Sale.Status.CANCELED)
        self.assertEqual(PaymentRecord.objects.get().status, PaymentRecord.Status.REFUNDED)
        self.assertEqual(self.undo(payment).status_code, 404)
        self.assertMoney(self.pay("7000"), "7000.00", "8000.00")
        self.assertEqual(Sale.objects.count(), 2)

    def test_undo_one_payment_reopens_a_paid_booking(self):
        self.pay("5000")
        last = self.pay("10000").data["payments"][1]["id"]
        self.assertMoney(self.undo(last), "5000.00", "10000.00")
        sale = Sale.objects.get()
        self.assertEqual((sale.status, sale.completed_at), (Sale.Status.DRAFT, None))
        self.assertMoney(self.pay("10000"), "15000.00", "0.00")

    def test_cash_of_a_closed_drawer_cannot_be_undone(self):
        drawer = self.open_cash()
        payment = self.pay("5000", "cash").data["payments"][0]["id"]
        self.client.post(f"/api/v1/cash-sessions/{drawer.id}/close/",
                         {"closing_amount": "6000"}, format="json")
        self.assertEqual(self.undo(payment).status_code, 409)
        sale = Sale.objects.get()
        self.assertEqual(
            self.client.post(f"/api/v1/sales/{sale.id}/cancel/", {}, format="json").status_code, 409,
        )
        self.assertMoney(self.client.get(self.url), "5000.00", "10000.00")

    def test_undone_cash_does_not_block_canceling_the_sale_later(self):
        drawer = self.open_cash()
        self.pay("2000")
        cash = self.pay("5000", "cash").data["payments"][1]["id"]
        self.assertMoney(self.undo(cash), "2000.00", "13000.00")
        self.client.post(f"/api/v1/cash-sessions/{drawer.id}/close/",
                         {"closing_amount": "1000"}, format="json")
        sale = Sale.objects.get()
        response = self.client.post(f"/api/v1/sales/{sale.id}/cancel/", {}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertMoney(self.client.get(self.url), "0.00", "15000.00")

    def test_canceled_booking_keeps_its_deposit_until_returned(self):
        payment = self.pay("5000").data["payments"][0]["id"]
        self.assertEqual(self.act(self.booking, "cancel").status_code, 200)
        self.assertMoney(self.client.get(self.url), "5000.00", "10000.00")
        self.assertEqual(self.pay("1000").status_code, 409)
        self.assertMoney(self.undo(payment), "0.00", "15000.00")

    def keep(self, client=None):
        return (client or self.client).post(f"{self.url}keep/", {}, format="json")

    def test_kept_deposit_counts_as_income(self):
        from apps.reports.services import sales_summary
        self.assertEqual(self.keep().status_code, 409)
        self.pay("5000")
        self.assertEqual(self.keep().status_code, 409)
        self.act(self.booking, "no-show")
        response = self.keep()
        self.assertMoney(response, "5000.00", "0.00")
        self.assertTrue(response.data["kept"])
        totals = sales_summary(company=self.company)["totals"]
        self.assertEqual((totals["sales"], Decimal(totals["total"]), Decimal(totals["paid"]),
                          Decimal(totals["discounts"])),
                         (1, Decimal("5000"), Decimal("5000"), Decimal("0")))
        self.assertEqual(self.keep().status_code, 409)

    def test_kept_deposit_can_still_be_returned(self):
        payment = self.pay("5000").data["payments"][0]["id"]
        self.act(self.booking, "cancel")
        self.assertTrue(self.keep().data["kept"])
        response = self.undo(payment)
        self.assertMoney(response, "0.00", "15000.00")
        self.assertFalse(response.data["kept"])
        self.assertEqual(self.keep().status_code, 409)

    def test_returning_part_of_a_kept_deposit_restores_the_price(self):
        self.pay("5000")
        second = self.pay("2000").data["payments"][1]["id"]
        self.act(self.booking, "no-show")
        self.assertMoney(self.keep(), "7000.00", "0.00")
        response = self.undo(second)
        self.assertMoney(response, "5000.00", "10000.00")
        self.assertFalse(response.data["kept"])

    def test_keeping_a_deposit_requires_sales_write(self):
        self.pay("5000")
        self.act(self.booking, "no-show")
        accounting, _ = self.member("contador@example.com", Membership.Role.ACCOUNTING)
        self.assertEqual(self.keep(client=accounting).status_code, 403)

    def test_completed_booking_can_pay_the_rest(self):
        self.pay("5000")
        Booking.objects.filter(pk=self.booking).update(status=Booking.Status.COMPLETED)
        self.assertMoney(self.pay("10000"), "15000.00", "0.00")

    def test_plan_and_payments_exclude_each_other(self):
        package = self.bought()
        payment = self.pay("5000").data["payments"][0]["id"]
        self.assertEqual(self.act(self.booking, "package", customer_package=package).status_code, 409)
        self.undo(payment)
        self.assertEqual(self.act(self.booking, "package", customer_package=package).status_code, 200)
        self.assertEqual(self.pay("5000").status_code, 409)

    def test_charges_the_agreed_price_of_an_inactive_service(self):
        self.service.price = Decimal("20000")
        self.service.active = False
        self.service.save()
        self.assertMoney(self.pay("5000"), "5000.00", "10000.00")

    def test_draft_total_cannot_drop_below_the_deposit(self):
        self.pay("5000")
        url = f"/api/v1/sales/{Sale.objects.get().id}/"
        self.assertEqual(self.client.patch(url, {"discount": "10001"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"discount": "3000"}, format="json").status_code, 200)
        self.assertMoney(self.client.get(self.url), "5000.00", "7000.00")

    def test_sales_endpoint_completes_with_what_is_missing(self):
        self.pay("5000")
        url = f"/api/v1/sales/{Sale.objects.get().id}/complete/"

        def complete(amount):
            return self.client.post(
                url, {"payments": [{"method": "card", "amount": amount}]}, format="json",
            ).status_code
        self.assertEqual(complete("15000"), 400)
        self.assertEqual(complete("10000"), 200)
        self.assertMoney(self.client.get(self.url), "15000.00", "0.00")

    def test_roles(self):
        reception, _ = self.member("recepcion@example.com", Membership.Role.RECEPTION)
        accounting, _ = self.member("contador@example.com", Membership.Role.ACCOUNTING)
        worker, membership = self.member("ana@example.com", Membership.Role.WORKER)
        self.worker.membership = membership
        self.worker.save()
        payment = self.pay("5000", client=reception)
        self.assertMoney(payment, "5000.00", "10000.00")
        self.assertEqual(accounting.get(self.url).status_code, 200)
        for client in (accounting, worker):
            self.assertEqual(self.pay("1000", client=client).status_code, 403)
            self.assertEqual(
                self.undo(payment.data["payments"][0]["id"], client=client).status_code, 403)
        self.assertEqual(worker.get(self.url).status_code, 403)

    def test_denied_branch_and_other_company(self):
        reception, membership = self.member("recepcion@example.com", Membership.Role.RECEPTION)
        PermissionGrant.objects.create(
            membership=membership, permission="sales.write", effect="deny", branch=self.branch,
        )
        self.assertEqual(self.pay("5000", client=reception).status_code, 404)

        other = make_company("agenda-b", "Agenda B")
        user = make_user("owner-b@example.com")
        make_membership(user, other, Membership.Role.OWNER)
        stranger = tenant_client(user, make_context(user, other))
        self.assertEqual(stranger.get(self.url).status_code, 404)
        self.assertEqual(self.pay("5000", client=stranger).status_code, 404)

    def test_payment_of_another_booking_is_not_found(self):
        other = self.create_booking(local_dt(self.day, 11)).data["id"]
        payment = self.client.post(f"/api/v1/bookings/{other}/payments/", {
            "amount": "5000", "method": "transfer",
        }, format="json").data["payments"][0]["id"]
        self.assertEqual(self.undo(payment).status_code, 404)
