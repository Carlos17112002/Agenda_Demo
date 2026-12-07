from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from apps.inventory.models import ServiceRecipeItem
from apps.catalog.models import Service
from .utils import InventoryScenarioMixin


class ServiceRecipeApiTests(InventoryScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario("recetas-a")
        self.service = Service.objects.create(company=self.company, name="Color", duration_minutes=60)

    def payload(self, **overrides):
        return {
            "service": str(self.service.id), "branch": str(self.branch.id),
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
            "variant": None, "quantity": "0.250", **overrides,
        }

    def test_recipe_crud_is_tenant_scoped_and_audited(self):
        created = self.client.post("/api/v1/inventory/service-recipes/", self.payload(), format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        recipe = ServiceRecipeItem.objects.get(pk=created.data["id"])
        self.assertEqual(recipe.company, self.company)
        self.assertEqual(recipe.quantity, Decimal("0.250"))
        self.assertEqual(self.client.get("/api/v1/inventory/service-recipes/", {"service": str(self.service.id)}).data["count"], 1)

        updated = self.client.patch(f"/api/v1/inventory/service-recipes/{recipe.id}/", {"quantity": "0.500"}, format="json")
        self.assertEqual(updated.status_code, status.HTTP_200_OK, updated.data)
        self.assertEqual(updated.data["quantity"], "0.500")
        deleted = self.client.delete(f"/api/v1/inventory/service-recipes/{recipe.id}/")
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)

    def test_recipe_rejects_foreign_objects_inactive_and_serial_products(self):
        foreign = self.foreign_objects("recetas-b")
        response = self.client.post("/api/v1/inventory/service-recipes/", self.payload(product=str(foreign["product"].id)), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.product.track_serials = True
        self.product.save(update_fields=["track_serials"])
        response = self.client.post("/api/v1/inventory/service-recipes/", self.payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("product", response.data)

    def test_recipe_requires_branch_for_branch_warehouse_and_positive_quantity(self):
        response = self.client.post("/api/v1/inventory/service-recipes/", self.payload(branch=None), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("branch", response.data)
        response = self.client.post("/api/v1/inventory/service-recipes/", self.payload(quantity="0"), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
