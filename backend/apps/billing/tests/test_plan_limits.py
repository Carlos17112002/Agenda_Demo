from django.test import TestCase
from rest_framework.exceptions import ValidationError

from apps.billing.models import PlanFeature
from apps.billing.services import change_plan
from apps.billing.snapshot import billing_snapshot
from apps.billing.tests.utils import (
    FEATURE_CODES,
    BillingScenarioMixin,
    make_plan,
)
from apps.tenancy.models import Branch
from apps.workforce.models import WorkerProfile


def plan_features(branches_limit, workers_limit):
    return {
        code: (
            True,
            branches_limit if code == PlanFeature.Code.BRANCHES else
            workers_limit if code == PlanFeature.Code.WORKERS else None,
        )
        for code in FEATURE_CODES
    }


class PlanLimitTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        self.build_billing_scenario(
            features=plan_features(1, 1), billing_exempt=True,
        )

    def test_active_branch_and_worker_creation_respect_plan_limits(self):
        branch_payload = {"name": "Centro", "code": "CENTRO"}
        response = self.client.post("/api/v1/branches/", branch_payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)

        response = self.client.post(
            "/api/v1/branches/", {"name": "Norte", "code": "NORTE"}, format="json",
        )
        self.assertEqual(response.status_code, 402)
        self.assertEqual(response.data["detail"].code, "plan_limit_reached")

        worker_payload = {
            "first_name": "Carla", "branches": [str(Branch.objects.get(code="CENTRO").id)],
        }
        response = self.client.post("/api/v1/workers/", worker_payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)

        response = self.client.post("/api/v1/workers/", worker_payload, format="json")
        self.assertEqual(response.status_code, 402)
        self.assertEqual(response.data["detail"].code, "plan_limit_reached")

    def test_reactivating_records_checks_limits(self):
        branch = Branch.objects.create(
            company=self.company, name="Centro", code="CENTRO", active=False,
        )
        Branch.objects.create(company=self.company, name="Norte", code="NORTE")
        response = self.client.patch(
            f"/api/v1/branches/{branch.pk}/", {"active": True}, format="json",
        )
        self.assertEqual(response.status_code, 402)
        branch.refresh_from_db()
        self.assertFalse(branch.active)

        worker = WorkerProfile.objects.create(
            company=self.company, first_name="Inactivo", active=False,
        )
        WorkerProfile.objects.create(company=self.company, first_name="Activo")
        response = self.client.patch(
            f"/api/v1/workers/{worker.pk}/", {"active": True}, format="json",
        )
        self.assertEqual(response.status_code, 402)
        worker.refresh_from_db()
        self.assertFalse(worker.active)

    def test_bulk_activation_counts_all_records_before_updating(self):
        branches = [
            Branch.objects.create(
                company=self.company, name=f"Sucursal {index}", code=f"S{index}",
                active=False,
            )
            for index in range(2)
        ]
        workers = [
            WorkerProfile.objects.create(
                company=self.company, first_name=f"Trabajador {index}", active=False,
            )
            for index in range(2)
        ]

        branch_response = self.client.patch(
            "/api/v1/branches/bulk-update/",
            {"ids": [str(item.pk) for item in branches], "active": True},
            format="json",
        )
        worker_response = self.client.patch(
            "/api/v1/workers/bulk-update/",
            {"ids": [str(item.pk) for item in workers], "active": True},
            format="json",
        )

        self.assertEqual(branch_response.status_code, 402)
        self.assertEqual(worker_response.status_code, 402)
        self.assertFalse(Branch.objects.filter(pk__in=[item.pk for item in branches], active=True).exists())
        self.assertFalse(WorkerProfile.objects.filter(pk__in=[item.pk for item in workers], active=True).exists())

    def test_bulk_deactivation_is_allowed_and_reports_modified_count(self):
        branches = [
            Branch.objects.create(
                company=self.company, name=f"Sucursal {index}", code=f"D{index}",
            )
            for index in range(2)
        ]
        workers = [
            WorkerProfile.objects.create(
                company=self.company, first_name=f"Activo {index}",
            )
            for index in range(2)
        ]

        branch_response = self.client.patch(
            "/api/v1/branches/bulk-update/",
            {"ids": [str(item.pk) for item in branches], "active": False},
            format="json",
        )
        worker_response = self.client.patch(
            "/api/v1/workers/bulk-update/",
            {"ids": [str(item.pk) for item in workers], "active": False},
            format="json",
        )

        self.assertEqual(branch_response.status_code, 200, branch_response.data)
        self.assertEqual(branch_response.data, {"updated": 2, "active": False})
        self.assertEqual(worker_response.status_code, 200, worker_response.data)
        self.assertEqual(worker_response.data, {"updated": 2, "active": False})

    def test_billing_snapshot_reports_remaining_limits(self):
        Branch.objects.create(company=self.company, name="Centro", code="CENTRO")
        WorkerProfile.objects.create(company=self.company, first_name="Carla")

        limits = {
            item["code"]: item for item in billing_snapshot(self.company)["plan_limits"]
        }

        self.assertEqual(limits["branches"]["remaining"], 0)
        self.assertTrue(limits["branches"]["at_limit"])
        self.assertEqual(limits["workers"]["remaining"], 0)
        self.assertTrue(limits["workers"]["at_limit"])

    def test_plan_change_is_rejected_if_existing_usage_exceeds_new_limits(self):
        self.plan.features.filter(code=PlanFeature.Code.BRANCHES).update(limit_value=5)
        self.plan.features.filter(code=PlanFeature.Code.WORKERS).update(limit_value=5)
        Branch.objects.create(company=self.company, name="Centro", code="CENTRO")
        Branch.objects.create(company=self.company, name="Norte", code="NORTE")
        WorkerProfile.objects.create(company=self.company, first_name="Carla")
        WorkerProfile.objects.create(company=self.company, first_name="Diego")
        smaller_plan = make_plan(
            "smaller-limits", features=plan_features(1, 1),
        )

        with self.assertRaises(ValidationError) as error:
            change_plan(self.subscription, smaller_plan, actor=self.owner)

        self.assertIn("plan", error.exception.detail)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.plan_id, self.plan.id)
