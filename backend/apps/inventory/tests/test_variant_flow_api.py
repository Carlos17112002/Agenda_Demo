from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from apps.inventory.models import ProductVariant, StockBalance
from apps.inventory.tests.utils import InventoryScenarioMixin


class VariantFlowApiTests(InventoryScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario()
        self.variant = ProductVariant.objects.create(
            company=self.company, product=self.product, sku="VAR-1", name="Rubio / M",
            attributes={"color": "Rubio"},
        )

    def test_purchase_receipt_moves_the_variant_balance(self):
        created = self.client.post("/api/v1/purchases/", self.purchase_payload(
            lines=[{"product": str(self.product.id), "variant": str(self.variant.id),
                    "quantity": "5", "unit_cost": "1000"}],
        ), format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        order_id = created.data["id"]
        self.client.post(f"/api/v1/purchases/{order_id}/submit/")
        received = self.client.post(f"/api/v1/purchases/{order_id}/receive/")

        self.assertEqual(received.status_code, status.HTTP_200_OK, received.data)
        balance = StockBalance.objects.get(variant=self.variant)
        self.assertEqual(balance.quantity, Decimal("5"))

    def test_transfer_moves_the_variant_between_warehouses(self):
        self.entry(quantity="4", product=self.product, warehouse=self.warehouse)
        self.client.post("/api/v1/inventory/movements/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
            "variant": str(self.variant.id), "kind": "entry", "quantity": "4",
        }, format="json")
        created = self.client.post("/api/v1/inventory/transfers/", self.transfer_payload(
            lines=[{"product": str(self.product.id), "variant": str(self.variant.id),
                    "quantity": "3"}],
        ), format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        transfer_id = created.data["id"]
        self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/request/")
        self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/approve/")
        dispatched = self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/dispatch/")
        self.assertEqual(dispatched.status_code, status.HTTP_200_OK, dispatched.data)
        received = self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/receive/")
        self.assertEqual(received.status_code, status.HTTP_200_OK, received.data)

        self.assertEqual(
            StockBalance.objects.get(warehouse=self.warehouse, variant=self.variant).quantity,
            Decimal("1"),
        )
        self.assertEqual(
            StockBalance.objects.get(warehouse=self.warehouse2, variant=self.variant).quantity,
            Decimal("3"),
        )

    def test_stocktake_adjusts_each_variant(self):
        self.client.post("/api/v1/inventory/movements/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
            "variant": str(self.variant.id), "kind": "entry", "quantity": "2",
        }, format="json")
        created = self.client.post("/api/v1/inventory/stocktakes/", self.stocktake_payload(
            lines=[{"product": str(self.product.id), "variant": str(self.variant.id),
                    "counted_quantity": "5"}],
        ), format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        done = self.client.post(f"/api/v1/inventory/stocktakes/{created.data['id']}/complete/")

        self.assertEqual(done.status_code, status.HTTP_200_OK, done.data)
        balance = StockBalance.objects.get(variant=self.variant)
        self.assertEqual(balance.quantity, Decimal("5"))

    def test_duplicate_variants_in_one_document_are_rejected(self):
        response = self.client.post("/api/v1/purchases/", self.purchase_payload(
            lines=[
                {"product": str(self.product.id), "variant": str(self.variant.id), "quantity": "1"},
                {"product": str(self.product.id), "variant": str(self.variant.id), "quantity": "2"},
            ],
        ), format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
