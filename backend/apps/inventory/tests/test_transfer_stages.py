from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from apps.inventory.models import InventoryMovement

from .utils import InventoryScenarioMixin


class TransferStageTests(InventoryScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario()
        self.entry(quantity="10")

    def create_transfer(self, quantity="4"):
        response = self.client.post(
            "/api/v1/inventory/transfers/",
            self.transfer_payload(lines=[
                {"product": str(self.product.id), "quantity": quantity},
            ]),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return response.data["id"]

    def act(self, transfer_id, action):
        return self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/{action}/")

    def test_no_se_puede_saltar_etapas(self):
        transfer_id = self.create_transfer()
        self.assertEqual(self.act(transfer_id, "dispatch").status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(self.act(transfer_id, "approve").status_code, status.HTTP_409_CONFLICT)

        requested = self.act(transfer_id, "request")
        self.assertEqual(requested.status_code, status.HTTP_200_OK, requested.data)
        self.assertEqual(requested.data["status"], "requested")
        self.assertEqual(self.act(transfer_id, "request").data["status"], "requested")

        approved = self.act(transfer_id, "approve")
        self.assertEqual(approved.data["status"], "approved")
        self.assertIsNotNone(approved.data["approved_at"])

        dispatched = self.act(transfer_id, "dispatch")
        self.assertEqual(dispatched.data["status"], "dispatched")
        self.assertEqual(self.act(transfer_id, "dispatch").data["status"], "dispatched")

    def test_cancelar_sin_despacho_no_mueve_stock(self):
        transfer_id = self.create_transfer()
        self.act(transfer_id, "request")
        response = self.act(transfer_id, "cancel")
        self.assertEqual(response.data["status"], "canceled")
        stock = self.client.get("/api/v1/inventory/stock/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
        })
        self.assertEqual(stock.data["results"][0]["quantity"], "10.000")

    def test_cancelar_en_transito_devuelve_el_stock(self):
        transfer_id = self.create_transfer()
        self.act(transfer_id, "request")
        self.act(transfer_id, "approve")
        self.act(transfer_id, "dispatch")
        response = self.act(transfer_id, "cancel")
        self.assertEqual(response.data["status"], "canceled")
        stock = self.client.get("/api/v1/inventory/stock/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
        })
        self.assertEqual(stock.data["results"][0]["quantity"], "10.000")

    def test_una_transferencia_recibida_no_se_cancela(self):
        transfer_id = self.create_transfer()
        self.act(transfer_id, "request")
        self.act(transfer_id, "approve")
        self.act(transfer_id, "dispatch")
        self.act(transfer_id, "receive")
        self.assertEqual(self.act(transfer_id, "cancel").status_code, status.HTTP_409_CONFLICT)


class TransferReceiptDifferenceTests(InventoryScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario()
        self.entry(quantity="10")

    def create_dispatched(self, quantity="4"):
        response = self.client.post(
            "/api/v1/inventory/transfers/",
            self.transfer_payload(lines=[
                {"product": str(self.product.id), "quantity": quantity},
            ]),
            format="json",
        )
        transfer_id = response.data["id"]
        line_id = response.data["lines"][0]["id"]
        for action in ("request", "approve", "dispatch"):
            self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/{action}/")
        return transfer_id, line_id

    def stock(self, warehouse):
        response = self.client.get("/api/v1/inventory/stock/", {
            "warehouse": str(warehouse.id), "product": str(self.product.id),
        })
        rows = response.data["results"]
        return rows[0] if rows else None

    def test_la_diferencia_genera_transfer_loss_exacto(self):
        transfer_id, line_id = self.create_dispatched("4")
        self.assertEqual(self.stock(self.warehouse)["in_transit"], "4.000")

        missing_reason = self.client.post(
            f"/api/v1/inventory/transfers/{transfer_id}/receive/",
            {"lines": [{"line": line_id, "received_quantity": "3"}]}, format="json",
        )
        self.assertEqual(missing_reason.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("reason", missing_reason.data)

        response = self.client.post(
            f"/api/v1/inventory/transfers/{transfer_id}/receive/",
            {"lines": [{"line": line_id, "received_quantity": "3"}],
             "reason": "Faltó una caja en el transporte"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["status"], "received")
        self.assertEqual(response.data["lines"][0]["received_quantity"], "3.000")
        self.assertEqual(self.stock(self.warehouse2)["quantity"], "3.000")
        self.assertEqual(self.stock(self.warehouse)["quantity"], "6.000")
        self.assertEqual(self.stock(self.warehouse)["in_transit"], "0.000")

        entered = InventoryMovement.objects.filter(
            kind="transfer_in", reference_type="transfer", reference_id=transfer_id,
        )
        lost = InventoryMovement.objects.filter(
            kind="transfer_loss", reference_type="transfer", reference_id=transfer_id,
        )
        self.assertEqual(sum(row.quantity for row in entered), Decimal("4"))
        self.assertEqual(sum(row.quantity for row in lost), Decimal("1"))
        self.assertIn("Faltó una caja", lost.first().note)

    def test_recepcion_completa_no_genera_perdida(self):
        transfer_id, _ = self.create_dispatched("2")
        response = self.client.post(
            f"/api/v1/inventory/transfers/{transfer_id}/receive/", {}, format="json",
        )
        self.assertEqual(response.data["status"], "received")
        self.assertEqual(response.data["lines"][0]["received_quantity"], "2.000")
        self.assertFalse(InventoryMovement.objects.filter(
            kind="transfer_loss", reference_id=transfer_id,
        ).exists())
        self.assertEqual(self.stock(self.warehouse2)["quantity"], "2.000")
