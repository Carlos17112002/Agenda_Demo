from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.bookings.models import Booking
from apps.catalog.models import Service
from apps.customers.models import Customer, CustomerMedicalRecord
from apps.identity.models import Membership, PermissionGrant
from apps.sales.models import Sale
from apps.tenancy.models import Branch
from apps.tenancy.tests.utils import (
    make_company, make_context, make_membership, make_user, tenant_client,
)
from apps.workforce.models import WorkerProfile


class CustomerApiTests(TestCase):
    def setUp(self):
        self.company = make_company("empresa-a", "Empresa A")
        self.other_company = make_company("empresa-b", "Empresa B")
        self.owner = make_user("owner@example.com")
        self.owner_membership = make_membership(self.owner, self.company, Membership.Role.OWNER)
        self.reception = make_user("reception@example.com")
        make_membership(self.reception, self.company, Membership.Role.RECEPTION)
        self.worker_user = make_user("worker@example.com")
        make_membership(self.worker_user, self.company, Membership.Role.WORKER)
        self.other_owner = make_user("other@example.com")
        make_membership(self.other_owner, self.other_company, Membership.Role.OWNER)
        self.client = tenant_client(self.owner, make_context(self.owner, self.company))
        self.other_client = tenant_client(self.other_owner, make_context(self.other_owner, self.other_company))
        self.branch = Branch.objects.create(company=self.company, name="Centro", code="CENTRO")

    def _create(self, client=None, **overrides):
        payload = {"first_name": "Ana", "last_name": "Pérez", "email": "ana@cliente.cl",
                   "phone": "+56911111111", **overrides}
        return (client or self.client).post("/api/v1/customers/", payload, format="json")

    def test_owner_creates_customer_and_company_is_server_assigned(self):
        response = self._create()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(str(response.data["company"]), str(self.company.id))
        customer = Customer.objects.get(pk=response.data["id"])
        self.assertEqual(customer.company, self.company)
        self.assertEqual(AuditEvent.objects.filter(action="customer.created", entity_id=str(customer.id)).count(), 1)

    def test_customer_profile_accepts_crm_fields_and_normalizes_tags(self):
        worker = WorkerProfile.objects.create(
            company=self.company, first_name="Paula", last_name="Rojas",
        )
        response = self._create(
            birth_date="1995-04-12", address="Providencia 123",
            tags=["Frecuente", "VIP", "frecuente", " "],
            preferred_worker=str(worker.id),
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["birth_date"], "1995-04-12")
        self.assertEqual(response.data["address"], "Providencia 123")
        self.assertEqual(response.data["tags"], ["Frecuente", "VIP"])
        self.assertEqual(response.data["preferred_worker_name"], "Paula Rojas")

    def test_customer_cannot_choose_another_tenant_worker(self):
        worker = WorkerProfile.objects.create(
            company=self.other_company, first_name="Ajena",
        )

        response = self._create(preferred_worker=str(worker.id))

        self.assertEqual(response.status_code, 400)
        self.assertIn("preferred_worker", response.data)

    def test_tag_filter_matches_a_complete_tag_case_insensitively(self):
        self._create(first_name="Ana", tags=["Frecuente"])
        self._create(first_name="Anabel", tags=["Muy Frecuente"])

        response = self.client.get("/api/v1/customers/", {"tag": "frecuente"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["first_name"] for row in response.data["results"]], ["Ana"])

    def test_client_cannot_supply_company(self):
        response = self._create(company=str(self.other_company.id))
        self.assertEqual(response.status_code, 400)
        self.assertIn("company", response.data)

    def test_list_only_returns_customers_of_active_company(self):
        self._create()
        Customer.objects.create(company=self.other_company, first_name="Ajena")
        response = self.client.get("/api/v1/customers/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["first_name"] for row in response.data["results"]], ["Ana"])

    def test_customer_from_other_company_is_not_reachable(self):
        foreign = Customer.objects.create(company=self.other_company, first_name="Ajena")
        response = self.client.get(f"/api/v1/customers/{foreign.id}/")
        self.assertEqual(response.status_code, 404)

    def test_role_permissions_for_writes(self):
        reception_client = tenant_client(self.reception, make_context(self.reception, self.company))
        worker_client = tenant_client(self.worker_user, make_context(self.worker_user, self.company))
        self.assertEqual(self._create(client=reception_client).status_code, 201)
        self.assertEqual(self._create(client=worker_client).status_code, 403)

    def test_destroy_deactivates_instead_of_deleting(self):
        customer_id = self._create().data["id"]
        response = self.client.delete(f"/api/v1/customers/{customer_id}/")
        self.assertEqual(response.status_code, 204)
        customer = Customer.objects.get(pk=customer_id)
        self.assertFalse(customer.active)
        self.assertTrue(AuditEvent.objects.filter(action="customer.deactivated").exists())

    def test_search_and_active_filters(self):
        self._create()
        self._create(first_name="Bruno", last_name="Soto", email="bruno@cliente.cl", active=False)
        response = self.client.get("/api/v1/customers/", {"search": "Pérez"})
        self.assertEqual([row["first_name"] for row in response.data["results"]], ["Ana"])
        response = self.client.get("/api/v1/customers/", {"active": "false"})
        self.assertEqual([row["first_name"] for row in response.data["results"]], ["Bruno"])

    def test_customer_history_combines_bookings_and_sales(self):
        customer = Customer.objects.create(company=self.company, first_name="Ana")
        worker = WorkerProfile.objects.create(company=self.company, first_name="Paula")
        service = Service.objects.create(company=self.company, name="Corte", price="12000.00")
        start = timezone.now()
        Booking.objects.create(
            company=self.company, branch=self.branch, customer=customer, worker=worker,
            service=service, start_at=start, end_at=start + timedelta(minutes=30),
            block_start=start, block_end=start + timedelta(minutes=30),
            service_name=service.name, duration_minutes=30, price=service.price,
        )
        Sale.objects.create(
            company=self.company, branch=self.branch, customer=customer,
            status=Sale.Status.COMPLETED, completed_at=start,
        )

        response = self.client.get(f"/api/v1/customers/{customer.id}/history/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual({item["kind"] for item in response.data["events"]}, {"booking", "sale"})

    def test_customer_history_summarizes_visible_bookings(self):
        customer = Customer.objects.create(company=self.company, first_name="Ana")
        other = Customer.objects.create(company=self.company, first_name="Eva")
        north = Branch.objects.create(company=self.company, name="Norte", code="NORTE")
        worker = WorkerProfile.objects.create(company=self.company, first_name="Paula")
        service = Service.objects.create(company=self.company, name="Corte", price="12000.00")
        now = timezone.now()
        for owner, branch, days, status in (
            (customer, self.branch, -30, "completed"), (customer, self.branch, -10, "scheduled"),
            (customer, self.branch, -5, "no_show"), (customer, self.branch, 3, "canceled"),
            (customer, self.branch, 5, "confirmed"), (customer, north, -1, "completed"),
            (other, self.branch, -2, "completed"),
        ):
            start = now + timedelta(days=days)
            end = start + timedelta(minutes=30)
            Booking.objects.create(
                company=self.company, branch=branch, customer=owner, worker=worker,
                service=service, status=status, start_at=start, end_at=end,
                block_start=start, block_end=end, service_name=service.name,
                duration_minutes=30, price=service.price,
            )

        def summary():
            response = self.client.get(f"/api/v1/customers/{customer.id}/history/")
            self.assertEqual(response.status_code, 200, response.data)
            return response.data["booking_summary"]

        self.assertEqual(summary(), {
            "visits": 3, "no_shows": 1, "canceled": 1, "last_visit_at": now - timedelta(days=1),
        })
        PermissionGrant.objects.create(
            membership=self.owner_membership, permission="bookings.read",
            branch=north, effect=PermissionGrant.Effect.DENY,
        )
        self.assertEqual(summary(), {
            "visits": 2, "no_shows": 1, "canceled": 1, "last_visit_at": now - timedelta(days=10),
        })
        PermissionGrant.objects.create(
            membership=self.owner_membership, permission="bookings.read",
            effect=PermissionGrant.Effect.DENY,
        )
        self.assertIsNone(summary())

    def test_customer_history_honors_sales_permission_denials(self):
        customer = Customer.objects.create(company=self.company, first_name="Ana")
        Sale.objects.create(
            company=self.company, branch=self.branch, customer=customer,
            status=Sale.Status.COMPLETED, completed_at=timezone.now(),
        )
        PermissionGrant.objects.create(
            membership=self.owner_membership, permission="sales.read",
            effect=PermissionGrant.Effect.DENY,
        )

        response = self.client.get(f"/api/v1/customers/{customer.id}/history/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["events"], [])

    def test_customer_history_applies_branch_specific_sales_denials(self):
        customer = Customer.objects.create(company=self.company, first_name="Ana")
        allowed_branch = Branch.objects.create(
            company=self.company, name="Norte", code="NORTE",
        )
        Sale.objects.create(
            company=self.company, branch=self.branch, customer=customer,
            status=Sale.Status.COMPLETED, completed_at=timezone.now(),
        )
        Sale.objects.create(
            company=self.company, branch=allowed_branch, customer=customer,
            status=Sale.Status.COMPLETED, completed_at=timezone.now(),
        )
        PermissionGrant.objects.create(
            membership=self.owner_membership, permission="sales.read",
            effect=PermissionGrant.Effect.DENY, branch=self.branch,
        )

        response = self.client.get(f"/api/v1/customers/{customer.id}/history/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(response.data["events"]), 1)
        self.assertEqual(response.data["events"][0]["branch_name"], "Norte")

    def test_owner_can_create_and_revoke_private_medical_record(self):
        customer = Customer.objects.create(company=self.company, first_name="Ana")
        endpoint = f"/api/v1/customers/{customer.id}/medical-record/"

        initial = self.client.get(endpoint)
        self.assertEqual(initial.status_code, 200)
        self.assertFalse(initial.data["consented"])

        created = self.client.put(endpoint, {
            "allergies": "Polen", "relevant_history": "Asma",
            "notes": "Consultar antes del tratamiento.", "consent_given": True,
        }, format="json")
        self.assertEqual(created.status_code, 200, created.data)
        self.assertTrue(created.data["consented"])
        self.assertEqual(created.data["consent_version"], "medical-v1")
        self.assertTrue(AuditEvent.objects.filter(
            action="customer.medical_record_created",
        ).exists())

        revoked = self.client.patch(
            endpoint, {"consent_given": False}, format="json",
        )
        self.assertEqual(revoked.status_code, 200, revoked.data)
        self.assertFalse(revoked.data["consented"])
        record = customer.medical_record
        self.assertEqual(record.allergies, "")
        self.assertEqual(record.relevant_history, "")
        self.assertEqual(record.notes, "")
        self.assertTrue(AuditEvent.objects.filter(
            action="customer.medical_consent_revoked",
        ).exists())

    def test_worker_can_read_medical_record_only_for_assigned_customer(self):
        customer = Customer.objects.create(company=self.company, first_name="Ana")
        assigned_worker = WorkerProfile.objects.create(
            company=self.company, first_name="Pablo",
            membership=self.worker_user.memberships.get(company=self.company),
        )
        service = Service.objects.create(company=self.company, name="Corte")
        start = timezone.now()
        Booking.objects.create(
            company=self.company, branch=self.branch, customer=customer,
            worker=assigned_worker, service=service, start_at=start,
            end_at=start + timedelta(minutes=30), block_start=start,
            block_end=start + timedelta(minutes=30), service_name=service.name,
            duration_minutes=30, price=service.price,
        )
        customer.medical_record = CustomerMedicalRecord.objects.create(
            company=self.company, customer=customer, allergies="Polen",
        )
        worker_client = tenant_client(
            self.worker_user, make_context(self.worker_user, self.company),
        )

        response = worker_client.get(
            f"/api/v1/customers/{customer.id}/medical-record/",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["allergies"], "Polen")

        other_customer = Customer.objects.create(company=self.company, first_name="Luis")
        denied = worker_client.get(
            f"/api/v1/customers/{other_customer.id}/medical-record/",
        )
        self.assertEqual(denied.status_code, 403)

    def test_medical_record_cannot_be_accessed_across_tenants(self):
        foreign = Customer.objects.create(company=self.other_company, first_name="Ajena")

        response = self.client.get(
            f"/api/v1/customers/{foreign.id}/medical-record/",
        )

        self.assertEqual(response.status_code, 404)

    def test_other_tenant_cannot_create_in_my_company(self):
        response = self.other_client.post("/api/v1/customers/", {"first_name": "Intruso"}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(str(response.data["company"]), str(self.other_company.id))
