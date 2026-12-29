from django.test import TestCase

from apps.catalog.models import Resource, Service
from apps.identity.models import Membership, PermissionGrant
from apps.tenancy.models import Branch
from apps.tenancy.tests.utils import (
    make_company, make_context, make_membership, make_user, tenant_client,
)

URL = "/api/v1/resources/"


class ResourceApiTests(TestCase):
    def setUp(self):
        self.company = make_company("empresa-a", "Empresa A")
        self.other_company = make_company("empresa-b", "Empresa B")
        self.branch = Branch.objects.create(company=self.company, name="Centro", code="CENTRO")
        self.north = Branch.objects.create(company=self.company, name="Norte", code="NORTE")
        self.foreign_branch = Branch.objects.create(
            company=self.other_company, name="Otra", code="OTRA",
        )
        self.foreign = Resource.objects.create(
            company=self.other_company, branch=self.foreign_branch, name="Ajeno",
        )
        self.client, _ = self.member("owner@example.com", Membership.Role.OWNER)

    def member(self, email, role):
        user = make_user(email)
        membership = make_membership(user, self.company, role)
        return tenant_client(user, make_context(user, self.company)), membership

    def create(self, client=None, **overrides):
        payload = {"branch": str(self.branch.id), "name": "Cabina", "quantity": 2, **overrides}
        return (client or self.client).post(URL, payload, format="json")

    def test_create_list_and_deactivate(self):
        created = self.create()
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["branch_name"], "Centro")
        self.assertEqual(Resource.objects.get(pk=created.data["id"]).company, self.company)

        listed = self.client.get(URL, {"branch": str(self.branch.id), "active": "true"})
        self.assertEqual([row["name"] for row in listed.data["results"]], ["Cabina"])

        self.assertEqual(self.client.delete(f"{URL}{created.data['id']}/").status_code, 204)
        self.assertFalse(Resource.objects.get(pk=created.data["id"]).active)

    def test_names_are_unique_per_branch(self):
        self.create()
        duplicate = self.create(name="cabina")
        self.assertEqual(duplicate.status_code, 400)
        self.assertIn("name", duplicate.data)
        self.assertEqual(self.create(branch=str(self.north.id)).status_code, 201)

    def test_partial_update_keeps_its_own_name(self):
        resource_id = self.create().data["id"]
        response = self.client.patch(f"{URL}{resource_id}/", {"quantity": 0}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["quantity"], 0)

    def test_other_companies_are_isolated(self):
        self.assertIn(self.create(branch=str(self.foreign_branch.id)).status_code, (400, 403))
        self.assertEqual(self.client.get(f"{URL}{self.foreign.id}/").status_code, 404)
        response = self.client.post("/api/v1/services/", {
            "name": "Láser", "duration_minutes": 30, "price": "1000",
            "resources": [str(self.foreign.id)],
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("resources", response.data)

    def test_service_declares_resources_and_omitting_them_keeps_them(self):
        resource_id = self.create().data["id"]
        service = self.client.post("/api/v1/services/", {
            "name": "Láser", "duration_minutes": 30, "price": "1000", "resources": [resource_id],
        }, format="json")
        self.assertEqual(service.status_code, 201, service.data)

        # Older clients do not know the field.
        self.client.patch(f"/api/v1/services/{service.data['id']}/", {"price": "2000"}, format="json")

        self.assertEqual(
            [str(item.id) for item in Service.objects.get().resources.all()], [resource_id],
        )

    def test_permissions_by_role_and_branch(self):
        reception, _ = self.member("reception@example.com", Membership.Role.RECEPTION)
        self.assertEqual(reception.get(URL).status_code, 200)
        self.assertEqual(self.create(client=reception).status_code, 403)

        admin, membership = self.member("admin@example.com", Membership.Role.ADMIN)
        resource_id = self.create().data["id"]
        for permission in ("catalog.read", "catalog.write"):
            PermissionGrant.objects.create(
                membership=membership, permission=permission, effect="deny", branch=self.branch,
            )
        self.assertEqual(admin.get(URL).data["count"], 0)
        self.assertEqual(admin.get(f"{URL}{resource_id}/").status_code, 404)
        self.assertEqual(self.create(client=admin, name="Otra").status_code, 403)
        self.assertEqual(
            self.create(client=admin, name="Otra", branch=str(self.north.id)).status_code, 201,
        )
