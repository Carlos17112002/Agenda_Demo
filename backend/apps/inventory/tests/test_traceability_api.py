from datetime import date, timedelta
from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from apps.inventory.models import StockBatch, StockSerial
from apps.inventory.tests.utils import InventoryScenarioMixin
from apps.tenancy.tests.utils import make_company


class TraceabilityApiTests(InventoryScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario()

    def batch(self, lot_code, expires_on=None, quantity="2", warehouse=None, product=None):
        return StockBatch.objects.create(
            company=self.company, warehouse=warehouse or self.warehouse,
            product=product or self.product, lot_code=lot_code,
            expires_on=expires_on, quantity=Decimal(quantity),
        )

    def serial(self, number, status=StockSerial.Status.IN_STOCK, batch=None):
        return StockSerial.objects.create(
            company=self.company, warehouse=self.warehouse, product=self.product,
            serial=number, status=status, batch=batch,
        )

    def list_lot_codes(self, response):
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return {row["lot_code"] for row in response.json()["results"]}

    def test_batches_filter_by_expiring_and_expired(self):
        self.batch("L-PRONTO", date.today() + timedelta(days=10))
        self.batch("L-VENCIDO", date.today() - timedelta(days=1))
        self.batch("L-LEJANO", date.today() + timedelta(days=200))

        expiring = self.client.get("/api/v1/inventory/batches/", {"expiring": 30})
        expired = self.client.get("/api/v1/inventory/batches/", {"expired": "true"})

        self.assertEqual(self.list_lot_codes(expiring), {"L-PRONTO"})
        self.assertEqual(self.list_lot_codes(expired), {"L-VENCIDO"})

    def test_batches_filter_by_warehouse_and_positive(self):
        self.batch("L-CENTRAL")
        self.batch("L-VACIO", quantity="0")
        self.batch("L-ANEXO", warehouse=self.warehouse2)

        response = self.client.get(
            "/api/v1/inventory/batches/",
            {"warehouse": str(self.warehouse.id), "positive": "true"},
        )

        self.assertEqual(self.list_lot_codes(response), {"L-CENTRAL"})

    def test_batch_serializer_reports_expiry_status(self):
        self.batch("L-PRONTO", date.today() + timedelta(days=5))

        response = self.client.get("/api/v1/inventory/batches/", {"q": "pronto"})

        row = response.json()["results"][0]
        self.assertEqual(row["expiry_status"], "expiring")
        self.assertEqual(row["warehouse_name"], "Central")
        self.assertEqual(row["product_sku"], "SKU-1")

    def test_product_batches_action(self):
        self.batch("L-1")
        self.batch("L-2", warehouse=self.warehouse2)

        response = self.client.get(f"/api/v1/inventory/products/{self.product.id}/batches/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual({row["lot_code"] for row in response.data}, {"L-1", "L-2"})

    def test_serials_search_and_filters(self):
        self.serial("SN-1")
        self.serial("SN-2", status=StockSerial.Status.SOLD)
        self.serial("OTRO-9")

        found = self.client.get("/api/v1/inventory/serials/", {"q": "sn-"})
        in_stock = self.client.get("/api/v1/inventory/serials/", {"status": "in_stock"})
        by_warehouse = self.client.get(
            "/api/v1/inventory/serials/", {"warehouse": str(self.warehouse.id)},
        )

        self.assertEqual(
            {row["serial"] for row in found.json()["results"]}, {"SN-1", "SN-2"},
        )
        self.assertEqual(
            {row["serial"] for row in in_stock.json()["results"]}, {"SN-1", "OTRO-9"},
        )
        self.assertEqual(len(by_warehouse.json()["results"]), 3)

    def test_serial_serializer_reports_sale_and_status(self):
        self.serial("SN-1", status=StockSerial.Status.SOLD)

        response = self.client.get("/api/v1/inventory/serials/", {"q": "SN-1"})

        row = response.json()["results"][0]
        self.assertEqual(row["status_display"], "Vendida")
        self.assertIsNone(row["sale"])
        self.assertIsNone(row["sale_number"])

    def test_product_serials_action(self):
        self.serial("SN-1")
        self.serial("SN-2")

        response = self.client.get(f"/api/v1/inventory/products/{self.product.id}/serials/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual({row["serial"] for row in response.data}, {"SN-1", "SN-2"})

    def test_batches_and_serials_are_tenant_scoped(self):
        other = make_company("inventario-otro", "Otra")
        foreign_lot = StockBatch.objects.create(
            company=other, warehouse=self.warehouse, product=self.product,
            lot_code="L-AJENO", quantity=Decimal("1"),
        )
        foreign_serial = StockSerial.objects.create(
            company=other, warehouse=self.warehouse, product=self.product, serial="SN-AJENO",
        )
        self.batch("L-PROPIO")
        self.serial("SN-PROPIO")

        batches = self.client.get("/api/v1/inventory/batches/")
        serials = self.client.get("/api/v1/inventory/serials/")
        foreign_detail = self.client.get(f"/api/v1/inventory/serials/{foreign_serial.id}/")

        self.assertEqual(self.list_lot_codes(batches), {"L-PROPIO"})
        self.assertEqual({row["serial"] for row in serials.json()["results"]}, {"SN-PROPIO"})
        self.assertEqual(foreign_detail.status_code, status.HTTP_404_NOT_FOUND)
        self.assertNotEqual(foreign_lot.company_id, self.company.id)

    def test_movement_without_lot_responds_needs_batch(self):
        self.product.track_batches = True
        self.product.save(update_fields=["track_batches"])

        response = self.client.post("/api/v1/inventory/movements/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
            "kind": "entry", "quantity": "2",
        }, format="json")

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertIn("lote", response.json()["detail"].lower())

    def test_movement_without_serials_responds_needs_serials(self):
        self.product.track_serials = True
        self.product.save(update_fields=["track_serials"])

        response = self.client.post("/api/v1/inventory/movements/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
            "kind": "entry", "quantity": "1",
        }, format="json")

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertIn("serie", response.json()["detail"].lower())
