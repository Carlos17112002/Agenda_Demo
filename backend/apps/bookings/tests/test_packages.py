import threading
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from django.db import connection, connections
from django.test import TestCase, TransactionTestCase

from apps.audit.models import AuditEvent
from apps.bookings.models import Booking
from apps.bookings.receipt_pdf import generate_booking_receipt_pdf
from apps.bookings.services import create_booking
from apps.catalog.models import Service, SessionPackage
from apps.customers.models import Customer
from apps.identity.models import Membership, PermissionGrant
from apps.sales.errors import PackageUnavailable
from apps.sales.models import (
    BookingCommission, CashSession, CommissionRate, CustomerPackage, PaymentRecord, Sale,
)
from apps.tenancy.tests.utils import (
    make_company, make_context, make_membership, make_user, tenant_client,
)

from .utils import BookingScenarioMixin, future_day, local_dt

PLANS = "/api/v1/session-packages/"
BALANCES = "/api/v1/customer-packages/"
OPTIONS = "/api/v1/bookings/package-options/"


class PackageScenarioMixin(BookingScenarioMixin):
    def build_packages(self, sessions=3, price="30000", validity=None):
        self.build_scenario()
        self.plan = SessionPackage.objects.create(
            company=self.company, name="Pack corte", session_count=sessions,
            price=Decimal(price), validity_days=validity,
        )
        self.plan.services.add(self.service)

    def sell(self, client=None, **overrides):
        return (client or self.client).post(BALANCES, {
            "branch": str(self.branch.id), "customer": str(self.customer.id),
            "package": str(self.plan.id), "method": "transfer", **overrides,
        }, format="json")

    def bought(self, **overrides):
        response = self.sell(**overrides)
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["id"]

    def remaining(self, package_id):
        return self.client.get(f"{BALANCES}{package_id}/").data["sessions_remaining"]

    def act(self, booking_id, action, client=None, **payload):
        return (client or self.client).post(
            f"/api/v1/bookings/{booking_id}/{action}/", payload, format="json",
        )

    def member(self, email, role):
        user = make_user(email)
        membership = make_membership(user, self.company, role)
        return tenant_client(user, make_context(user, self.company)), membership


class SessionPackageCatalogTests(PackageScenarioMixin, TestCase):
    def setUp(self):
        self.build_packages()

    def create(self, client=None, **overrides):
        return (client or self.client).post(PLANS, {
            "name": "Pack nuevo", "session_count": 10, "price": "100000", "validity_days": 90,
            "services": [str(self.service.id)], **overrides,
        }, format="json")

    def test_create_edit_and_deactivate(self):
        created = self.create()
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["service_names"], ["Corte"])
        url = f"{PLANS}{created.data['id']}/"
        self.assertEqual(self.client.patch(url, {"price": "90000"}, format="json").status_code, 200)
        self.assertEqual(self.client.delete(url).status_code, 204)
        names = [row["name"] for row in self.client.get(PLANS, {"active": "true"}).data["results"]]
        self.assertEqual(names, ["Pack corte"])

    def test_rejects_invalid_plans(self):
        other = make_company("empresa-b", "Empresa B")
        foreign = Service.objects.create(company=other, name="Ajeno")
        for field, value in (
            ("services", []), ("services", [str(foreign.id)]), ("session_count", 0),
            ("price", "-1"), ("validity_days", 0), ("name", "pack CORTE"),
        ):
            with self.subTest(field=field, value=value):
                response = self.create(**{field: value})
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn(field, response.data)

    def test_reception_reads_and_sells_but_does_not_edit(self):
        reception, _ = self.member("reception@example.com", Membership.Role.RECEPTION)
        self.assertEqual(reception.get(PLANS).status_code, 200)
        self.assertEqual(self.create(client=reception).status_code, 403)
        self.assertEqual(self.sell(client=reception).status_code, 201)


