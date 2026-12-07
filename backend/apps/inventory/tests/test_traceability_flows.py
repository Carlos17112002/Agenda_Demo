from decimal import Decimal

from django.test import TestCase
from rest_framework import status

from apps.inventory.models import Product, StockBalance, StockBatch, StockSerial
from apps.inventory.tests.utils import InventoryScenarioMixin


class ManualMovementTraceabilityTest(InventoryScenarioMixin, TestCase):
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

    def movement(self, product, kind, quantity, **extra):
        payload = {
            "warehouse": str(self.warehouse.id), "product": str(product.id),
            "kind": kind, "quantity": str(quantity),
        }
        payload.update(extra)
        return self.client.post("/api/v1/inventory/movements/", payload, format="json")

    def test_ingreso_manual_con_lote(self):
        response = self.movement(
            self.lote, "entry", 4, unit_cost="1000", lot_code="L-MAN",
            expires_on="2027-05-01",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        batch = StockBatch.objects.get(company=self.company, lot_code="L-MAN")
        self.assertEqual(batch.quantity, Decimal("4"))
        self.assertEqual(response.data["batch"], str(batch.id))

    def test_ingreso_manual_sin_lote_conflicto(self):
        response = self.movement(self.lote, "entry", 4, unit_cost="1000")

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_salida_manual_de_serie_la_da_de_baja(self):
        self.movement(self.serie, "entry", 1, unit_cost="5000", serials=["SN-M1"])

        response = self.movement(self.serie, "exit", 1, serials=["SN-M1"])

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(
            StockSerial.objects.get(serial="SN-M1").status, StockSerial.Status.SCRAPPED,
        )

    def test_salida_manual_sin_series_conflicto(self):
        self.movement(self.serie, "entry", 1, unit_cost="5000", serials=["SN-M2"])

        response = self.movement(self.serie, "exit", 1)

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_merma_tipada_exige_motivo_y_registra_salida_auditable(self):
        self.movement(self.product, "entry", 5, unit_cost="1000")

        missing_note = self.movement(self.product, "loss", 1)
        self.assertEqual(missing_note.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("note", missing_note.data)

        response = self.movement(self.product, "loss", 1, note="Envase roto en bodega")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["kind"], "loss")
        self.assertEqual(response.data["direction"], "out")
        self.assertEqual(response.data["note"], "Envase roto en bodega")
        self.assertEqual(response.data["balance_after"], "4.000")

    def test_consumo_interno_tipado_sale_de_stock(self):
        self.movement(self.product, "entry", 3, unit_cost="1000")

        response = self.movement(
            self.product, "internal_consumption", 1, note="Uso interno del equipo",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["direction"], "out")
        self.assertEqual(response.data["balance_after"], "2.000")


class PurchaseReceiptTraceabilityTest(InventoryScenarioMixin, TestCase):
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

    def create_and_submit(self, lines):
        response = self.client.post(
            "/api/v1/purchases/",
            {"supplier": str(self.supplier.id), "warehouse": str(self.warehouse.id),
             "lines": lines},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.client.post(f"/api/v1/purchases/{response.data['id']}/submit/")
        return response.data

    def test_recepcion_registra_lote(self):
        order = self.create_and_submit([{
            "product": str(self.lote.id), "quantity": "5", "unit_cost": "1000",
            "lot_code": "L-OC", "expires_on": "2027-02-01",
        }])

        response = self.client.post(f"/api/v1/purchases/{order['id']}/receive/")

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        batch = StockBatch.objects.get(company=self.company, lot_code="L-OC")
        self.assertEqual(batch.quantity, Decimal("5"))

    def test_recepcion_sin_lote_conflicto(self):
        order = self.create_and_submit([{
            "product": str(self.lote.id), "quantity": "5", "unit_cost": "1000",
        }])

        response = self.client.post(f"/api/v1/purchases/{order['id']}/receive/")

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_recepcion_registra_series_por_linea(self):
        order = self.create_and_submit([{
            "product": str(self.serie.id), "quantity": "2", "unit_cost": "5000",
        }])
        line_id = order["lines"][0]["id"]

        response = self.client.post(
            f"/api/v1/purchases/{order['id']}/receive/",
            {"serials": {line_id: ["SN-OC-1", "SN-OC-2"]}},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            StockSerial.objects.filter(company=self.company).count(), 2,
        )


class TransferTraceabilityTest(InventoryScenarioMixin, TestCase):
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
        self.entry(self.lote, 3, lot_code="L-TRANS", expires_on="2027-03-01")
        self.entry(self.serie, 1, serials=["SN-T1"])

    def entry(self, product, quantity, **extra):
        payload = {
            "warehouse": str(self.warehouse.id), "product": str(product.id),
            "kind": "entry", "quantity": str(quantity), "unit_cost": "1000",
        }
        payload.update(extra)
        response = self.client.post("/api/v1/inventory/movements/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def create_transfer(self, lines):
        response = self.client.post("/api/v1/inventory/transfers/", {
            "from_warehouse": str(self.warehouse.id),
            "to_warehouse": str(self.warehouse2.id),
            "lines": lines,
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return response.data["id"]

    def test_transferencia_mueve_lote_y_serie_al_destino(self):
        transfer_id = self.create_transfer([
            {"product": str(self.lote.id), "quantity": "2"},
            {"product": str(self.serie.id), "quantity": "1", "serials": ["SN-T1"]},
        ])

        self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/request/")
        self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/approve/")
        dispatch = self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/dispatch/")
        complete = self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/receive/")

        self.assertEqual(dispatch.status_code, status.HTTP_200_OK, dispatch.data)
        self.assertEqual(complete.status_code, status.HTTP_200_OK, complete.data)
        origen = StockBatch.objects.get(warehouse=self.warehouse, lot_code="L-TRANS")
        destino = StockBatch.objects.get(warehouse=self.warehouse2, lot_code="L-TRANS")
        self.assertEqual(origen.quantity, Decimal("1"))
        self.assertEqual(destino.quantity, Decimal("2"))
        self.assertEqual(
            StockSerial.objects.get(serial="SN-T1").warehouse_id, self.warehouse2.id,
        )

    def test_cancelar_transferencia_restaura_el_lote(self):
        transfer_id = self.create_transfer([
            {"product": str(self.lote.id), "quantity": "2"},
        ])
        self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/request/")
        self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/approve/")
        self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/dispatch/")

        response = self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/cancel/")

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        batch = StockBatch.objects.get(warehouse=self.warehouse, lot_code="L-TRANS")
        balance = StockBalance.objects.get(
            company=self.company, warehouse=self.warehouse, product=self.lote, variant=None,
        )
        self.assertEqual(batch.quantity, Decimal("3"))
        self.assertEqual(balance.quantity, Decimal("3"))


class StocktakeTraceabilityTest(InventoryScenarioMixin, TestCase):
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

    def entry(self, product, quantity, **extra):
        payload = {
            "warehouse": str(self.warehouse.id), "product": str(product.id),
            "kind": "entry", "quantity": str(quantity), "unit_cost": "1000",
        }
        payload.update(extra)
        response = self.client.post("/api/v1/inventory/movements/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def create_stocktake(self, lines):
        return self.client.post("/api/v1/inventory/stocktakes/", {
            "warehouse": str(self.warehouse.id), "lines": lines,
        }, format="json")

    def test_conteo_ajusta_por_lote(self):
        self.entry(self.lote, 5, lot_code="L-C", expires_on="2027-04-01")
        batch = StockBatch.objects.get(lot_code="L-C")
        created = self.create_stocktake([{
            "product": str(self.lote.id), "batch": str(batch.id), "counted_quantity": "2",
        }])
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)

        response = self.client.post(
            f"/api/v1/inventory/stocktakes/{created.data['id']}/complete/",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        batch.refresh_from_db()
        self.assertEqual(batch.quantity, Decimal("2"))

    def test_conteo_de_series_da_de_baja_la_faltante(self):
        self.entry(self.serie, 2, serials=["SN-A", "SN-B"])
        created = self.create_stocktake([{
            "product": str(self.serie.id), "serials": ["SN-A"],
        }])
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        line = created.data["lines"][0]
        self.assertEqual(Decimal(line["counted_quantity"]), Decimal("1"))

        response = self.client.post(
            f"/api/v1/inventory/stocktakes/{created.data['id']}/complete/",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(
            StockSerial.objects.get(serial="SN-B").status, StockSerial.Status.SCRAPPED,
        )
        self.assertEqual(
            StockSerial.objects.get(serial="SN-A").status, StockSerial.Status.IN_STOCK,
        )
