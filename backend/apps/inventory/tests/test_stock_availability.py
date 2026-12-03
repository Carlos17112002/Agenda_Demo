from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from apps.inventory.models import ProductVariant
from apps.inventory.tests.utils import InventoryScenarioMixin


class StockAvailabilityTests(InventoryScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario()

    def test_stock_payload_includes_reserved_available_and_limits(self):
        self.product.min_stock = Decimal("2")
        self.product.max_stock = Decimal("20")
        self.product.save(update_fields=["min_stock", "max_stock"])
        variant = ProductVariant.objects.create(
            company=self.company, product=self.product, sku="VAR-1", name="Rubio / M",
        )
        self.client.post("/api/v1/inventory/movements/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
            "variant": str(variant.id), "kind": "entry", "quantity": "3",
        }, format="json")

        response = self.client.get("/api/v1/inventory/stock/", {"product": str(self.product.id)})

        row = response.data["results"][0]
        self.assertEqual(row["variant"], str(variant.id))
        self.assertEqual(row["variant_name"], "Rubio / M")
        self.assertEqual(row["quantity"], "3.000")
        self.assertEqual(row["reserved"], "0.000")
        self.assertEqual(row["available"], "3.000")
        self.assertEqual(row["min_stock"], "2.000")
        self.assertEqual(row["max_stock"], "20.000")
        self.assertFalse(row["low_stock"])

    def test_below_reorder_prefers_min_stock(self):
        self.product.reorder_point = Decimal("5")
        self.product.min_stock = Decimal("1")
        self.product.save(update_fields=["reorder_point", "min_stock"])
        self.entry(quantity="2")

        response = self.client.get("/api/v1/inventory/stock/", {"below_reorder": "true"})

        self.assertEqual(response.data["results"], [])

    def test_below_reorder_falls_back_to_reorder_point(self):
        self.entry(quantity="3")

        response = self.client.get("/api/v1/inventory/stock/", {"below_reorder": "true"})

        self.assertEqual([row["product_sku"] for row in response.data["results"]], ["SKU-1"])