class PackageSaleTests(PackageScenarioMixin, TestCase):
    def setUp(self):
        self.build_packages(validity=30)

    def test_selling_charges_a_sale_and_opens_the_balance(self):
        response = self.sell()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["sessions_remaining"], 3)
        self.assertEqual(response.data["session_value"], "10000.00")
        self.assertEqual(response.data["price"], "30000.00")
        self.assertEqual(response.data["expires_on"], future_day(30).isoformat())
        sale = Sale.objects.get()
        self.assertEqual((sale.status, sale.total, sale.paid_total),
                         (Sale.Status.COMPLETED, Decimal("30000"), Decimal("30000")))
        summary = self.client.get("/api/v1/reports/sales-summary/")
        self.assertEqual(summary.data["totals"]["total"], "30000.00")

    def test_cash_goes_to_the_open_cash_session_or_nothing_is_sold(self):
        rejected = self.sell(method="cash")
        self.assertEqual(rejected.status_code, 409)
        self.assertIn("caja", rejected.data["detail"])
        self.assertFalse(Sale.objects.exists())

        cash = CashSession.objects.create(company=self.company, branch=self.branch)
        self.assertEqual(self.sell(method="cash").status_code, 201)
        self.assertEqual(cash.cash_sales_total, Decimal("30000"))

    def test_generic_sale_shares_the_discount_between_its_lines(self):
        sale = self.client.post("/api/v1/sales/", {
            "branch": str(self.branch.id), "customer": str(self.customer.id), "discount": "9000",
            "lines": [{"package": str(self.plan.id), "quantity": "1"},
                      {"service": str(self.service.id), "quantity": "1"}],
        }, format="json")
        self.assertEqual(sale.status_code, 201, sale.data)
        self.assertFalse(CustomerPackage.objects.exists())
        done = self.client.post(f"/api/v1/sales/{sale.data['id']}/complete/", {
            "payments": [{"method": "card", "amount": "36000"}],
        }, format="json")
        self.assertEqual(done.status_code, 200, done.data)
        balance = CustomerPackage.objects.get()
        self.assertEqual(balance.session_value, Decimal("8000"))
        # Completing twice must not issue the plan again.
        self.client.post(f"/api/v1/sales/{sale.data['id']}/complete/", {}, format="json")
        self.assertEqual(CustomerPackage.objects.count(), 1)
        # Its sale has more lines, so it cannot be undone from the plan.
        self.assertEqual(self.client.post(f"{BALANCES}{balance.id}/cancel/").status_code, 409)

    def test_a_sale_with_a_plan_needs_one_customer_and_one_unit(self):
        base = {"branch": str(self.branch.id), "customer": str(self.customer.id)}
        line = {"package": str(self.plan.id), "quantity": "1"}
        for payload in (
            {**base, "customer": None, "lines": [line]},
            {**base, "lines": [{**line, "quantity": "2"}]},
            {**base, "lines": [{**line, "service": str(self.service.id)}]},
        ):
            response = self.client.post("/api/v1/sales/", payload, format="json")
            self.assertEqual(response.status_code, 400, response.data)
        sale = self.client.post("/api/v1/sales/", {**base, "lines": [line]}, format="json").data
        response = self.client.patch(
            f"/api/v1/sales/{sale['id']}/", {"customer": None}, format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_editing_the_plan_does_not_change_what_was_sold(self):
        package_id = self.bought()
        color = Service.objects.create(company=self.company, name="Color")
        self.client.patch(f"{PLANS}{self.plan.id}/", {
            "name": "Otro", "session_count": 1, "services": [str(color.id)],
        }, format="json")
        current = self.client.get(f"{BALANCES}{package_id}/").data
        self.assertEqual((current["name"], current["session_count"], current["service_names"]),
                         ("Pack corte", 3, ["Corte"]))

    def test_inactive_or_foreign_plans_are_not_sold(self):
        other = make_company("empresa-b", "Empresa B")
        foreign = SessionPackage.objects.create(company=other, name="X", session_count=1, price=1)
        self.assertEqual(self.sell(package=str(foreign.id)).status_code, 400)
        stranger = Customer.objects.create(company=other, first_name="Beto")
        self.assertEqual(self.sell(customer=str(stranger.id)).status_code, 400)
        self.client.delete(f"{PLANS}{self.plan.id}/")
        self.assertEqual(self.sell().status_code, 400)
        self.assertFalse(Sale.objects.exists())

    def test_cancel_refunds_only_when_no_session_was_used(self):
        package_id = self.bought()
        booking = self.create_booking(customer_package=package_id).data

        blocked = self.client.post(f"{BALANCES}{package_id}/cancel/", {}, format="json")
        self.assertEqual(blocked.status_code, 409)
        self.assertEqual(Sale.objects.get().status, Sale.Status.COMPLETED)

        self.act(booking["id"], "cancel")
        done = self.client.post(
            f"{BALANCES}{package_id}/cancel/", {"reason": "Error"}, format="json",
        )
        self.assertEqual(done.status_code, 200, done.data)
        self.assertEqual(done.data["status"], "canceled")
        self.assertEqual(Sale.objects.get().status, Sale.Status.CANCELED)
        self.assertEqual(PaymentRecord.objects.get().status, PaymentRecord.Status.REFUNDED)
        self.assertEqual(self.create_booking(customer_package=package_id).status_code, 409)

    def test_balances_respect_company_role_and_branch(self):
        package_id = self.bought()
        stranger = make_user("b@example.com")
        other = make_company("empresa-b", "Empresa B")
        make_membership(stranger, other, Membership.Role.OWNER)
        outsider = tenant_client(stranger, make_context(stranger, other))
        self.assertEqual(outsider.get(f"{BALANCES}{package_id}/").status_code, 404)

        accounting, _ = self.member("conta@example.com", Membership.Role.ACCOUNTING)
        self.assertEqual(accounting.get(BALANCES).data["count"], 1)
        self.assertEqual(self.sell(client=accounting).status_code, 403)

        admin, membership = self.member("admin@example.com", Membership.Role.ADMIN)
        for permission in ("sales.read", "sales.write"):
            PermissionGrant.objects.create(
                membership=membership, permission=permission, effect="deny", branch=self.branch,
            )
        self.assertEqual(admin.get(BALANCES).data["count"], 0)
        self.assertEqual(self.sell(client=admin).status_code, 403)


class PackageBookingTests(PackageScenarioMixin, TestCase):
    def setUp(self):
        self.build_packages()
        self.package_id = self.bought()

    def book(self, hour=10, **overrides):
        return self.create_booking(
            local_dt(self.day, hour), **{"customer_package": self.package_id, **overrides},
        )

    def options(self, client=None, **overrides):
        return (client or self.client).get(OPTIONS, {
            "customer": str(self.customer.id), "service": str(self.service.id),
            "date": self.day.isoformat(), **overrides,
        })

    def test_booking_takes_a_session_and_canceling_returns_it(self):
        booking = self.book()
        self.assertEqual(booking.status_code, 201, booking.data)
        self.assertEqual(booking.data["customer_package_name"], "Pack corte")
        self.assertEqual(self.remaining(self.package_id), 2)

        self.act(booking.data["id"], "cancel")
        self.assertEqual(self.remaining(self.package_id), 3)
        self.assertEqual(self.act(
            booking.data["id"], "package", customer_package=None).status_code, 409)

    def test_no_show_spends_the_session_until_staff_returns_it(self):
        booking = self.book().data
        self.act(booking["id"], "no-show")
        self.assertEqual(self.remaining(self.package_id), 2)
        returned = self.act(booking["id"], "package", customer_package=None)
        self.assertEqual(returned.status_code, 200, returned.data)
        self.assertIsNone(returned.data["customer_package"])
        self.assertEqual(self.remaining(self.package_id), 3)
        self.assertTrue(AuditEvent.objects.filter(action="booking.package_returned").exists())

    def test_no_more_bookings_than_sessions(self):
        for hour in (9, 10, 11):
            self.assertEqual(self.book(hour).status_code, 201)
        full = self.book(12)
        self.assertEqual(full.status_code, 409)
        self.assertIn("sesiones", full.data["detail"])
        self.assertEqual(self.options().data, [])
        self.assertEqual(Booking.objects.count(), 3)

    def test_plan_only_covers_its_customer_and_services(self):
        color = Service.objects.create(company=self.company, name="Color", duration_minutes=30)
        self.assertEqual(self.book(service=str(color.id)).status_code, 409)
        friend = Customer.objects.create(company=self.company, first_name="Eva")
        self.assertEqual(self.book(customer=str(friend.id)).status_code, 400)
        self.assertEqual(self.options(service=str(color.id)).data, [])
        self.assertEqual(self.options(customer=str(friend.id)).data, [])
        self.assertFalse(Booking.objects.exists())

    def test_expiry_applies_to_the_day_of_the_appointment(self):
        CustomerPackage.objects.update(expires_on=self.day)
        self.assertEqual(len(self.options().data), 1)
        booking = self.book()
        self.assertEqual(booking.status_code, 201, booking.data)
        late = local_dt(self.day + timedelta(days=7), 10)
        self.assertEqual(self.options(date=late.date().isoformat()).data, [])
        self.assertEqual(self.create_booking(
            late, customer_package=self.package_id).status_code, 409)
        moved = self.act(booking.data["id"], "reschedule", start_at=late.isoformat())
        self.assertEqual(moved.status_code, 409)
        self.assertIn("vence", moved.data["detail"])

    def test_options_put_first_the_plan_that_expires_sooner(self):
        self.plan.validity_days = 60
        self.plan.save()
        sooner = self.bought()
        self.assertEqual([row["id"] for row in self.options().data], [sooner, self.package_id])

    def test_attach_to_an_existing_booking(self):
        booking = self.create_booking().data
        self.assertIsNone(booking["customer_package"])
        attached = self.act(booking["id"], "package", customer_package=self.package_id)
        self.assertEqual(attached.status_code, 200, attached.data)
        self.assertEqual(self.remaining(self.package_id), 2)
        # Repeating the request does not spend another session.
        self.act(booking["id"], "package", customer_package=self.package_id)
        self.assertEqual(self.remaining(self.package_id), 2)
        content = generate_booking_receipt_pdf(Booking.objects.get())
        self.assertTrue(content.startswith(b"%PDF"))

    def test_series_takes_one_session_each_or_books_nothing(self):
        def recurring(count):
            return self.client.post("/api/v1/bookings/recurring/", {
                **self.booking_payload(), "interval_weeks": 1, "occurrence_count": count,
                "customer_package": self.package_id,
            }, format="json")

        self.assertEqual(recurring(4).status_code, 409)
        self.assertFalse(Booking.objects.exists())
        self.assertEqual(recurring(3).status_code, 201)
        self.assertEqual(self.remaining(self.package_id), 0)

    def test_commission_uses_what_the_customer_paid_per_session(self):
        CommissionRate.objects.create(
            company=self.company, worker=self.worker, service=self.service, percentage=10,
        )
        booking = self.book().data
        self.assertEqual(self.act(booking["id"], "complete").status_code, 200)
        commission = BookingCommission.objects.get()
        self.assertEqual((commission.base_amount, commission.amount),
                         (Decimal("10000"), Decimal("1000")))
        self.assertEqual(self.act(
            booking["id"], "package", customer_package=None).status_code, 409)

    def test_workers_only_see_plans_of_customers_they_attend(self):
        worker, user, _ = self.add_worker("Bruno", email="bruno@example.com")
        client = tenant_client(user, make_context(user, self.company))
        self.assertEqual(self.options(client=client).data, [])
        self.create_booking(worker=str(worker.id))
        self.assertEqual(len(self.options(client=client).data), 1)
        self.assertNotIn("price", self.options(client=client).data[0])

    def test_plans_of_other_companies_cannot_be_linked(self):
        other = make_company("empresa-b", "Empresa B")
        user = make_user("b@example.com")
        make_membership(user, other, Membership.Role.OWNER)
        outsider = tenant_client(user, make_context(user, other))
        self.assertEqual(self.options(client=outsider).status_code, 400)

    def test_linking_a_plan_touches_the_booking_for_mobile_sync(self):
        booking = self.create_booking().data
        before = Booking.objects.get().updated_at
        self.act(booking["id"], "package", customer_package=self.package_id)
        self.assertGreater(Booking.objects.get().updated_at, before)


@skipUnless(connection.vendor == "postgresql", "Los bloqueos por fila requieren PostgreSQL.")
class PackageConcurrencyTests(PackageScenarioMixin, TransactionTestCase):
    def test_simultaneous_bookings_take_the_last_session_once(self):
        self.build_packages(sessions=1)
        other = self.add_worker()
        package = CustomerPackage.objects.get(pk=self.bought())
        barrier = threading.Barrier(2)
        results = []

        def book(worker):
            try:
                barrier.wait(timeout=10)
                create_booking(
                    company=self.company, branch=self.branch, service=self.service,
                    worker=worker, customer=self.customer, start_at=local_dt(self.day, 10),
                    customer_package=package,
                )
                results.append("created")
            except PackageUnavailable:
                results.append("rejected")
            finally:
                connections.close_all()

        threads = [threading.Thread(target=book, args=(worker,)) for worker in (self.worker, other)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(sorted(results), ["created", "rejected"])
        self.assertEqual(Booking.objects.count(), 1)
