from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from apps.inventory.models import Product, ProductVariant
from apps.inventory.tests.utils import InventoryScenarioMixin


class VariantCatalogApiTests(InventoryScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario()

    def payload(self, **overrides):
        data = {
            "name": "Rubio / M",
            "attributes": {"color": "Rubio", "talla": "M"},
            "sku": "SKU-1-RM",
            "price": "2500.00",
            "cost": "1100.00",
            "active": True,
        }
        data.update(overrides)
        return data

    def create_variant(self, **overrides):
        return self.client.post(
            f"/api/v1/inventory/products/{self.product.id}/variants/",
            self.payload(**overrides), format="json",
        )

    def test_creates_and_lists_variants(self):
        created = self.create_variant()
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        self.assertEqual(created.data["sku"], "SKU-1-RM")
        self.assertEqual(created.data["effective_price"], "2500.00")

        listed = self.client.get(f"/api/v1/inventory/products/{self.product.id}/variants/")
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual([row["name"] for row in listed.data], ["Rubio / M"])

    def test_variant_sku_cannot_collide_with_product_sku(self):
        response = self.create_variant(sku=self.product.sku)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("sku", response.data)

    def test_duplicate_attributes_are_rejected(self):
        self.create_variant()
        response = self.create_variant(sku="SKU-1-RM-2")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("attributes", response.data)

    def test_assets_do_not_admit_variants(self):
        asset = Product.objects.create(
            company=self.company, sku="ACT-1", name="Máquina", kind=Product.Kind.ASSET,
        )
        response = self.client.post(
            f"/api/v1/inventory/products/{asset.id}/variants/", self.payload(), format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_patch_and_delete_variant(self):
        variant = self.create_variant().data
        patched = self.client.patch(
            f"/api/v1/inventory/products/{self.product.id}/variants/{variant['id']}/",
            {"price": "3000.00"}, format="json",
        )
        self.assertEqual(patched.status_code, status.HTTP_200_OK)
        self.assertEqual(patched.data["price"], "3000.00")

        deleted = self.client.delete(
            f"/api/v1/inventory/products/{self.product.id}/variants/{variant['id']}/",
        )
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(ProductVariant.objects.get(pk=variant["id"]).active)

    def test_catalog_filters_by_brand_and_variants(self):
        self.product.brand = "Marca Sur"
        self.product.save(update_fields=["brand"])
        self.create_variant()

        branded = self.client.get("/api/v1/inventory/products/", {"brand": "marca"})
        with_variants = self.client.get("/api/v1/inventory/products/", {"has_variants": "true"})
        without = self.client.get("/api/v1/inventory/products/", {"has_variants": "false"})

        self.assertEqual(branded.data["count"], 1)
        self.assertEqual([row["id"] for row in with_variants.data["results"]], [str(self.product.id)])
        self.assertEqual([row["id"] for row in without.data["results"]], [str(self.product2.id)])

    def test_low_stock_filter_uses_min_stock(self):
        self.product.reorder_point = Decimal("0")
        self.product.min_stock = Decimal("2")
        self.product.save(update_fields=["reorder_point", "min_stock"])
        self.entry(quantity="1")

        response = self.client.get("/api/v1/inventory/products/", {"low_stock": "true"})

        self.assertEqual([row["id"] for row in response.data["results"]], [str(self.product.id)])

    def test_variants_are_tenant_scoped(self):
        from apps.tenancy.tests.utils import make_company

        other = make_company("inventario-otro", "Otra")
        foreign_product = Product.objects.create(company=other, sku="F-1", name="Ajeno")

        response = self.client.get(f"/api/v1/inventory/products/{foreign_product.id}/variants/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
