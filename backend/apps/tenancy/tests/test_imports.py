from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from openpyxl import Workbook

from apps.audit.models import AuditEvent
from apps.billing.models import PlanFeature
from apps.billing.services import start_subscription
from apps.billing.tests.utils import FEATURE_CODES, make_plan
from apps.catalog.models import Service
from apps.customers.models import Customer
from apps.identity.models import Membership
from apps.tenancy.models import Branch
from apps.tenancy.tests.utils import (
    make_company, make_context, make_membership, make_user, tenant_client,
)
from apps.workforce.models import WorkerProfile


class TenantDataImportTests(TestCase):
    def setUp(self):
        self.company = make_company("import-empresa")
        self.user = make_user("owner-import@example.com")
        make_membership(self.user, self.company, Membership.Role.OWNER)
        self.client = tenant_client(self.user, make_context(self.user, self.company))
        self.branch = Branch.objects.create(
            company=self.company, name="Centro", code="CENTRO",
        )

    def import_file(self, resource, content, filename="datos.csv", preview=False):
        upload = SimpleUploadedFile(filename, content)
        suffix = "?preview=true" if preview else ""
        return self.client.post(
            f"/api/v1/imports/{resource}/{suffix}",
            {"file": upload},
            format="multipart",
        )

    def test_customer_import_preview_does_not_write_and_commit_is_audited(self):
        content = (
            "first_name,last_name,email,phone\n"
            "María,López,maria@example.com,+56911111111\n"
        ).encode()

        preview = self.import_file("customers", content, preview=True)

        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertTrue(preview.data["valid"])
        self.assertEqual(preview.data["row_count"], 1)
        self.assertEqual(Customer.objects.filter(company=self.company).count(), 0)

        imported = self.import_file("customers", content)

        self.assertEqual(imported.status_code, 201, imported.data)
        self.assertEqual(imported.data["created"], 1)
        customer = Customer.objects.get(company=self.company)
        self.assertEqual(customer.first_name, "María")
        self.assertTrue(
            AuditEvent.objects.filter(
                company=self.company,
                action="customer.created", metadata__source="bulk_import",
            ).exists()
        )

    def test_import_rejects_all_rows_when_any_service_row_is_invalid(self):
        content = (
            "name,duration_minutes,price\n"
            "Corte,30,15000\n"
            "Servicio inválido,0,5000\n"
        ).encode()

        response = self.import_file("services", content)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["valid"])
        self.assertEqual(response.data["created"], 0)
        self.assertEqual(Service.objects.filter(company=self.company).count(), 0)
        self.assertEqual(response.data["errors"][0]["row"], 3)

    def test_import_rejects_unrecognized_columns_instead_of_silently_ignoring_them(self):
        response = self.import_file(
            "customers",
            b"first_name,unknown_column\nAna,valor\n",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["valid"])
        self.assertIn("unknown_column", response.data["errors"][0]["messages"][0])
        self.assertFalse(Customer.objects.filter(company=self.company).exists())

    def test_worker_import_resolves_branch_codes_without_creating_accounts(self):
        content = (
            "first_name,last_name,email,branch_codes\n"
            "Ana,Paz,ana@example.com,CENTRO\n"
        ).encode()

        response = self.import_file("workers", content)

        self.assertEqual(response.status_code, 201, response.data)
        worker = WorkerProfile.objects.get(company=self.company)
        self.assertEqual(list(worker.branches.all()), [self.branch])
        self.assertIsNone(worker.membership_id)

    def test_worker_import_requires_a_branch_code_for_each_row(self):
        content = b"first_name,branch_codes\nAna,\n"

        response = self.import_file("workers", content)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["valid"])
        self.assertEqual(response.data["errors"][0]["row"], 2)
        self.assertFalse(WorkerProfile.objects.filter(company=self.company).exists())

    def test_owner_can_import_branches_and_audit_uses_singular_resource_name(self):
        content = b"name,code\nNorte,NORTE\n"

        response = self.import_file("branches", content)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(Branch.objects.filter(company=self.company, code="NORTE").exists())
        self.assertTrue(
            AuditEvent.objects.filter(company=self.company, action="branch.created").exists()
        )

    def test_bulk_worker_import_obeys_plan_limit_atomically(self):
        features = {
            code: (True, 1 if code == PlanFeature.Code.WORKERS else None)
            for code in FEATURE_CODES
        }
        plan = make_plan("import-limit-plan", features=features)
        self.company.billing_exempt = True
        self.company.save(update_fields=["billing_exempt"])
        start_subscription(self.company, plan, trial_days=14, actor=self.user)
        content = (
            "first_name,branch_codes\n"
            "Ana,CENTRO\n"
            "Luis,CENTRO\n"
        ).encode()

        response = self.import_file("workers", content)

        self.assertEqual(response.status_code, 402)
        self.assertEqual(WorkerProfile.objects.filter(company=self.company).count(), 0)

    def test_branch_import_is_owner_only(self):
        manager = make_user("manager-import@example.com")
        make_membership(manager, self.company, Membership.Role.MANAGER)
        client = tenant_client(manager, make_context(manager, self.company))
        upload = SimpleUploadedFile("sucursales.csv", b"name,code\nNorte,NORTE\n")

        response = client.post(
            "/api/v1/imports/branches/",
            {"file": upload},
            format="multipart",
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Branch.objects.filter(company=self.company, code="NORTE").exists())

    def test_xlsx_import_is_supported(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["first_name", "last_name", "email"])
        sheet.append(["Carlos", "Soto", "carlos@example.com"])
        file_data = BytesIO()
        workbook.save(file_data)

        response = self.import_file("customers", file_data.getvalue(), filename="clientes.xlsx")

        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(Customer.objects.filter(company=self.company, email="carlos@example.com").exists())
