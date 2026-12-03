from datetime import date, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.inventory.models import (
    InventoryMovement, PurchaseLine, PurchaseOrder, StockBatch, StockSerial,
    Stocktake, StocktakeLine, Transfer, TransferLine,
)
from apps.inventory.tests.utils import InventoryScenarioMixin


class StockBatchModelTest(InventoryScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()

    def make_batch(self, lot="L-1", **overrides):
        data = {
            "company": self.company, "warehouse": self.warehouse,
            "product": self.product, "lot_code": lot, "quantity": Decimal("5"),
        }
        data.update(overrides)
        return StockBatch.objects.create(**data)

    def test_lote_unico_por_bodega_producto_y_codigo(self):
        self.make_batch()

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_batch()

    def test_mismo_codigo_permitido_en_otra_bodega(self):
        self.make_batch()
        batch = self.make_batch(warehouse=self.warehouse2)

        self.assertEqual(batch.lot_code, "L-1")

    def test_cantidad_de_lote_no_puede_ser_negativa(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_batch(quantity=Decimal("-1"))

    def test_lote_expone_estado_de_vencimiento(self):
        batch = self.make_batch(expires_on=date.today() - timedelta(days=1))

        self.assertEqual(batch.expiry_status, "expired")


class StockSerialModelTest(InventoryScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()

    def test_serie_unica_por_empresa(self):
        StockSerial.objects.create(
            company=self.company, product=self.product,
            warehouse=self.warehouse, serial="SN-1",
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            StockSerial.objects.create(
                company=self.company, product=self.product,
                warehouse=self.warehouse, serial="SN-1",
            )

    def test_serie_nace_en_stock(self):
        serial = StockSerial.objects.create(
            company=self.company, product=self.product,
            warehouse=self.warehouse, serial="SN-2",
        )

        self.assertEqual(serial.status, StockSerial.Status.IN_STOCK)

    def test_misma_serie_permitida_en_otra_empresa(self):
        foreign = self.foreign_objects()
        StockSerial.objects.create(
            company=self.company, product=self.product,
            warehouse=self.warehouse, serial="SN-3",
        )
        serial = StockSerial.objects.create(
            company=foreign["company"], product=foreign["product"],
            warehouse=foreign["warehouse"], serial="SN-3",
        )

        self.assertEqual(serial.serial, "SN-3")


class TraceabilityFieldsTest(InventoryScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()

    def test_movimiento_referencia_lote_y_serie(self):
        batch = StockBatch.objects.create(
            company=self.company, warehouse=self.warehouse,
            product=self.product, lot_code="L-9", quantity=Decimal("1"),
        )
        serial = StockSerial.objects.create(
            company=self.company, product=self.product,
            warehouse=self.warehouse, serial="SN-9", batch=batch,
        )
        movement = InventoryMovement.objects.create(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, direction=InventoryMovement.Direction.IN,
            quantity=Decimal("1"), batch=batch, serial=serial,
        )

        self.assertEqual(movement.batch, batch)
        self.assertEqual(movement.serial, serial)

    def test_linea_de_compra_guarda_lote_y_vencimiento(self):
        order = PurchaseOrder.objects.create(
            company=self.company, supplier=self.supplier, warehouse=self.warehouse,
        )
        line = PurchaseLine.objects.create(
            company=self.company, purchase=order, product=self.product,
            quantity=Decimal("3"), unit_cost=Decimal("1000"),
            lot_code="L-COMPRA", expires_on=date(2027, 1, 31),
        )

        self.assertEqual(line.lot_code, "L-COMPRA")
        self.assertEqual(line.expires_on, date(2027, 1, 31))

    def test_linea_de_traspaso_guarda_series(self):
        transfer = Transfer.objects.create(
            company=self.company, from_warehouse=self.warehouse,
            to_warehouse=self.warehouse2,
        )
        line = TransferLine.objects.create(
            company=self.company, transfer=transfer, product=self.product,
            quantity=Decimal("2"), serials=["SN-A", "SN-B"],
        )

        self.assertEqual(line.serials, ["SN-A", "SN-B"])

    def test_linea_de_conteo_guarda_lote_y_series(self):
        stocktake = Stocktake.objects.create(
            company=self.company, warehouse=self.warehouse,
        )
        batch = StockBatch.objects.create(
            company=self.company, warehouse=self.warehouse,
            product=self.product, lot_code="L-C", quantity=Decimal("2"),
        )
        line = StocktakeLine.objects.create(
            company=self.company, stocktake=stocktake, product=self.product,
            counted_quantity=Decimal("2"), batch=batch, serials=["SN-C"],
        )

        self.assertEqual(line.batch, batch)
        self.assertEqual(line.serials, ["SN-C"])
