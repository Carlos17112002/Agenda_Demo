from rest_framework import status
from rest_framework.test import APITestCase

from apps.audit.models import AuditEvent
from apps.inventory.models import SupplierPayment

from .utils import InventoryScenarioMixin


class SupplierPaymentTests(InventoryScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario()
        response = self.client.post("/api/v1/purchases/", self.purchase_payload(), format="json")
        self.order_id = response.data["id"]
        self.client.post(f"/api/v1/purchases/{self.order_id}/submit/")

    def pay(self, amount, **extra):
        return self.client.post(f"/api/v1/purchases/{self.order_id}/payments/", {
            "amount": amount, **extra,
        }, format="json")

    def test_pagos_parciales_calculan_saldo(self):
        response = self.pay("2000", method="transfer", reference="TRF-1")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        order = self.client.get(f"/api/v1/purchases/{self.order_id}/").data
        self.assertEqual(order["total"], "6000.0000")
        self.assertEqual(order["paid_amount"], "2000.00")
        self.assertEqual(order["balance_due"], "4000.00")
        self.assertEqual(order["payment_status"], "partial")
        self.assertEqual(order["payment_status_display"], "Abonada")

        self.pay("4000", method="cash")
        order = self.client.get(f"/api/v1/purchases/{self.order_id}/").data
        self.assertEqual(order["balance_due"], "0.00")
        self.assertEqual(order["payment_status"], "paid")
        self.assertEqual(len(order["payments"]), 2)

        response = self.client.get("/api/v1/purchases/", {"payment_status": "paid"})
        self.assertIn(self.order_id, {row["id"] for row in response.data["results"]})
        response = self.client.get("/api/v1/purchases/", {"payment_status": "pending"})
        self.assertNotIn(self.order_id, {row["id"] for row in response.data["results"]})

    def test_un_pago_negativo_compensa_y_nada_se_borra(self):
        self.pay("6000")
        response = self.pay("-1000", method="transfer", reference="Nota de crédito")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        order = self.client.get(f"/api/v1/purchases/{self.order_id}/").data
        self.assertEqual(order["paid_amount"], "5000.00")
        self.assertEqual(order["payment_status"], "partial")
        payment_id = response.data["id"]
        self.assertIn(
            self.client.delete(f"/api/v1/purchases/{self.order_id}/payments/{payment_id}/").status_code,
            {status.HTTP_404_NOT_FOUND, status.HTTP_405_METHOD_NOT_ALLOWED},
        )
        self.assertEqual(SupplierPayment.objects.filter(purchase_id=self.order_id).count(), 2)
        self.assertEqual(
            AuditEvent.objects.filter(action="purchase_order.payment_registered").count(), 2,
        )

    def test_pago_rechaza_monto_cero(self):
        response = self.pay("0")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_filtro_pending_lista_ordenes_sin_pagos(self):
        response = self.client.get("/api/v1/purchases/", {"payment_status": "pending"})
        self.assertIn(self.order_id, {row["id"] for row in response.data["results"]})
