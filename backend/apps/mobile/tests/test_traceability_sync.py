import uuid
from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.billing.tests.utils import BillingScenarioMixin
from apps.inventory.models import Product, StockBatch, StockSerial, Warehouse
from apps.mobile.resources import available_resources
from apps.mobile.sync import SYNC_REGISTRY
from apps.tenancy.models import Branch


class TraceabilitySyncRegistryTest(TestCase):
    def test_registra_lotes_y_series(self):
        self.assertIn("batches", SYNC_REGISTRY)
        self.assertIn("serials", SYNC_REGISTRY)
        self.assertEqual(SYNC_REGISTRY["serials"].permissions, ("inventory.read",))
        self.assertEqual(SYNC_REGISTRY["batches"].permissions, ("inventory.read",))

    def test_bootstrap_anuncia_lotes_y_series(self):
        resources = available_resources({"inventory.read"}, {"inventory": True})

        self.assertIn("batches", resources)
        self.assertIn("serials", resources)


class TraceabilityMovementOperationTest(BillingScenarioMixin, TestCase):
    def setUp(self):
        self.build_billing_scenario(slug="mobile-trace")
        self.branch = Branch.objects.create(
            company=self.company, name="Centro", code="CEN", timezone="America/Santiago",
        )
        self.warehouse = Warehouse.objects.create(
            company=self.company, branch=self.branch, name="Bodega", code="BOD",
        )

    def product(self, sku, **flags):
        return Product.objects.create(
            company=self.company, sku=sku, name=f"Producto {sku}",
            cost=Decimal("100"), price=Decimal("200"), **flags,
        )

    def post_movement(self, payload):
        return self.client.post("/api/v1/mobile/operations/", {"operations": [{
            "client_id": str(uuid.uuid4()),
            "type": "inventory.movement",
            "payload": payload,
        }]}, format="json")

    def movement_payload(self, product, **overrides):
        data = {
            "warehouse": str(self.warehouse.id),
            "product": str(product.id),
            "kind": "entry",
            "quantity": "2",
        }
        data.update(overrides)
        return data

    def test_movimiento_con_lote_crea_stock_batch(self):
        product = self.product("LOTE-1", track_batches=True)

        response = self.post_movement(self.movement_payload(
            product, lot_code="L-1", expires_on="2027-01-31",
        ))

        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.assertEqual(response.data["results"][0]["status"], "applied")
        batch = StockBatch.objects.get(company=self.company, lot_code="L-1")
        self.assertEqual(batch.quantity, Decimal("2"))
        self.assertEqual(batch.expires_on, date(2027, 1, 31))

    def test_movimiento_con_series_crea_stock_serial(self):
        product = self.product("SERIE-1", track_serials=True)

        response = self.post_movement(self.movement_payload(
            product, quantity="2", serials=["SN-1", "SN-2"],
        ))

        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.assertEqual(response.data["results"][0]["status"], "applied")
        serials = StockSerial.objects.filter(company=self.company).order_by("serial")
        self.assertEqual([row.serial for row in serials], ["SN-1", "SN-2"])
        self.assertTrue(all(row.status == StockSerial.Status.IN_STOCK for row in serials))
