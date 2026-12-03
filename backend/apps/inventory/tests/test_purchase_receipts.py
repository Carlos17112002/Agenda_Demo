from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.identity.models import Membership
from apps.inventory.models import (
    Product, PurchaseLine, PurchaseOrder, Supplier, SupplierPayment, Transfer,
    TransferLine, Warehouse,
)
from apps.tenancy.tests.utils import make_company, make_membership, make_user


class PurchaseModelDefaultsTest(TestCase):
    def setUp(self):
        self.company = make_company("modelos-compra", "Modelos Compra")
        self.user = make_user("modelos-compra@example.com")
        make_membership(self.user, self.company, Membership.Role.OWNER)
        self.supplier = Supplier.objects.create(company=self.company, name="Proveedor")
        self.warehouse = Warehouse.objects.create(company=self.company, name="Central", code="C")
        self.product = Product.objects.create(company=self.company, sku="SKU-M", name="Producto")

    def test_la_linea_de_compra_inicia_sin_recibir_y_calcula_saldo(self):
        order = PurchaseOrder.objects.create(
            company=self.company, supplier=self.supplier, warehouse=self.warehouse,
        )
        line = PurchaseLine.objects.create(
            company=self.company, purchase=order, product=self.product,
            quantity=Decimal("5"), unit_cost=Decimal("1000"),
        )
        self.assertEqual(line.received_quantity, Decimal("0"))
        self.assertEqual(line.pending_quantity, Decimal("5"))
        self.assertEqual(order.payment_status, "pending")
        self.assertEqual(order.paid_amount, Decimal("0"))
        self.assertEqual(order.balance_due, Decimal("5000"))

    def test_la_linea_de_traspaso_inicia_sin_recibir(self):
        other = Warehouse.objects.create(company=self.company, name="Anexo", code="A")
        transfer = Transfer.objects.create(
            company=self.company, from_warehouse=self.warehouse, to_warehouse=other,
        )
        line = TransferLine.objects.create(
            company=self.company, transfer=transfer, product=self.product,
            quantity=Decimal("3"),
        )
        self.assertEqual(transfer.status, Transfer.Status.DRAFT)
        self.assertEqual(line.received_quantity, Decimal("0"))

    def test_el_pago_no_se_edita_ni_se_borra(self):
        order = PurchaseOrder.objects.create(
            company=self.company, supplier=self.supplier, warehouse=self.warehouse,
        )
        payment = SupplierPayment.objects.create(
            company=self.company, purchase=order, amount=Decimal("10000"),
            method=SupplierPayment.Method.CASH,
        )
        payment.reference = "Cambio"
        with self.assertRaises(ValidationError):
            payment.save()
        with self.assertRaises(ValidationError):
            payment.delete()


from rest_framework import status
from rest_framework.test import APITestCase

from apps.inventory.models import InventoryMovement

from .utils import InventoryScenarioMixin


class PartialPurchaseReceiptTests(InventoryScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario()

    def create_order(self, quantity="10", unit_cost="1000"):
        response = self.client.post("/api/v1/purchases/", self.purchase_payload(lines=[
            {"product": str(self.product.id), "quantity": quantity, "unit_cost": unit_cost},
        ]), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        order_id = response.data["id"]
        self.client.post(f"/api/v1/purchases/{order_id}/submit/")
        return order_id, response.data["lines"][0]["id"]

    def stock_quantity(self):
        response = self.client.get("/api/v1/inventory/stock/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
        })
        rows = response.data["results"]
        return rows[0]["quantity"] if rows else "0.000"

    def test_recepcion_parcial_acumula_y_cierra(self):
        order_id, line_id = self.create_order("10")
        first = self.client.post(f"/api/v1/purchases/{order_id}/receive/", {
            "lines": [{"line": line_id, "quantity": "4"}],
        }, format="json")
        self.assertEqual(first.status_code, status.HTTP_200_OK, first.data)
        self.assertEqual(first.data["status"], "partially_received")
        self.assertEqual(first.data["lines"][0]["received_quantity"], "4.000")
        self.assertEqual(first.data["lines"][0]["pending_quantity"], "6.000")
        self.assertEqual(self.stock_quantity(), "4.000")

        second = self.client.post(f"/api/v1/purchases/{order_id}/receive/", {
            "lines": [{"line": line_id, "quantity": "6"}],
        }, format="json")
        self.assertEqual(second.data["status"], "received")
        self.assertIsNotNone(second.data["received_at"])
        self.assertEqual(second.data["lines"][0]["received_quantity"], "10.000")
        self.assertEqual(self.stock_quantity(), "10.000")

        third = self.client.post(f"/api/v1/purchases/{order_id}/receive/", {}, format="json")
        self.assertEqual(third.status_code, status.HTTP_200_OK)
        self.assertEqual(third.data["status"], "received")
        self.assertEqual(self.stock_quantity(), "10.000")
        self.assertEqual(
            InventoryMovement.objects.filter(kind="purchase_receipt").count(), 2,
        )

    def test_no_se_puede_recibir_de_mas(self):
        order_id, line_id = self.create_order("5")
        response = self.client.post(f"/api/v1/purchases/{order_id}/receive/", {
            "lines": [{"line": line_id, "quantity": "6"}],
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            self.client.get(f"/api/v1/purchases/{order_id}/").data["status"], "ordered",
        )
        self.assertEqual(InventoryMovement.objects.filter(kind="purchase_receipt").count(), 0)

    def test_recepcion_sin_lineas_recibe_lo_pendiente(self):
        order_id, _ = self.create_order("3")
        response = self.client.post(f"/api/v1/purchases/{order_id}/receive/", {}, format="json")
        self.assertEqual(response.data["status"], "received")
        self.assertEqual(response.data["lines"][0]["received_quantity"], "3.000")

    def test_el_ultimo_costo_recibido_actualiza_el_producto(self):
        order_id, _ = self.create_order("2", "1500")
        self.client.post(f"/api/v1/purchases/{order_id}/receive/", {}, format="json")
        self.product.refresh_from_db()
        self.assertEqual(self.product.cost, Decimal("1500"))
