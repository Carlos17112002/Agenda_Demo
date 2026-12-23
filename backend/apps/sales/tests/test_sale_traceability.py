from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.inventory.models import InventoryMovement, StockBatch, StockSerial
from apps.inventory.services import create_manual_movement
from apps.inventory.tests.utils import InventoryScenarioMixin
from apps.sales.models import Sale, SaleLine
from apps.sales.serializers import SaleLineSerializer
from apps.sales.services import cancel_sale, complete_sale, create_sale
from apps.sales.tests.utils import SalesScenarioMixin


class SaleLineSerialsFieldTest(SalesScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()

    def test_linea_de_venta_guarda_series(self):
        sale = Sale.objects.create(company=self.company, branch=self.branch)
        line = SaleLine.objects.create(
            company=self.company, sale=sale, kind=SaleLine.Kind.PRODUCT,
            product=self.product, description="Shampoo", quantity=Decimal("1"),
            unit_price=Decimal("2000"), serials=["SN-1", "SN-2"],
        )

        self.assertEqual(line.serials, ["SN-1", "SN-2"])

    def test_linea_de_venta_sin_series_usa_lista_vacia(self):
        sale = Sale.objects.create(company=self.company, branch=self.branch)
        line = SaleLine.objects.create(
            company=self.company, sale=sale, kind=SaleLine.Kind.PRODUCT,
            product=self.product, description="Shampoo", quantity=Decimal("1"),
            unit_price=Decimal("2000"),
        )

        self.assertEqual(line.serials, [])

    def test_linea_de_venta_referencia_lote(self):
        batch = StockBatch.objects.create(
            company=self.company, warehouse=self.warehouse,
            product=self.product, lot_code="L-VENTA", quantity=Decimal("5"),
        )
        sale = Sale.objects.create(company=self.company, branch=self.branch)
        line = SaleLine.objects.create(
            company=self.company, sale=sale, kind=SaleLine.Kind.PRODUCT,
            product=self.product, description="Shampoo", quantity=Decimal("1"),
            unit_price=Decimal("2000"), batch=batch,
        )

        self.assertEqual(line.batch, batch)
        self.assertEqual(str(SaleLineSerializer(line).data["batch"]), str(batch.id))

    def test_serializer_expone_series(self):
        sale = Sale.objects.create(company=self.company, branch=self.branch)
        line = SaleLine.objects.create(
            company=self.company, sale=sale, kind=SaleLine.Kind.PRODUCT,
            product=self.product, description="Shampoo", quantity=Decimal("1"),
            unit_price=Decimal("2000"), serials=["SN-9"],
        )

        self.assertEqual(SaleLineSerializer(line).data["serials"], ["SN-9"])


class SaleTraceabilityTest(InventoryScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()

    def test_venta_consume_fefo_y_anulacion_restaura_lote(self):
        self.product.track_batches = True
        self.product.save(update_fields=["track_batches"])
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("3"),
            lot_code="L-V", expires_on=date(2027, 2, 1),
        )
        sale = create_sale(
            company=self.company, branch=self.branch, warehouse=self.warehouse,
            lines=[{"product": self.product, "quantity": Decimal("2")}],
            discount=Decimal("4000"),
        )
        complete_sale(sale=sale, payments=[])
        batch = StockBatch.objects.get(company=self.company, lot_code="L-V")
        self.assertEqual(batch.quantity, Decimal("1"))
        cancel_sale(sale=sale, reason="prueba")
        batch.refresh_from_db()
        self.assertEqual(batch.quantity, Decimal("3"))

    def test_venta_de_serie_la_liga_y_anulacion_la_devuelve(self):
        self.product.track_serials = True
        self.product.save(update_fields=["track_serials"])
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("1"), serials=["SN-V"],
        )
        sale = create_sale(
            company=self.company, branch=self.branch, warehouse=self.warehouse,
            lines=[{"product": self.product, "quantity": Decimal("1"), "serials": ["SN-V"]}],
            discount=Decimal("2000"),
        )
        complete_sale(sale=sale, payments=[])
        serial = StockSerial.objects.get(company=self.company, serial="SN-V")
        self.assertEqual(serial.status, StockSerial.Status.SOLD)
        self.assertIsNotNone(serial.sale_line_id)
        cancel_sale(sale=sale, reason="prueba")
        serial.refresh_from_db()
        self.assertEqual(serial.status, StockSerial.Status.IN_STOCK)
        self.assertIsNone(serial.sale_line_id)

    def test_venta_de_serie_guarda_el_costo_del_producto(self):
        self.product.track_serials = True
        self.product.save(update_fields=["track_serials"])
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("2"),
            unit_cost=Decimal("1200"), serials=["SN-1", "SN-2"],
        )
        sale = create_sale(
            company=self.company, branch=self.branch, warehouse=self.warehouse,
            lines=[{"product": self.product, "quantity": Decimal("2"),
                    "serials": ["SN-1", "SN-2"]}],
        )
        complete_sale(sale=sale, payments=[{"method": "card", "amount": sale.total}])
        self.assertEqual(sale.lines.get().unit_cost, Decimal("1200"))
