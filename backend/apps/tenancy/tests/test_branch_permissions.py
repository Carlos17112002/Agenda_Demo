from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.tests.utils import BookingScenarioMixin, local_dt
from apps.identity.models import Membership, PermissionGrant
from apps.inventory.models import Product, StockBalance, Warehouse
from apps.sales.models import Sale, SaleLine
from apps.tenancy.models import Branch
from apps.tenancy.tests.utils import make_context, make_membership, make_user, tenant_client
from apps.workforce.models import BlockedSlot, BranchClosure, Break, TimeOff


class BranchDenyTests(BookingScenarioMixin, TestCase):
    """A deny on one branch must hold for existing rows, not only for new ones."""

    def setUp(self):
        self.build_scenario()
        self.north = Branch.objects.create(company=self.company, name="Norte", code="NORTE")
        self.user = make_user("admin@example.com")
        self.member = make_membership(self.user, self.company, Membership.Role.ADMIN)
        self.member_client = tenant_client(self.user, make_context(self.user, self.company))

    def deny(self, *permissions):
        for permission in permissions:
            PermissionGrant.objects.create(
                membership=self.member, permission=permission, effect="deny", branch=self.branch,
            )

    def test_denied_branch_bookings_are_hidden_and_cannot_be_changed(self):
        booking_id = self.create_booking().data["id"]
        self.deny("bookings.read", "bookings.write")
        url = f"/api/v1/bookings/{booking_id}/"

        self.assertEqual(self.member_client.get("/api/v1/bookings/").data["count"], 0)
        self.assertEqual(self.member_client.get(url).status_code, 404)
        self.assertEqual(
            self.member_client.patch(url, {"notes": "x"}, format="json").status_code, 404,
        )
        for action in ("confirm", "cancel", "complete", "no-show"):
            response = self.member_client.post(f"{url}{action}/", {}, format="json")
            self.assertEqual(response.status_code, 404, action)
        self.assertEqual(Booking.objects.get().status, Booking.Status.SCHEDULED)
        self.assertEqual(self.availability(client=self.member_client).status_code, 403)

    def test_write_deny_keeps_the_branch_readable(self):
        booking_id = self.create_booking().data["id"]
        self.deny("bookings.write")
        url = f"/api/v1/bookings/{booking_id}/"

        self.assertEqual(self.member_client.get(url).status_code, 200)
        self.assertEqual(
            self.member_client.post(f"{url}cancel/", {}, format="json").status_code, 404,
        )

    def test_other_branches_and_members_are_unaffected(self):
        booking_id = self.create_booking().data["id"]
        PermissionGrant.objects.create(
            membership=self.member, permission="bookings.write", effect="deny", branch=self.north,
        )
        url = f"/api/v1/bookings/{booking_id}/"
        self.assertEqual(
            self.member_client.post(f"{url}confirm/", {}, format="json").status_code, 200,
        )
        self.deny("bookings.read", "bookings.write")
        self.assertEqual(self.client.post(f"{url}cancel/", {}, format="json").status_code, 200)

    def test_warehouse_of_denied_branch_is_blocked(self):
        warehouse = Warehouse.objects.create(
            company=self.company, branch=self.branch, name="Central", code="CEN",
        )
        shared = Warehouse.objects.create(company=self.company, name="Anexo", code="ANE")
        product = Product.objects.create(company=self.company, sku="P", name="Producto")
        for place in (warehouse, shared):
            StockBalance.objects.create(
                company=self.company, warehouse=place, product=product,
                quantity=Decimal("3"), average_cost=Decimal("10"),
            )
        self.deny("inventory.read", "inventory.write")

        def entry(place):
            return self.member_client.post("/api/v1/inventory/movements/", {
                "warehouse": str(place.id), "product": str(product.id),
                "kind": "entry", "quantity": "1", "unit_cost": "10",
            }, format="json").status_code

        self.assertEqual(entry(warehouse), 403)
        self.assertEqual(entry(shared), 201)
        stock = self.member_client.get("/api/v1/inventory/stock/").data["results"]
        self.assertEqual([str(row["warehouse"]) for row in stock], [str(shared.id)])
        rotation = self.member_client.get("/api/v1/inventory/stock/rotation/").data["results"]
        self.assertEqual([row["warehouse"] for row in rotation], [str(shared.id)])

    def test_reports_leave_out_denied_branch(self):
        for branch, price in ((self.branch, "1000"), (self.north, "300")):
            sale = Sale.objects.create(
                company=self.company, branch=branch, status=Sale.Status.COMPLETED,
                completed_at=timezone.now(),
            )
            SaleLine.objects.create(
                company=self.company, sale=sale, kind=SaleLine.Kind.SERVICE,
                service=self.service, description="Corte", quantity=Decimal("1"),
                unit_price=Decimal(price),
            )
        self.deny("reports.read")

        response = self.member_client.get("/api/v1/reports/sales-summary/")

        self.assertEqual(response.data["totals"]["total"], "300.00")
        self.assertEqual([row["branch_name"] for row in response.data["by_branch"]], ["Norte"])
        denied = self.member_client.get(
            "/api/v1/reports/sales-summary/", {"branch": str(self.branch.id)},
        )
        self.assertEqual(denied.status_code, 403)


class ScheduleUpdateTests(BookingScenarioMixin, TestCase):
    """Models without an ``active`` field must be editable."""

    def setUp(self):
        self.build_scenario()

    def test_schedule_records_can_be_edited(self):
        window = {"starts_at": local_dt(self.day, 10), "ends_at": local_dt(self.day, 11)}
        scope = {"company": self.company, "branch": self.branch}
        worker = {**scope, "worker": self.worker}
        new_end = {"ends_at": local_dt(self.day, 12).isoformat()}
        cases = [
            ("working-hours", self.shift, {"end_time": "14:00"}),
            ("breaks", Break.objects.create(
                **worker, weekday=self.day.weekday(), start_time="12:00", end_time="12:30",
            ), {"end_time": "12:45"}),
            ("time-off", TimeOff.objects.create(**worker, **window), new_end),
            ("blocked-slots", BlockedSlot.objects.create(**worker, **window), new_end),
            ("branch-closures", BranchClosure.objects.create(**scope, **window), new_end),
        ]
        for route, instance, payload in cases:
            with self.subTest(route=route):
                response = self.client.patch(
                    f"/api/v1/{route}/{instance.id}/", payload, format="json",
                )
                self.assertEqual(response.status_code, 200, response.data)
