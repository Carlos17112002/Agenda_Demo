from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.inventory.models import InventoryMovement
from apps.inventory.services import record_movement
from .utils import InventoryScenarioMixin


class InventoryRotationTests(InventoryScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario("rotacion-a")
        self.entry(quantity="10", cost="1000")
        self.day = timezone.localdate()
        InventoryMovement.objects.filter(company=self.company).update(
            created_at=timezone.now() - timedelta(days=1),
        )

    def sale(self, kind, quantity, warehouse=None, product=None):
        return record_movement(
            company=self.company, warehouse=warehouse or self.warehouse,
            product=product or self.product, kind=kind,
            direction=InventoryMovement.Direction.OUT, quantity=Decimal(quantity),
            reference_type="test", reference_id="rotation-test",
        )

    def test_rotation_uses_sales_and_service_consumption_against_average_stock(self):
        self.sale(InventoryMovement.Kind.SALE, "3")
        self.sale(InventoryMovement.Kind.SERVICE_CONSUMPTION, "1")
        # Other exits reduce stock but are not demand for the rotation metric.
        self.sale(InventoryMovement.Kind.EXIT, "1")
        response = self.client.get("/api/v1/inventory/stock/rotation/", {
            "date_from": self.day.isoformat(), "date_to": self.day.isoformat(),
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["totals_by_unit"][0]["consumed_quantity"], "4.000")
        self.assertEqual(response.data["totals_by_unit"][0]["turnover_ratio"], "0.533")
        self.assertEqual(response.data["results"][0]["opening_quantity"], "10.000")
        self.assertEqual(response.data["results"][0]["current_quantity"], "5.000")
        self.assertEqual(response.data["results"][0]["average_quantity"], "7.500")
        self.assertEqual(response.data["results"][0]["turnover_ratio"], "0.533")
        self.assertEqual(response.data["results"][0]["days_of_stock"], "1.2")

    def test_rotation_defaults_range_and_csv_export(self):
        response = self.client.get("/api/v1/inventory/stock/rotation/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["days"], 30)
        exported = self.client.get("/api/v1/inventory/stock/rotation/", {"fmt": "csv"})
        self.assertEqual(exported.status_code, status.HTTP_200_OK)
        self.assertIn("text/csv", exported["Content-Type"])
        self.assertIn("attachment;", exported["Content-Disposition"])
        self.assertIn("Consumo del período", exported.content.decode("utf-8-sig"))

        excel = self.client.get("/api/v1/inventory/stock/rotation/", {"fmt": "excel"})
        self.assertEqual(excel.status_code, status.HTTP_200_OK)
        self.assertIn("spreadsheetml.sheet", excel["Content-Type"])
        self.assertTrue(excel.content.startswith(b"PK"))

        pdf = self.client.get("/api/v1/inventory/stock/rotation/", {"fmt": "pdf"})
        self.assertEqual(pdf.status_code, status.HTTP_200_OK)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))

    def test_rotation_validates_date_order_and_tenant_warehouse(self):
        response = self.client.get("/api/v1/inventory/stock/rotation/", {
            "date_from": (self.day + timedelta(days=1)).isoformat(),
            "date_to": self.day.isoformat(),
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("date_to", response.data)

        foreign = self.foreign_objects("rotacion-b")
        response = self.client.get("/api/v1/inventory/stock/rotation/", {"warehouse": str(foreign["warehouse"].id)})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        response = self.client.get("/api/v1/inventory/stock/rotation/", {"date_from": "ayer"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
