from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from apps.inventory.models import ProductVariant, StockBalance
from apps.sales.tests.utils import SalesScenarioMixin


class SaleVariantTests(SalesScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario()
        self.product.tax_rate = Decimal("19.00")
        self.product.save(update_fields=["tax_rate"])
        self.variant = ProductVariant.objects.create(
            company=self.company, product=self.product, sku="SKU-1-RM",
            name="Rubio / M", attributes={"color": "Rubio"},
            price=Decimal("2380"), cost=Decimal("1200"),
        )
        self.client.post("/api/v1/inventory/movements/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
            "variant": str(self.variant.id), "kind": "entry", "quantity": "10",
            "unit_cost": "1200",
        }, format="json")

    def variant_sale(self, quantity="2", **overrides):
        return self.create_sale(lines=[{
            "product": str(self.product.id), "variant": str(self.variant.id),
            "quantity": quantity,
        }], **overrides)

    def test_sale_line_uses_variant_price_and_snapshot(self):
        response = self.variant_sale()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        line = response.data["lines"][0]
        self.assertEqual(line["unit_price"], "2380.00")
        self.assertEqual(line["variant_name"], "Rubio / M")
        self.assertEqual(line["sku"], "SKU-1-RM")
        self.assertEqual(response.data["total"], "4760.00")

    def test_completion_moves_the_variant_and_cancel_restores_it(self):
        sale = self.variant_sale().data
        cash = self.open_cash().data
        completed = self.client.post(f"/api/v1/sales/{sale['id']}/complete/", {
            "payments": [{
                "method": "cash", "amount": sale["total"],
                "cash_session": cash["id"],
            }],
        }, format="json")
        self.assertEqual(completed.status_code, status.HTTP_200_OK, completed.data)
        self.assertEqual(StockBalance.objects.get(variant=self.variant).quantity, Decimal("8"))

        self.client.post(f"/api/v1/sales/{sale['id']}/cancel/", {"reason": "Prueba"})
        self.assertEqual(StockBalance.objects.get(variant=self.variant).quantity, Decimal("10"))

    def test_two_variants_of_the_same_product_can_share_a_sale(self):
        second = ProductVariant.objects.create(
            company=self.company, product=self.product, sku="SKU-1-NEG",
            name="Negro / L", attributes={"color": "Negro"},
        )
        response = self.create_sale(lines=[
            {"product": str(self.product.id), "variant": str(self.variant.id), "quantity": "1"},
            {"product": str(self.product.id), "variant": str(second.id), "quantity": "1"},
        ])

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(len(response.data["lines"]), 2)

    def test_tax_breakdown_splits_included_vat(self):
        response = self.variant_sale(quantity="1")

        self.assertEqual(response.data["tax_breakdown"], {
            "base": "2000.00", "tax": "380.00",
        })
