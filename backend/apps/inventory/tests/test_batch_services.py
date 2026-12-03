from datetime import date
from decimal import Decimal

from django.test import TestCase
from rest_framework.exceptions import ValidationError

from apps.inventory.models import (
    InventoryMovement, Product, StockBalance, StockBatch, StockSerial,
)
from apps.inventory.services import (
    InsufficientStock, NeedsBatch, NeedsSerials, record_consumption, record_intake,
)
from apps.inventory.tests.utils import InventoryScenarioMixin


class BatchServiceTest(InventoryScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()
        self.lote = Product.objects.create(
            company=self.company, sku="SKU-LOTE", name="Crema", cost=Decimal("1000"),
            price=Decimal("2000"), track_batches=True,
        )
        self.serie = Product.objects.create(
            company=self.company, sku="SKU-SERIE", name="Secador", cost=Decimal("5000"),
            price=Decimal("9000"), track_serials=True,
        )

    def intake(self, product, quantity, **kwargs):
        return record_intake(
            company=self.company, warehouse=self.warehouse, product=product,
            kind=InventoryMovement.Kind.ENTRY, direction=InventoryMovement.Direction.IN,
            quantity=quantity, unit_cost=Decimal("1000"), **kwargs,
        )

    def consume(self, product, quantity, **kwargs):
        return record_consumption(
            company=self.company, warehouse=self.warehouse, product=product,
            kind=InventoryMovement.Kind.EXIT, quantity=quantity, **kwargs,
        )

    def test_ingreso_con_lote_exige_codigo_y_vencimiento(self):
        with self.assertRaises(NeedsBatch):
            self.intake(self.lote, 5, lot_code="L-1")

        with self.assertRaises(NeedsBatch):
            self.intake(self.lote, 5, expires_on=date(2027, 1, 1))

    def test_lote_acumula_existencias_y_balance(self):
        self.intake(self.lote, 5, lot_code="L-1", expires_on=date(2027, 1, 1))
        self.intake(self.lote, 3, lot_code="L-1", expires_on=date(2027, 1, 1))

        batch = StockBatch.objects.get(company=self.company, lot_code="L-1")
        balance = StockBalance.objects.get(
            company=self.company, warehouse=self.warehouse, product=self.lote, variant=None,
        )
        self.assertEqual(batch.quantity, Decimal("8"))
        self.assertEqual(balance.quantity, Decimal("8"))

    def test_fefo_consume_primero_el_lote_que_vence_antes(self):
        self.intake(self.lote, 5, lot_code="L-TARDE", expires_on=date(2027, 6, 1))
        self.intake(self.lote, 2, lot_code="L-PRONTO", expires_on=date(2027, 1, 15))

        movements = self.consume(self.lote, 3)

        self.assertEqual(
            [(m.batch.lot_code, m.quantity) for m in movements],
            [("L-PRONTO", Decimal("2")), ("L-TARDE", Decimal("1"))],
        )
        tarde = StockBatch.objects.get(lot_code="L-TARDE")
        self.assertEqual(tarde.quantity, Decimal("4"))
        balance = StockBalance.objects.get(
            company=self.company, warehouse=self.warehouse, product=self.lote, variant=None,
        )
        self.assertEqual(balance.quantity, Decimal("4"))

    def test_fefo_insuficiente_levanta_error(self):
        self.intake(self.lote, 2, lot_code="L-1", expires_on=date(2027, 1, 15))

        with self.assertRaises(InsufficientStock):
            self.consume(self.lote, 5)

    def test_salida_sin_series_exige_series(self):
        self.intake(self.serie, 1, serials=["SN-1"])

        with self.assertRaises(NeedsSerials):
            self.consume(self.serie, 1)

    def test_ingreso_registra_series_y_movimientos_unitarios(self):
        movements = self.intake(self.serie, 2, serials=["SN-1", "SN-2"])

        self.assertEqual(len(movements), 2)
        self.assertEqual(
            list(StockSerial.objects.filter(company=self.company)
                 .order_by("serial").values_list("serial", flat=True)),
            ["SN-1", "SN-2"],
        )

    def test_serie_duplicada_es_invalida(self):
        self.intake(self.serie, 1, serials=["SN-1"])

        with self.assertRaises(ValidationError):
            self.intake(self.serie, 1, serials=["SN-1"])

    def test_serie_no_se_vende_dos_veces(self):
        self.intake(self.serie, 1, serials=["SN-1"])
        self.consume(self.serie, 1, serials=["SN-1"])

        with self.assertRaises(InsufficientStock):
            self.consume(self.serie, 1, serials=["SN-1"])

    def test_venta_marca_serie_vendida(self):
        self.intake(self.serie, 1, serials=["SN-1"])

        self.consume(self.serie, 1, serials=["SN-1"], serial_status=StockSerial.Status.SOLD)

        self.assertEqual(StockSerial.objects.get(serial="SN-1").status, StockSerial.Status.SOLD)

    def test_series_deben_calzar_con_la_cantidad(self):
        with self.assertRaises(ValidationError):
            self.intake(self.serie, 2, serials=["SN-1"])
