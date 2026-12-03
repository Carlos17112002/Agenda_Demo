# Inventario avanzado — Entrega 2: Lotes y números de serie — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Agregar trazabilidad por lote (con vencimientos y consumo FEFO) y por número de serie (una serie por unidad, ligada a la venta), integrándola con el libro de stock, compras, traspasos, conteos, ventas y sync móvil, con una pestaña Lotes y búsqueda de series en el panel web y en Flutter.

**Architecture:** `StockBatch` y `StockSerial` cuelgan de la empresa y de `(warehouse, product, variant)`. El libro `InventoryMovement` gana referencias opcionales a lote y serie y sigue siendo inmutable. Dos helpers nuevos en `apps/inventory/services.py` —`record_intake` (entradas) y `record_consumption` (salidas)— envuelven a `record_movement`: reparten una operación en varios movimientos (FEFO por vencimiento, una serie por movimiento) y ajustan `StockBatch.quantity` en la misma transacción que el saldo. Ventas, compras, traspasos y conteos usan esos helpers en vez de llamar a `record_movement` directo para productos trazables. La web suma la pestaña Lotes (vencidos / por vencer 30 días) y una búsqueda de series; Flutter refleja lo mismo en la pantalla de inventario.

**Tech Stack:** Django 6 + DRF, SQLite local, React 18 + Vite + TanStack Query + MSW/Vitest, Flutter + Provider.

**Spec:** `docs/superpowers/specs/2026-11-30-inventario-avanzado-design.md` (§5 Entrega 2)

## Global Constraints

- **Sin commits ni push sin autorización explícita de Carlos.** Ninguna tarea termina con `git add`, `git commit` ni `git push`; se deja todo verificado y sin commitear.
- Ejecución inline en `master` con **checkpoint por fase**: al cerrar backend, web y Flutter, correr sus suites, resumir y esperar el OK de Carlos antes de la fase siguiente.
- Aislamiento por empresa en toda lectura y escritura, en servidor. `company` nunca se acepta del cliente (`TenantScopedModel`, `request.tenant`); un recurso de otra empresa responde 404/400.
- UUID como identificador público; `DecimalField` para dinero y cantidades; fechas con zona horaria; `expires_on` es fecha sin hora.
- `InventoryMovement` sigue siendo un libro **inmutable**: sin edición ni borrado; correcciones por movimientos compensatorios.
- Toda operación que toca stock usa `transaction.atomic()` y `select_for_update()` sobre saldo y lote.
- El stock disponible nunca se muestra negativo; la cantidad de un lote nunca supera la del saldo `(warehouse, product, variant)` ni baja de cero.
- El backend valida `inventory.read/write`, `purchases.read/write` y `PlanFeature.Code.INVENTORY`.
- La base de datos sigue siendo local (SQLite); los constraints condicionales deben funcionar en SQLite y PostgreSQL.
- UI y textos en **español (Chile)**; web **claro por defecto** con variantes `dark:`.
- Nunca exponer secretos ni tokens en el frontend.
- Comandos:
  - Backend (desde la raíz): `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.<archivo> -v 2`
  - Migraciones: `cd backend && DJANGO_TESTING=true python manage.py makemigrations --check --dry-run`
  - Web (desde `web/`): `npx vitest run <archivo>`, `npm test -- --run --maxWorkers=4`, `npm run build`, `npm run lint`
  - Flutter (desde `mobile/`): `flutter test [archivo]`, `flutter analyze`

## Orden de migraciones (importante)

Para evitar un ciclo entre apps:

1. `sales.0003` — agrega `SaleLine.serials` (JSON, sin FK a inventario).
2. `inventory.0006` — crea `StockBatch`/`StockSerial` (con FK `sale_line` a `sales.SaleLine`), campos de trazabilidad en movimientos/líneas; depende de `sales.0003`.
3. `sales.0004` — agrega `SaleLine.batch` FK a `inventory.StockBatch`; depende de `inventory.0006`.

## Estructura de archivos

**Backend**

- `backend/apps/sales/models.py`: `SaleLine.serials`, `SaleLine.batch`.
- `backend/apps/inventory/models.py`: `StockBatch`, `StockSerial`, `InventoryMovement.batch/serial`, `PurchaseLine.lot_code/expires_on`, `TransferLine.serials`, `StocktakeLine.batch/serials`.
- `backend/apps/inventory/services.py`: `NeedsBatch`, `NeedsSerials`, `_fefo_batches`, `record_movement` extendido, `record_intake`, `record_consumption`; cableado en compras, traspasos, conteos y movimientos manuales.
- `backend/apps/sales/services.py`: líneas con lote/series, consumo al completar y restauración al anular.
- `backend/apps/inventory/serializers.py`, `views.py`, `admin.py`: serializers de lote/serie, acciones `batches`/`serials`, viewsets con filtros.
- `backend/config/urls.py`: rutas `batches` y `serials`.
- `backend/apps/mobile/sync.py`, `operations.py`, `serializers.py`: recursos `batches`/`serials` y movimiento con lote/series.
- Pruebas nuevas: `apps/inventory/tests/test_traceability_models.py`, `test_batch_services.py`, `test_traceability_flows.py`, `test_traceability_api.py`; `apps/sales/tests/test_sale_traceability.py`; `apps/mobile/tests/test_traceability_sync.py`.

**Web**

- `web/src/api/inventory.ts`, `web/src/api/queryKeys.ts`: tipos `StockBatch`/`StockSerial` y llamadas.
- `web/src/features/inventory/InventoryBatchesTab.tsx` (+ test): resumen de vencimientos, filtros, tabla y búsqueda de series.
- `web/src/features/inventory/InventoryPage.tsx` (+ test): quinta pestaña Lotes.

**Flutter**

- `mobile/lib/data/models.dart`: `ProductRecord.trackBatches/trackSerials`, `BatchRecord`, `SerialRecord`.
- `mobile/lib/state/app_state.dart`: getters de lotes y búsqueda de series.
- `mobile/lib/screens/inventory_screen.dart`: sección Lotes, hoja de búsqueda de series y campos de lote/series en `MovementSheet`.
- `mobile/test/models_test.dart`, `mobile/test/inventory_traceability_test.dart` (nuevo).

---

# Fase 1 — Backend

### Task 1: `SaleLine.serials` y migración base de ventas

**Files:**
- Modify: `backend/apps/sales/models.py` (clase `SaleLine`)
- Create (por `makemigrations`): `backend/apps/sales/migrations/0003_saleline_serials.py`
- Test: `backend/apps/sales/tests/test_sale_traceability.py` (nuevo, primer caso)

**Interfaces:**
- Produce: `SaleLine.serials: list[str]` (JSON, default `[]`), expuesto en `SaleLineSerializer` como `serials`.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `backend/apps/sales/tests/test_sale_traceability.py`:

```python
from django.test import TestCase

from apps.sales.models import SaleLine


class SaleLineTraceabilityFieldsTest(TestCase):
    def test_la_linea_inicia_sin_series(self):
        self.assertEqual(SaleLine(serials=None).serials or [], [])
```

- [ ] **Step 2: Correrla y ver que falla**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.sales.tests.test_sale_traceability -v 2`
Expected: FAIL con `TypeError`/`AttributeError` por campo inexistente.

- [ ] **Step 3: Implementar el campo**

En `backend/apps/sales/models.py`, dentro de `SaleLine` (junto a `unit_cost`):

```python
    serials = models.JSONField(default=list, blank=True)
```

- [ ] **Step 4: Generar migración y correr la prueba**

Run: `cd backend && DJANGO_TESTING=true python manage.py makemigrations sales --name saleline_serials`
Expected: crea `0003_saleline_serials.py`.

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.sales.tests.test_sale_traceability -v 2`
Expected: PASS.

- [ ] **Step 5: Exponer `serials` en el serializer de salida**

En `backend/apps/sales/serializers.py`, agrega `"serials"` a los `fields` de `SaleLineSerializer` (es un JSONField, DRF lo serializa como lista).

- [ ] **Step 6: Verificar**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.sales.tests.test_sale_traceability -v 2`
Expected: PASS.

---

### Task 2: Modelos de lote y serie en inventario

**Files:**
- Modify: `backend/apps/inventory/models.py`
- Create (por `makemigrations`): `backend/apps/inventory/migrations/0006_stockbatch_stockserial_and_traceability.py`
- Test: `backend/apps/inventory/tests/test_traceability_models.py` (nuevo)

**Interfaces:**
- Produce: `StockBatch(company, warehouse, product, variant, lot_code, expires_on, quantity, unit_cost, active)`.
- Produce: `StockSerial(company, warehouse, product, variant, batch, serial, status, sale_line)` con `Status.IN_STOCK/SOLD/RETURNED/SCRAPPED`.
- Produce: `InventoryMovement.batch`, `InventoryMovement.serial`, `PurchaseLine.lot_code/expires_on`, `TransferLine.serials`, `StocktakeLine.batch/serials`.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `backend/apps/inventory/tests/test_traceability_models.py`:

```python
from datetime import date
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.inventory.models import Product, StockBatch, StockSerial, Warehouse
from apps.inventory.tests.utils import InventoryScenarioMixin


class TraceabilityModelTest(InventoryScenarioMixin, TestCase):
    def test_lote_unico_por_bodega_producto_y_lote(self):
        StockBatch.objects.create(
            company=self.company, warehouse=self.warehouse, product=self.product,
            lot_code="L-1", expires_on=date(2027, 1, 31),
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                StockBatch.objects.create(
                    company=self.company, warehouse=self.warehouse, product=self.product,
                    lot_code="L-1", expires_on=date(2027, 2, 28),
                )

    def test_serie_unica_por_empresa(self):
        StockSerial.objects.create(
            company=self.company, warehouse=self.warehouse, product=self.product,
            serial="SN-0001",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                StockSerial.objects.create(
                    company=self.company, warehouse=self.warehouse, product=self.product,
                    serial="SN-0001",
                )

    def test_lote_inicia_en_cero_y_serie_en_stock(self):
        batch = StockBatch.objects.create(
            company=self.company, warehouse=self.warehouse, product=self.product, lot_code="L-2",
        )
        serial = StockSerial.objects.create(
            company=self.company, warehouse=self.warehouse, product=self.product, serial="SN-2",
            batch=batch,
        )
        self.assertEqual(batch.quantity, Decimal("0"))
        self.assertEqual(serial.status, StockSerial.Status.IN_STOCK)
```

> Si `InventoryScenarioMixin` no expone `self.warehouse`, usa `Warehouse.objects.create(company=self.company, name="Central", code="CEN")` y guarda la referencia. Revisa `backend/apps/inventory/tests/utils.py` antes de correr.

- [ ] **Step 2: Correrla y ver que falla**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_traceability_models -v 2`
Expected: FAIL con `ImportError: cannot import name 'StockBatch'`.

- [ ] **Step 3: Implementar los modelos**

Agrega al final de `backend/apps/inventory/models.py` (importa `uuid` ya existe; usa `Decimal`):

```python
class StockBatch(TenantScopedModel):
    """Lote físico de un producto en una bodega; su cantidad suma al saldo."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="batches")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="batches")
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT, related_name="batches",
    )
    lot_code = models.CharField(max_length=64)
    expires_on = models.DateField(null=True, blank=True)
    quantity = models.DecimalField(max_digits=14, decimal_places=3, default=Decimal("0"))
    unit_cost = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["expires_on", "created_at"]
        indexes = [
            models.Index(fields=["company", "warehouse", "product"]),
            models.Index(fields=["company", "expires_on"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["warehouse", "product", "lot_code"],
                condition=models.Q(variant__isnull=True),
                name="unique_batch_lot_no_variant",
            ),
            models.UniqueConstraint(
                fields=["warehouse", "product", "variant", "lot_code"],
                condition=models.Q(variant__isnull=False),
                name="unique_batch_lot_with_variant",
            ),
            models.CheckConstraint(condition=models.Q(quantity__gte=0), name="batch_quantity_not_negative"),
            models.CheckConstraint(condition=models.Q(unit_cost__gte=0), name="batch_cost_not_negative"),
        ]

    def __str__(self):
        return f"{self.product} · lote {self.lot_code}"


class StockSerial(TenantScopedModel):
    """Unidad serializada; su estado sigue el ciclo de vida de la pieza."""

    class Status(models.TextChoices):
        IN_STOCK = "in_stock", "En stock"
        SOLD = "sold", "Vendida"
        RETURNED = "returned", "Devuelta"
        SCRAPPED = "scrapped", "Dada de baja"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="serials")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="serials")
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT, related_name="serials",
    )
    batch = models.ForeignKey(
        StockBatch, null=True, blank=True, on_delete=models.PROTECT, related_name="serials",
    )
    serial = models.CharField(max_length=120)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.IN_STOCK)
    sale_line = models.ForeignKey(
        "sales.SaleLine", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="serials",
    )

    class Meta:
        ordering = ["serial"]
        indexes = [
            models.Index(fields=["company", "product", "status"]),
            models.Index(fields=["company", "warehouse", "status"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["company", "serial"], name="unique_serial_per_company"),
        ]

    def __str__(self):
        return self.serial
```

En `InventoryMovement` agrega, después de `variant`:

```python
    batch = models.ForeignKey(
        StockBatch, null=True, blank=True, on_delete=models.PROTECT, related_name="movements",
    )
    serial = models.ForeignKey(
        StockSerial, null=True, blank=True, on_delete=models.PROTECT, related_name="movements",
    )
```

En `PurchaseLine`, después de `variant`:

```python
    lot_code = models.CharField(max_length=64, blank=True)
    expires_on = models.DateField(null=True, blank=True)
```

En `TransferLine`, después de `unit_cost`:

```python
    serials = models.JSONField(default=list, blank=True)
```

Ubica `StocktakeLine` y agrega, después de `variant`:

```python
    batch = models.ForeignKey(
        StockBatch, null=True, blank=True, on_delete=models.PROTECT, related_name="stocktake_lines",
    )
    serials = models.JSONField(default=list, blank=True)
```

- [ ] **Step 4: Generar migración**

Run: `cd backend && DJANGO_TESTING=true python manage.py makemigrations inventory --name stockbatch_stockserial_and_traceability`
Expected: `0006_stockbatch_stockserial_and_traceability.py` con dependencia de `sales.0003`.

- [ ] **Step 5: Correr la prueba**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_traceability_models -v 2`
Expected: PASS (3 pruebas).

---

### Task 3: `SaleLine.batch` FK a lotes

**Files:**
- Modify: `backend/apps/sales/models.py` (clase `SaleLine`)
- Create (por `makemigrations`): `backend/apps/sales/migrations/0004_saleline_batch.py`
- Test: `backend/apps/sales/tests/test_sale_traceability.py` (agregar caso)

**Interfaces:**
- Produce: `SaleLine.batch: StockBatch | None` (FK `inventory.StockBatch`, `null=True`), expuesto como `batch` en `SaleLineSerializer`.

- [ ] **Step 1: Escribir la prueba que falla**

Agrega a `test_sale_traceability.py`:

```python
from datetime import date
from unittest import mock

from apps.inventory.models import StockBatch


class SaleLineBatchFieldTest(TestCase):
    def test_la_linea_guarda_el_lote_elegido(self):
        batch = mock.Mock(pk="batch-1")
        line = SaleLine(serials=[], batch=batch)
        self.assertEqual(line.serials, [])
        self.assertIs(line.batch, batch)
```

- [ ] **Step 2: Correrla y ver que falla**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.sales.tests.test_sale_traceability -v 2`
Expected: FAIL con `TypeError: 'batch' is an invalid keyword argument`.

- [ ] **Step 3: Implementar y migrar**

En `SaleLine`:

```python
    batch = models.ForeignKey(
        "inventory.StockBatch", null=True, blank=True, on_delete=models.PROTECT,
        related_name="sale_lines",
    )
```

Run: `cd backend && DJANGO_TESTING=true python manage.py makemigrations sales --name saleline_batch`
Expected: `0004_saleline_batch.py` depende de `sales.0003` e `inventory.0006`.

- [ ] **Step 4: Exponerlo y correr la prueba**

En `SaleLineSerializer`, agrega `batch = serializers.UUIDField(source="batch_id", read_only=True, allow_null=True)` y `"batch"` en `fields`.

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.sales.tests.test_sale_traceability -v 2`
Expected: PASS.

---

### Task 4: Servicios de trazabilidad (FEFO, entrada, consumo)

**Files:**
- Modify: `backend/apps/inventory/services.py`
- Test: `backend/apps/inventory/tests/test_batch_services.py` (nuevo)

**Interfaces:**
- Produce: `NeedsBatch`, `NeedsSerials` (subclases de `InventoryError`, códigos `needs_batch`/`needs_serials`).
- Produce: `record_intake(*, company, warehouse, product, variant=None, kind, quantity, unit_cost=None, lot_code="", expires_on=None, serials=None, reference_type="", reference_id="", note="", actor=None) -> list[InventoryMovement]`.
- Produce: `record_consumption(*, company, warehouse, product, variant=None, kind, quantity, unit_cost=None, batch=None, serials=None, serial_status=None, reference_type="", reference_id="", note="", actor=None) -> list[InventoryMovement]`.
- Modifica: `record_movement(..., batch=None, serial=None)`.

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `backend/apps/inventory/tests/test_batch_services.py`:

```python
from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase

from apps.inventory.models import (
    InventoryMovement, Product, StockBatch, StockSerial, StockBalance, Warehouse,
)
from apps.inventory.services import (
    InsufficientStock, NeedsBatch, NeedsSerials, record_consumption, record_intake,
)
from apps.inventory.tests.utils import InventoryScenarioMixin


class BatchServiceTest(InventoryScenarioMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.product.track_batches = True
        self.product.save(update_fields=["track_batches"])

    def test_entrada_sin_lote_falla(self):
        with self.assertRaises(NeedsBatch):
            record_intake(
                company=self.company, warehouse=self.warehouse, product=self.product,
                kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("5"),
            )

    def test_suma_de_lotes_igual_al_saldo(self):
        record_intake(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("4"),
            lot_code="L-A", expires_on=date(2027, 1, 31),
        )
        record_intake(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("3"),
            lot_code="L-B", expires_on=date(2027, 3, 31),
        )
        balance = StockBalance.objects.get(
            company=self.company, warehouse=self.warehouse, product=self.product, variant=None,
        )
        total_lotes = sum(
            batch.quantity for batch in StockBatch.objects.filter(
                company=self.company, warehouse=self.warehouse, product=self.product,
            )
        )
        self.assertEqual(balance.quantity, Decimal("7"))
        self.assertEqual(total_lotes, balance.quantity)

    def test_fefo_consume_el_lote_que_vence_antes(self):
        record_intake(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("5"),
            lot_code="L-TARDE", expires_on=date(2027, 6, 30),
        )
        record_intake(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("2"),
            lot_code="L-PRONTO", expires_on=date(2027, 1, 15),
        )
        movements = record_consumption(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.EXIT, quantity=Decimal("3"),
        )
        por_lote = {m.batch.lot_code: m.quantity for m in movements}
        self.assertEqual(por_lote, {"L-PRONTO": Decimal("2"), "L-TARDE": Decimal("1")})

    def test_fefo_sin_stock_suficiente_falla(self):
        record_intake(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("1"),
            lot_code="L-UNICO", expires_on=date(2027, 1, 31),
        )
        with self.assertRaises(InsufficientStock):
            record_consumption(
                company=self.company, warehouse=self.warehouse, product=self.product,
                kind=InventoryMovement.Kind.EXIT, quantity=Decimal("2"),
            )


class SerialServiceTest(InventoryScenarioMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.product.track_serials = True
        self.product.save(update_fields=["track_serials"])

    def test_entrada_exige_una_serie_por_unidad(self):
        with self.assertRaises(NeedsSerials):
            record_intake(
                company=self.company, warehouse=self.warehouse, product=self.product,
                kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("2"),
            )

    def test_entrada_registra_series_en_stock(self):
        record_intake(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("2"),
            serials=["SN-1", "SN-2"],
        )
        self.assertEqual(
            StockSerial.objects.filter(company=self.company, status=StockSerial.Status.IN_STOCK).count(), 2,
        )

    def test_serie_no_puede_repetirse(self):
        record_intake(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("1"), serials=["SN-1"],
        )
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            record_intake(
                company=self.company, warehouse=self.warehouse, product=self.product,
                kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("1"), serials=["SN-1"],
            )

    def test_serie_no_puede_venderse_dos_veces(self):
        record_intake(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("1"), serials=["SN-1"],
        )
        record_consumption(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.SALE, quantity=Decimal("1"), serials=["SN-1"],
            serial_status=StockSerial.Status.SOLD,
        )
        with self.assertRaises(InsufficientStock):
            record_consumption(
                company=self.company, warehouse=self.warehouse, product=self.product,
                kind=InventoryMovement.Kind.SALE, quantity=Decimal("1"), serials=["SN-1"],
                serial_status=StockSerial.Status.SOLD,
            )

    def test_consumo_marca_la_serie_como_vendida(self):
        record_intake(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("1"), serials=["SN-9"],
        )
        record_consumption(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.SALE, quantity=Decimal("1"), serials=["SN-9"],
            serial_status=StockSerial.Status.SOLD,
        )
        self.assertEqual(
            StockSerial.objects.get(company=self.company, serial="SN-9").status,
            StockSerial.Status.SOLD,
        )
```

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_batch_services -v 2`
Expected: FAIL con `ImportError` de `record_intake`/`NeedsBatch`.

- [ ] **Step 3: Implementar helpers**

En `backend/apps/inventory/services.py`:

Imports nuevos:

```python
from django.db.models import F
from .models import StockBatch, StockSerial
```

(Suma al import existente de `.models`.)

Excepciones después de `InvalidInventoryState`:

```python
class NeedsBatch(InventoryError):
    default_detail = "Este producto requiere lote y fecha de vencimiento para ingresar stock."
    default_code = "needs_batch"


class NeedsSerials(InventoryError):
    default_detail = "Este producto requiere los números de serie de cada unidad."
    default_code = "needs_serials"
```

Helpers antes de `record_movement`:

```python
def _lock_batch(company, warehouse, product, variant, lot_code, expires_on, unit_cost=None):
    batch, _ = StockBatch.objects.get_or_create(
        company=company, warehouse=warehouse, product=product, variant=variant,
        lot_code=lot_code,
        defaults={
            "expires_on": expires_on,
            "quantity": Decimal("0"),
            "unit_cost": _decimal(unit_cost or 0),
        },
    )
    return StockBatch.objects.select_for_update().get(pk=batch.pk)


def _fefo_batches(company, warehouse, product, variant, quantity):
    batches = list(
        StockBatch.objects.select_for_update().filter(
            company=company, warehouse=warehouse, product=product, variant=variant,
            active=True, quantity__gt=0,
        ).order_by(F("expires_on").asc(nulls_last=True), "created_at", "id")
    )
    picks, remaining = [], quantity
    for batch in batches:
        if remaining <= 0:
            break
        take = min(batch.quantity, remaining)
        picks.append((batch, take))
        remaining -= take
    if remaining > 0:
        label = f"{product.name} · {variant.name}" if variant is not None else product.name
        raise InsufficientStock(f"No hay stock suficiente de {label} en {warehouse.name}.")
    return picks


def _clean_serials(serials):
    return [str(value).strip() for value in (serials or []) if str(value).strip()]
```

Extiende `record_movement` (firma y validaciones/tramo transaccional):

```python
def record_movement(*, company, warehouse, product, kind, direction, quantity, unit_cost=None,
                    reference_type="", reference_id="", note="", actor=None, variant=None,
                    batch=None, serial=None):
```

Después de `variant = ensure_variant(...)`:

```python
    if serial is not None:
        ensure_company(serial, company, "serial")
        if serial.product_id != product.id or serial.warehouse_id != warehouse.id:
            raise ValidationError({"serial": "La serie no corresponde a este producto y bodega."})
        if direction == InventoryMovement.Direction.OUT and serial.status != StockSerial.Status.IN_STOCK:
            raise InsufficientStock(f"La serie {serial.serial} no está disponible.")
        quantity = Decimal("1")
    if batch is not None:
        ensure_company(batch, company, "batch")
        if (batch.product_id != product.id or batch.warehouse_id != warehouse.id
                or batch.variant_id != (variant.id if variant is not None else None)):
            raise ValidationError({"batch": "El lote no corresponde a este producto y bodega."})
    if direction == InventoryMovement.Direction.IN and product.track_batches and batch is None:
        raise NeedsBatch()
    if direction == InventoryMovement.Direction.OUT and product.track_batches and batch is None:
        raise ValidationError({"batch": "Selecciona el lote a consumir."})
    if direction == InventoryMovement.Direction.OUT and product.track_serials and serial is None:
        raise ValidationError({"serial": "Selecciona la serie a consumir."})
```

Dentro del `with transaction.atomic()`, después de `balance.save(...)` y antes de crear el movimiento:

```python
        if batch is not None:
            batch = StockBatch.objects.select_for_update().get(pk=batch.pk)
            if direction == InventoryMovement.Direction.IN:
                batch.quantity = batch.quantity + quantity
                batch.unit_cost = movement_cost
                batch.save(update_fields=["quantity", "unit_cost", "updated_at"])
            else:
                if batch.quantity < quantity:
                    raise InsufficientStock(f"El lote {batch.lot_code} no tiene cantidad suficiente.")
                batch.quantity = batch.quantity - quantity
                batch.save(update_fields=["quantity", "updated_at"])
```

Y al crear `InventoryMovement.objects.create(...)` agrega `batch=batch, serial=serial,`.

Nuevos servicios al final del bloque de movimientos (después de `create_manual_movement`):

```python
def record_intake(*, company, warehouse, product, variant=None, kind, quantity, unit_cost=None,
                  lot_code="", expires_on=None, serials=None, reference_type="", reference_id="",
                  note="", actor=None):
    """Entrada de stock: exige lote/vencimiento o una serie por unidad según el producto."""
    variant = ensure_variant(variant, product, company)
    quantity = _decimal(quantity)
    serials = _clean_serials(serials)
    batch = None
    if product.track_batches:
        if not lot_code or expires_on is None:
            raise NeedsBatch()
        batch = _lock_batch(
            company, warehouse, product, variant, lot_code.strip(), expires_on, unit_cost,
        )
    if product.track_serials:
        if quantity != quantity.to_integral_value():
            raise ValidationError({"quantity": "Los productos con series usan cantidades enteras."})
        expected = int(quantity)
        if len(serials) != expected:
            raise NeedsSerials(f"Registra una serie por unidad ({expected} en total).")
        if len(set(serials)) != len(serials):
            raise ValidationError({"serials": "No repitas números de serie en la misma entrada."})
        if StockSerial.objects.filter(company=company, serial__in=serials).exists():
            raise ValidationError({"serials": "Una o más series ya existen en la empresa."})
        movements = []
        for value in serials:
            serial = StockSerial.objects.create(
                company=company, warehouse=warehouse, product=product, variant=variant,
                batch=batch, serial=value,
            )
            movements.append(record_movement(
                company=company, warehouse=warehouse, product=product, variant=variant,
                batch=batch, serial=serial, kind=kind, direction=InventoryMovement.Direction.IN,
                quantity=Decimal("1"), unit_cost=unit_cost, reference_type=reference_type,
                reference_id=reference_id, note=note, actor=actor,
            ))
        return movements
    return [record_movement(
        company=company, warehouse=warehouse, product=product, variant=variant, batch=batch,
        kind=kind, direction=InventoryMovement.Direction.IN, quantity=quantity,
        unit_cost=unit_cost, reference_type=reference_type, reference_id=reference_id,
        note=note, actor=actor,
    )]


def record_consumption(*, company, warehouse, product, variant=None, kind, quantity, unit_cost=None,
                       batch=None, serials=None, serial_status=None, reference_type="",
                       reference_id="", note="", actor=None):
    """Salida de stock: FEFO por lote o una serie por unidad; nunca deja saldo negativo."""
    variant = ensure_variant(variant, product, company)
    quantity = _decimal(quantity)
    with transaction.atomic():
        if product.track_serials:
            serials = _clean_serials(serials)
            expected = int(quantity)
            if quantity != quantity.to_integral_value() or len(serials) != expected:
                raise NeedsSerials(f"Selecciona una serie por unidad ({expected} en total).")
            rows = list(StockSerial.objects.select_for_update().filter(
                company=company, warehouse=warehouse, serial__in=serials,
                status=StockSerial.Status.IN_STOCK,
            ))
            found = {row.serial for row in rows}
            missing = [value for value in serials if value not in found]
            if missing:
                raise InsufficientStock(
                    "Estas series no están disponibles: " + ", ".join(missing)
                )
            movements = []
            for row in rows:
                movements.append(record_movement(
                    company=company, warehouse=warehouse, product=product, variant=variant,
                    batch=row.batch, serial=row, kind=kind, direction=InventoryMovement.Direction.OUT,
                    quantity=Decimal("1"), unit_cost=unit_cost, reference_type=reference_type,
                    reference_id=reference_id, note=note, actor=actor,
                ))
                if serial_status is not None:
                    row.status = serial_status
                    row.save(update_fields=["status", "updated_at"])
            return movements
        if product.track_batches:
            if batch is not None:
                picks = [(batch, quantity)]
            else:
                picks = _fefo_batches(company, warehouse, product, variant, quantity)
            return [record_movement(
                company=company, warehouse=warehouse, product=product, variant=variant,
                batch=pick, kind=kind, direction=InventoryMovement.Direction.OUT,
                quantity=take, unit_cost=unit_cost, reference_type=reference_type,
                reference_id=reference_id, note=note, actor=actor,
            ) for pick, take in picks]
        return [record_movement(
            company=company, warehouse=warehouse, product=product, variant=variant,
            kind=kind, direction=InventoryMovement.Direction.OUT, quantity=quantity,
            unit_cost=unit_cost, reference_type=reference_type, reference_id=reference_id,
            note=note, actor=actor,
        )]
```

- [ ] **Step 4: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_batch_services -v 2`
Expected: PASS (10 pruebas). Si FEFO falla por orden, confirma el `order_by(F("expires_on").asc(nulls_last=True), ...)`.

---

### Task 5: Movimiento manual y recepción de compra con trazabilidad

**Files:**
- Modify: `backend/apps/inventory/services.py` (`create_manual_movement`, `receive_purchase_order`, `_normalize_purchase_lines`)
- Modify: `backend/apps/inventory/serializers.py` (`ManualMovementSerializer`, líneas de compra)
- Modify: `backend/apps/inventory/views.py` (`PurchaseOrderViewSet.receive`)
- Test: `backend/apps/inventory/tests/test_traceability_flows.py` (nuevo, casos manual + compra)

**Interfaces:**
- Consume: `record_intake`, `record_consumption`.
- Produce: `create_manual_movement(..., lot_code="", expires_on=None, serials=None)`.
- Produce: `receive_purchase_order(*, order, actor=None, serials_by_line=None)`.

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `backend/apps/inventory/tests/test_traceability_flows.py`:

```python
from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.inventory.models import (
    InventoryMovement, StockBatch, StockBalance, StockSerial, Warehouse,
)
from apps.inventory.services import (
    create_manual_movement, create_purchase_order, receive_purchase_order, submit_purchase_order,
)
from apps.inventory.tests.utils import InventoryScenarioMixin


class ManualMovementTraceabilityTest(InventoryScenarioMixin, TestCase):
    def test_salida_manual_por_lote_usa_fefo(self):
        self.product.track_batches = True
        self.product.save(update_fields=["track_batches"])
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("4"),
            lot_code="L-1", expires_on=date(2027, 5, 1),
        )
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.EXIT, quantity=Decimal("2"),
        )
        self.assertEqual(
            StockBatch.objects.get(company=self.company, lot_code="L-1").quantity, Decimal("2"),
        )


class PurchaseTraceabilityTest(InventoryScenarioMixin, TestCase):
    def test_recepcion_de_compra_registra_lote_y_series(self):
        self.product.track_batches = True
        self.product.track_serials = True
        self.product.save(update_fields=["track_batches", "track_serials"])
        order = create_purchase_order(
            company=self.company, supplier=self.supplier, warehouse=self.warehouse,
            lines=[{"product": self.product, "quantity": Decimal("2"), "unit_cost": Decimal("1000"),
                    "lot_code": "L-COMPRA", "expires_on": date(2027, 7, 31)}],
        )
        submit_purchase_order(order=order)
        line = order.lines.get()
        receive_purchase_order(order=order, serials_by_line={str(line.id): ["SN-A", "SN-B"]})
        self.assertEqual(
            StockSerial.objects.filter(company=self.company, batch__lot_code="L-COMPRA").count(), 2,
        )
        self.assertEqual(
            StockBatch.objects.get(company=self.company, lot_code="L-COMPRA").quantity, Decimal("2"),
        )
```

> `InventoryScenarioMixin` debe exponer `self.supplier`; si no, créalo: `Supplier.objects.create(company=self.company, name="Proveedor")`.

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_traceability_flows -v 2`
Expected: FAIL (`create_manual_movement()` no acepta `lot_code`).

- [ ] **Step 3: Implementar**

En `services.py`, `create_manual_movement` pasa a:

```python
def create_manual_movement(*, company, warehouse, product, kind, quantity, unit_cost=None,
                           note="", actor=None, variant=None, lot_code="", expires_on=None,
                           serials=None):
    if kind not in {InventoryMovement.Kind.ENTRY, InventoryMovement.Kind.EXIT}:
        raise ValidationError({"kind": "Solo se admiten ingresos o salidas manuales."})
    ensure_company(warehouse, company, "warehouse")
    ensure_company(product, company, "product")
    if not warehouse.active:
        raise ValidationError({"warehouse": "La bodega está inactiva."})
    if not product.active:
        raise ValidationError({"product": "El producto está inactivo."})
    with transaction.atomic():
        if kind == InventoryMovement.Kind.ENTRY:
            movements = record_intake(
                company=company, warehouse=warehouse, product=product, variant=variant,
                kind=kind, quantity=quantity, unit_cost=unit_cost, lot_code=lot_code,
                expires_on=expires_on, serials=serials, reference_type="manual", note=note,
                actor=actor,
            )
        else:
            movements = record_consumption(
                company=company, warehouse=warehouse, product=product, variant=variant,
                kind=kind, quantity=quantity, serials=serials,
                serial_status=StockSerial.Status.SCRAPPED, reference_type="manual", note=note,
                actor=actor,
            )
        movement = movements[0]
        record_event(
            company=company, actor=actor, action=f"inventory.{kind}", instance=movement,
            metadata={"warehouse_id": str(warehouse.id), "product_id": str(product.id),
                      "variant_id": str(variant.id) if variant else None,
                      "quantity": str(quantity), "movements": len(movements),
                      "lot_code": lot_code or None},
        )
    return movement
```

`_normalize_purchase_lines` agrega campos por línea:

```python
        normalized.append({
            "product": product, "variant": variant, "quantity": quantity, "unit_cost": unit_cost,
            "lot_code": str(raw.get("lot_code") or "").strip(),
            "expires_on": raw.get("expires_on"),
        })
```

`receive_purchase_order` firma y cuerpo del loop:

```python
def receive_purchase_order(*, order, actor=None, serials_by_line=None):
    ...
        for line in lines:
            record_intake(
                company=current.company, warehouse=current.warehouse, product=line.product,
                variant=line.variant, kind=InventoryMovement.Kind.PURCHASE_RECEIPT,
                quantity=line.quantity, unit_cost=line.unit_cost, lot_code=line.lot_code,
                expires_on=line.expires_on,
                serials=(serials_by_line or {}).get(str(line.id)),
                reference_type="purchase_order", reference_id=current.id,
                note=f"Recepción {current.number}", actor=actor,
            )
            if line.variant_id is None and line.product.cost != line.unit_cost:
                line.product.cost = line.unit_cost
                line.product.save(update_fields=["cost", "updated_at"])
```

`ManualMovementSerializer` agrega:

```python
    lot_code = serializers.CharField(required=False, allow_blank=True, max_length=64)
    expires_on = serializers.DateField(required=False, allow_null=True)
    serials = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, allow_empty=True,
    )
```

`PurchaseLineInputSerializer` agrega las mismas dos de lote:

```python
    lot_code = serializers.CharField(required=False, allow_blank=True, max_length=64)
    expires_on = serializers.DateField(required=False, allow_null=True)
```

En `PurchaseOrderViewSet.receive` (`views.py`), pasa `serials_by_line=request.data.get("serials") or {}` a `receive_purchase_order`.

- [ ] **Step 4: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_traceability_flows -v 2`
Expected: PASS.

---

### Task 6: Traspasos y conteos por lote/serie

**Files:**
- Modify: `backend/apps/inventory/services.py` (`_normalize_transfer_lines`, `dispatch_transfer`, `complete_transfer`, `cancel_transfer`, `_normalize_stocktake_lines`, `complete_stocktake`)
- Modify: `backend/apps/inventory/serializers.py` (líneas de traspaso y conteo, serializers de salida)
- Test: `backend/apps/inventory/tests/test_traceability_flows.py` (agregar clases)

**Interfaces:**
- Consume: `record_intake`, `record_consumption`, `StockBatch`, `StockSerial`.
- Produce: `TransferLine.serials` en entrada/salida; `StocktakeLine.batch/serials` en entrada/salida.

- [ ] **Step 1: Escribir las pruebas que fallan**

Agrega a `test_traceability_flows.py`:

```python
from apps.inventory.services import (
    complete_stocktake, complete_transfer, create_stocktake, create_transfer, dispatch_transfer,
)
from apps.inventory.models import StocktakeLine, TransferLine


class TransferTraceabilityTest(InventoryScenarioMixin, TestCase):
    def test_traspaso_de_lote_mueve_el_mismo_lote(self):
        self.product.track_batches = True
        self.product.save(update_fields=["track_batches"])
        destino = Warehouse.objects.create(company=self.company, name="Norte", code="NOR")
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("3"),
            lot_code="L-TR", expires_on=date(2027, 9, 30),
        )
        transfer = create_transfer(
            company=self.company, from_warehouse=self.warehouse, to_warehouse=destino,
            lines=[{"product": self.product, "quantity": Decimal("2")}],
        )
        dispatch_transfer(transfer=transfer)
        complete_transfer(transfer=transfer)
        self.assertEqual(
            StockBatch.objects.get(company=self.company, warehouse=destino, lot_code="L-TR").quantity,
            Decimal("2"),
        )
        self.assertEqual(
            StockBatch.objects.get(company=self.company, warehouse=self.warehouse, lot_code="L-TR").quantity,
            Decimal("1"),
        )

    def test_traspaso_de_serie_cambia_bodega(self):
        self.product.track_serials = True
        self.product.save(update_fields=["track_serials"])
        destino = Warehouse.objects.create(company=self.company, name="Norte", code="NOR-2")
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("1"), serials=["SN-TR"],
        )
        transfer = create_transfer(
            company=self.company, from_warehouse=self.warehouse, to_warehouse=destino,
            lines=[{"product": self.product, "quantity": Decimal("1"), "serials": ["SN-TR"]}],
        )
        dispatch_transfer(transfer=transfer)
        complete_transfer(transfer=transfer)
        self.assertEqual(
            StockSerial.objects.get(company=self.company, serial="SN-TR").warehouse_id, destino.id,
        )


class StocktakeTraceabilityTest(InventoryScenarioMixin, TestCase):
    def test_conteo_ajusta_el_lote_indicado(self):
        self.product.track_batches = True
        self.product.save(update_fields=["track_batches"])
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("5"),
            lot_code="L-CT", expires_on=date(2027, 12, 31),
        )
        batch = StockBatch.objects.get(company=self.company, lot_code="L-CT")
        stocktake = create_stocktake(
            company=self.company, warehouse=self.warehouse,
            lines=[{"product": self.product, "batch": batch, "counted_quantity": Decimal("4")}],
        )
        complete_stocktake(stocktake=stocktake)
        batch.refresh_from_db()
        self.assertEqual(batch.quantity, Decimal("4"))

    def test_conteo_marca_series_ausentes_como_baja(self):
        self.product.track_serials = True
        self.product.save(update_fields=["track_serials"])
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            kind=InventoryMovement.Kind.ENTRY, quantity=Decimal("2"), serials=["SN-CT-1", "SN-CT-2"],
        )
        stocktake = create_stocktake(
            company=self.company, warehouse=self.warehouse,
            lines=[{"product": self.product, "serials": ["SN-CT-1"]}],
        )
        complete_stocktake(stocktake=stocktake)
        self.assertEqual(
            StockSerial.objects.get(company=self.company, serial="SN-CT-2").status,
            StockSerial.Status.SCRAPPED,
        )
```

> Nota: `create_stocktake` recibe `counted_quantity` para productos sin serie; para series se usa `serials` y se deriva la cantidad observada. En el test de series, el `difference` esperado es -1.

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_traceability_flows -v 2`
Expected: FAIL (los servicios ignoran lote/series).

- [ ] **Step 3: Implementar traspasos**

`_normalize_transfer_lines` agrega al dict:

```python
        "serials": [str(s).strip() for s in (raw.get("serials") or []) if str(s).strip()],
```

`dispatch_transfer` reemplaza el loop por:

```python
        for line in lines:
            movements = record_consumption(
                company=current.company, warehouse=current.from_warehouse, product=line.product,
                variant=line.variant, kind=InventoryMovement.Kind.TRANSFER_OUT,
                quantity=line.quantity, serials=line.serials or None,
                reference_type="transfer", reference_id=current.id,
                note=f"Despacho {current.number}", actor=actor,
            )
            line.unit_cost = movements[0].unit_cost
            line.save(update_fields=["unit_cost", "updated_at"])
```

`complete_transfer` reemplaza el loop por:

```python
        salidas = list(InventoryMovement.objects.select_for_update().filter(
            company=current.company, kind=InventoryMovement.Kind.TRANSFER_OUT,
            reference_type="transfer", reference_id=str(current.id),
        ).select_related("batch", "serial", "product", "variant"))
        for movement in salidas:
            if movement.serial_id is not None:
                serial = movement.serial
                serial.warehouse = current.to_warehouse
                serial.save(update_fields=["warehouse", "updated_at"])
                record_movement(
                    company=current.company, warehouse=current.to_warehouse,
                    product=movement.product, variant=movement.variant, serial=serial,
                    kind=InventoryMovement.Kind.TRANSFER_IN,
                    direction=InventoryMovement.Direction.IN, quantity=Decimal("1"),
                    unit_cost=movement.unit_cost, reference_type="transfer",
                    reference_id=current.id, note=f"Recepción {current.number}", actor=actor,
                )
            elif movement.batch_id is not None:
                batch = movement.batch
                record_intake(
                    company=current.company, warehouse=current.to_warehouse,
                    product=movement.product, variant=movement.variant,
                    kind=InventoryMovement.Kind.TRANSFER_IN, quantity=movement.quantity,
                    unit_cost=movement.unit_cost, lot_code=batch.lot_code,
                    expires_on=batch.expires_on, reference_type="transfer",
                    reference_id=current.id, note=f"Recepción {current.number}", actor=actor,
                )
            else:
                record_movement(
                    company=current.company, warehouse=current.to_warehouse,
                    product=movement.product, variant=movement.variant,
                    kind=InventoryMovement.Kind.TRANSFER_IN,
                    direction=InventoryMovement.Direction.IN, quantity=movement.quantity,
                    unit_cost=movement.unit_cost, reference_type="transfer",
                    reference_id=current.id, note=f"Recepción {current.number}", actor=actor,
                )
```

`cancel_transfer` (rama `IN_TRANSIT`) reemplaza el loop por:

```python
            salidas = list(InventoryMovement.objects.select_for_update().filter(
                company=current.company, kind=InventoryMovement.Kind.TRANSFER_OUT,
                reference_type="transfer", reference_id=str(current.id),
            ).select_related("batch", "serial", "product", "variant"))
            for movement in salidas:
                if movement.serial_id is not None:
                    record_movement(
                        company=current.company, warehouse=current.from_warehouse,
                        product=movement.product, variant=movement.variant,
                        serial=movement.serial, kind=InventoryMovement.Kind.TRANSFER_IN,
                        direction=InventoryMovement.Direction.IN, quantity=Decimal("1"),
                        unit_cost=movement.unit_cost, reference_type="transfer",
                        reference_id=current.id,
                        note=f"Devolución por cancelación {current.number}", actor=actor,
                    )
                elif movement.batch_id is not None:
                    batch = movement.batch
                    record_intake(
                        company=current.company, warehouse=current.from_warehouse,
                        product=movement.product, variant=movement.variant,
                        kind=InventoryMovement.Kind.TRANSFER_IN, quantity=movement.quantity,
                        unit_cost=movement.unit_cost, lot_code=batch.lot_code,
                        expires_on=batch.expires_on, reference_type="transfer",
                        reference_id=current.id,
                        note=f"Devolución por cancelación {current.number}", actor=actor,
                    )
                else:
                    record_movement(
                        company=current.company, warehouse=current.from_warehouse,
                        product=movement.product, variant=movement.variant,
                        kind=InventoryMovement.Kind.TRANSFER_IN,
                        direction=InventoryMovement.Direction.IN, quantity=movement.quantity,
                        unit_cost=movement.unit_cost, reference_type="transfer",
                        reference_id=current.id,
                        note=f"Devolución por cancelación {current.number}", actor=actor,
                    )
```

- [ ] **Step 4: Implementar conteos**

`_normalize_stocktake_lines`:

```python
    for raw in lines:
        product = ensure_company(raw["product"], company, "product")
        if product.kind != Product.Kind.STOCK:
            raise ValidationError({"lines": f"El objeto {product.sku} no maneja stock."})
        variant = ensure_variant(raw.get("variant"), product, company)
        batch = raw.get("batch")
        serials = [str(s).strip() for s in (raw.get("serials") or []) if str(s).strip()]
        if product.track_batches:
            if batch is None or batch.company_id != company.id or batch.product_id != product.id:
                raise ValidationError({"lines": f"Indica el lote del producto {product.sku}."})
        elif batch is not None:
            raise ValidationError({"lines": f"El producto {product.sku} no usa lotes."})
        if product.track_serials:
            counted = Decimal(len(serials))
        else:
            counted = _decimal(raw.get("counted_quantity", 0))
        if counted < 0:
            raise ValidationError({"lines": "Las cantidades contadas no pueden ser negativas."})
        key = (product.pk, variant.pk if variant is not None else None,
               batch.pk if batch is not None else None)
        if key in seen:
            raise ValidationError({"lines": "No repitas productos, variantes o lotes en las líneas."})
        seen.add(key)
        normalized.append({
            "product": product, "variant": variant, "batch": batch, "serials": serials,
            "counted_quantity": counted,
        })
```

`complete_stocktake` reemplaza el loop de líneas por:

```python
        for line in lines:
            if line.product.track_serials:
                actuales = list(StockSerial.objects.select_for_update().filter(
                    company=current.company, warehouse=current.warehouse, product=line.product,
                    variant=line.variant, status=StockSerial.Status.IN_STOCK,
                ))
                observadas = {s for s in (line.serials or []) if s}
                ausentes = [row for row in actuales if row.serial not in observadas]
                for row in ausentes:
                    record_movement(
                        company=current.company, warehouse=current.warehouse,
                        product=line.product, variant=line.variant, serial=row,
                        kind=InventoryMovement.Kind.STOCKTAKE,
                        direction=InventoryMovement.Direction.OUT, quantity=Decimal("1"),
                        unit_cost=Decimal("0"), reference_type="stocktake",
                        reference_id=current.id, note=f"Conteo {current.number}", actor=actor,
                    )
                    row.status = StockSerial.Status.SCRAPPED
                    row.save(update_fields=["status", "updated_at"])
                line.expected_quantity = Decimal(len(actuales))
                line.counted_quantity = Decimal(len(observadas))
                line.difference = line.counted_quantity - line.expected_quantity
                line.save(update_fields=["expected_quantity", "counted_quantity", "difference", "updated_at"])
                adjustments += 1 if line.difference != 0 else 0
                continue
            if line.product.track_batches:
                batch = StockBatch.objects.select_for_update().get(pk=line.batch_id)
                expected = batch.quantity
                difference = line.counted_quantity - expected
                line.expected_quantity = expected
                line.difference = difference
                line.save(update_fields=["expected_quantity", "difference", "updated_at"])
                if difference == 0:
                    continue
                adjustments += 1
                record_movement(
                    company=current.company, warehouse=current.warehouse, product=line.product,
                    variant=line.variant, batch=batch,
                    kind=InventoryMovement.Kind.STOCKTAKE,
                    direction=(InventoryMovement.Direction.IN if difference > 0
                               else InventoryMovement.Direction.OUT),
                    quantity=abs(difference), unit_cost=batch.unit_cost,
                    reference_type="stocktake", reference_id=current.id,
                    note=f"Conteo {current.number}", actor=actor,
                )
                continue
            ...  # rama existente sin lote
```

- [ ] **Step 5: Serializers**

`TransferLineInputSerializer` agrega:

```python
    serials = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, allow_empty=True,
    )
```

`StocktakeLineInputSerializer` agrega:

```python
    batch = serializers.PrimaryKeyRelatedField(
        queryset=StockBatch.objects.all(), required=False, allow_null=True,
    )
    serials = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, allow_empty=True,
    )
```

En los serializers de salida `TransferLineSerializer` y `StocktakeLineSerializer` agrega campos `batch`/`serials` (UUID y lista) y sus nombres en `fields`. En `StocktakeLineSerializer` agrega además `batch_lot = serializers.CharField(source="batch.lot_code", read_only=True, allow_null=True)`.

- [ ] **Step 6: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_traceability_flows -v 2`
Expected: PASS.

---

### Task 7: Ventas por lote y serie, anulación restaura

**Files:**
- Modify: `backend/apps/sales/services.py`
- Test: `backend/apps/sales/tests/test_sale_traceability.py` (agregar clases)

**Interfaces:**
- Consume: `record_consumption`, `StockSerial`, `NeedsSerials` desde `apps.inventory.services`.
- Produce: líneas de venta con `batch`/`serials`; `complete_sale` consume FEFO/series; `cancel_sale` restaura lote y serie.

- [ ] **Step 1: Escribir las pruebas que fallan**

Agrega a `test_sale_traceability.py`:

```python
from datetime import date
from decimal import Decimal

from apps.inventory.models import InventoryMovement, StockBatch, StockSerial
from apps.inventory.services import create_manual_movement
from apps.inventory.tests.utils import InventoryScenarioMixin
from apps.sales.services import cancel_sale, complete_sale, create_sale


class SaleTraceabilityTest(InventoryScenarioMixin, TestCase):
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
        )
        complete_sale(sale=sale, payments=[])
        serial = StockSerial.objects.get(company=self.company, serial="SN-V")
        self.assertEqual(serial.status, StockSerial.Status.SOLD)
        self.assertIsNotNone(serial.sale_line_id)
        cancel_sale(sale=sale, reason="prueba")
        serial.refresh_from_db()
        self.assertEqual(serial.status, StockSerial.Status.IN_STOCK)
        self.assertIsNone(serial.sale_line_id)
```

> Si `InventoryScenarioMixin` no expone `self.branch`, crea una `Branch` con la empresa. `create_sale` existente requiere `branch` activa.

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.sales.tests.test_sale_traceability -v 2`
Expected: FAIL (la venta ignora series; el lote no se restaura).

- [ ] **Step 3: Implementar líneas**

En `_normalize_sale_lines`, dentro de la rama de producto, después de `variant = ensure_variant(...)`:

```python
            serials = [str(s).strip() for s in (raw.get("serials") or []) if str(s).strip()]
            batch = raw.get("batch")
            if product.track_serials:
                if quantity != quantity.to_integral_value() or len(serials) != int(quantity):
                    raise NeedsSerials(f"Selecciona una serie por unidad de {product.sku}.")
            elif serials:
                raise ValidationError({"lines": f"El producto {product.sku} no usa series."})
            if product.track_batches and batch is not None:
                _ensure_company(batch, company, "batch")
                if batch.product_id != product.id:
                    raise ValidationError({"lines": f"El lote no pertenece a {product.sku}."})
            elif not product.track_batches and batch is not None:
                raise ValidationError({"lines": f"El producto {product.sku} no usa lotes."})
```

Y en el `entry` de la misma rama agrega `"batch": batch, "serials": serials,`. Cambia la clave de deduplicación a:

```python
                key = ("variant", variant.pk, tuple(sorted(serials)))
```
o
```python
                key = ("product", product.pk, tuple(sorted(serials)))
```

Importa en `apps/sales/services.py`:

```python
from apps.inventory.services import ensure_variant, record_consumption, record_movement
from apps.inventory.services import NeedsSerials
from apps.inventory.models import InventoryMovement, StockSerial
```

- [ ] **Step 4: Implementar `complete_sale`**

Reemplaza el loop `for line in product_lines:` por:

```python
            for line in product_lines:
                if line.product.track_serials:
                    record_consumption(
                        company=current.company, warehouse=current.warehouse,
                        product=line.product, variant=line.variant,
                        kind=InventoryMovement.Kind.SALE, quantity=line.quantity,
                        serials=line.serials or None,
                        serial_status=StockSerial.Status.SOLD,
                        reference_type="sale", reference_id=current.id,
                        note=f"Venta {current.number}", actor=actor,
                    )
                    StockSerial.objects.filter(
                        company=current.company, serial__in=line.serials or [],
                    ).update(sale_line=line)
                elif line.product.track_batches:
                    movements = record_consumption(
                        company=current.company, warehouse=current.warehouse,
                        product=line.product, variant=line.variant, batch=line.batch,
                        kind=InventoryMovement.Kind.SALE, quantity=line.quantity,
                        reference_type="sale", reference_id=current.id,
                        note=f"Venta {current.number}", actor=actor,
                    )
                    line.unit_cost = movements[0].unit_cost
                else:
                    movement = record_movement(
                        company=current.company, warehouse=current.warehouse,
                        product=line.product, variant=line.variant,
                        kind=InventoryMovement.Kind.SALE,
                        direction=InventoryMovement.Direction.OUT, quantity=line.quantity,
                        reference_type="sale", reference_id=current.id,
                        note=f"Venta {current.number}", actor=actor,
                    )
                    line.unit_cost = movement.unit_cost
                line.save(update_fields=["unit_cost", "updated_at"])
```

- [ ] **Step 5: Implementar `cancel_sale`**

Reemplaza el loop `for line in product_lines:` (rama COMPLETED) por:

```python
            salidas = list(InventoryMovement.objects.select_for_update().filter(
                company=current.company, kind=InventoryMovement.Kind.SALE,
                reference_type="sale", reference_id=str(current.id),
            ).select_related("batch", "serial", "product", "variant"))
            for movement in salidas:
                serial = movement.serial
                if serial is not None:
                    serial.status = StockSerial.Status.IN_STOCK
                    serial.sale_line = None
                    serial.save(update_fields=["status", "sale_line", "updated_at"])
                record_movement(
                    company=current.company, warehouse=current.warehouse,
                    product=movement.product, variant=movement.variant,
                    batch=movement.batch, serial=serial,
                    kind=InventoryMovement.Kind.SALE_CANCEL,
                    direction=InventoryMovement.Direction.IN, quantity=movement.quantity,
                    unit_cost=movement.unit_cost, reference_type="sale",
                    reference_id=current.id, note=f"Anulación {current.number}", actor=actor,
                )
```

> El guard existente de caja cerrada y la validación de `warehouse` se mantienen antes del loop.

- [ ] **Step 6: Serializers de venta**

En el serializer de línea de salida de ventas agrega `batch` (UUID) y `serials`; en el serializer de entrada, `batch = PrimaryKeyRelatedField(queryset=StockBatch.objects.all(), required=False, allow_null=True)` y `serials = ListField(child=CharField(max_length=120), required=False, allow_empty=True)`.

- [ ] **Step 7: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.sales.tests.test_sale_traceability -v 2`
Expected: PASS (incluye las clases de Tasks 1–3).

---

### Task 8: API de lotes y series

**Files:**
- Modify: `backend/apps/inventory/serializers.py` (`StockBatchSerializer`, `StockSerialSerializer`)
- Modify: `backend/apps/inventory/views.py` (acciones `batches`/`serials` en `ProductViewSet`; `StockBatchViewSet`, `StockSerialViewSet`)
- Modify: `backend/config/urls.py`
- Test: `backend/apps/inventory/tests/test_traceability_api.py` (nuevo)

**Interfaces:**
- Produce: `GET /api/v1/inventory/products/{id}/batches/`, `GET /api/v1/inventory/products/{id}/serials/`.
- Produce: `GET /api/v1/inventory/batches/?expiring=30|expired=true|warehouse=&product=&q=`.
- Produce: `GET /api/v1/inventory/serials/?q=&status=&warehouse=&product=` (máx. 50 resultados con `q`).
- Errores `needs_batch`/`needs_serials` con HTTP 409 desde movimientos.

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `backend/apps/inventory/tests/test_traceability_api.py` (usa el patrón de `test_variant_catalog_api.py` para autenticación y tenant):

```python
from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.inventory.models import InventoryMovement, StockBatch, StockSerial
from apps.inventory.services import create_manual_movement
from apps.inventory.tests.utils import InventoryScenarioMixin


class BatchApiTest(InventoryScenarioMixin, TestCase):
    def test_lista_lotes_por_vencer_y_vencidos(self):
        vence = date.today() + timedelta(days=10)
        vencido = date.today() - timedelta(days=1)
        StockBatch.objects.create(
            company=self.company, warehouse=self.warehouse, product=self.product,
            lot_code="L-PRONTO", expires_on=vence, quantity=Decimal("2"),
        )
        StockBatch.objects.create(
            company=self.company, warehouse=self.warehouse, product=self.product,
            lot_code="L-VENCIDO", expires_on=vencido, quantity=Decimal("1"),
        )
        self.authenticate()
        response = self.client.get(reverse("inventory-batch-list"), {"expiring": 30})
        lotes = {row["lot_code"] for row in response.json()}
        self.assertEqual(lotes, {"L-PRONTO"})
        response = self.client.get(reverse("inventory-batch-list"), {"expired": "true"})
        self.assertEqual({row["lot_code"] for row in response.json()}, {"L-VENCIDO"})

    def test_movimiento_con_lote_sin_vencimiento_responde_needs_batch(self):
        self.product.track_batches = True
        self.product.save(update_fields=["track_batches"])
        self.authenticate()
        response = self.client.post(
            reverse("inventory-movement-list"),
            {"warehouse": str(self.warehouse.id), "product": str(self.product.id),
             "kind": "entry", "quantity": "2"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"]["code"], "needs_batch")
```

> `InventoryScenarioMixin` debe exponer `self.authenticate()`; si no existe, replica el helper de `test_variant_catalog_api.py` (login HTTP + `X-Tenant-Context`). Si el router no permite nombres, usa las rutas absolutas `/api/v1/inventory/batches/`.

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_traceability_api -v 2`
Expected: FAIL (404 en rutas).

- [ ] **Step 3: Implementar serializers**

```python
class StockBatchSerializer(serializers.ModelSerializer):
    warehouse = serializers.UUIDField(source="warehouse_id", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    product = serializers.UUIDField(source="product_id", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    variant = serializers.UUIDField(source="variant_id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True, allow_null=True)
    expiry_status = serializers.SerializerMethodField()

    class Meta:
        model = StockBatch
        fields = ["id", "warehouse", "warehouse_name", "product", "product_name", "product_sku",
                  "variant", "variant_name", "lot_code", "expires_on", "quantity", "unit_cost",
                  "active", "expiry_status", "created_at", "updated_at"]
        read_only_fields = fields

    def get_expiry_status(self, obj):
        if obj.expires_on is None:
            return "ok"
        today = timezone.localdate()
        if obj.expires_on < today:
            return "expired"
        if obj.expires_on <= today + timedelta(days=30):
            return "expiring"
        return "ok"
```

```python
class StockSerialSerializer(serializers.ModelSerializer):
    warehouse = serializers.UUIDField(source="warehouse_id", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    product = serializers.UUIDField(source="product_id", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    variant = serializers.UUIDField(source="variant_id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True, allow_null=True)
    batch = serializers.UUIDField(source="batch_id", read_only=True, allow_null=True)
    lot_code = serializers.CharField(source="batch.lot_code", read_only=True, allow_null=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    sale = serializers.UUIDField(source="sale_line.sale_id", read_only=True, allow_null=True)
    sale_number = serializers.CharField(source="sale_line.sale.number", read_only=True, allow_null=True)

    class Meta:
        model = StockSerial
        fields = ["id", "warehouse", "warehouse_name", "product", "product_name", "product_sku",
                  "variant", "variant_name", "batch", "lot_code", "serial", "status",
                  "status_display", "sale", "sale_number", "created_at", "updated_at"]
        read_only_fields = fields
```

Agrega `from datetime import timedelta` y `from django.utils import timezone` a los imports del archivo.

- [ ] **Step 4: Implementar viewsets y acciones**

En `views.py` importa `StockBatch`, `StockSerial` y los serializers nuevos. Añade:

```python
class StockBatchViewSet(TenantModelViewSet):
    serializer_class = StockBatchSerializer
    permission_map = {"list": "inventory.read", "retrieve": "inventory.read"}

    def queryset_for_tenant(self, tenant):
        return StockBatch.objects.filter(company=tenant).select_related(
            "warehouse", "product", "variant",
        )

    def filter_queryset(self, queryset):
        query = self.request.query_params
        if query.get("product"):
            queryset = queryset.filter(product_id=query["product"])
        if query.get("warehouse"):
            queryset = queryset.filter(warehouse_id=query["warehouse"])
        if query.get("q"):
            queryset = queryset.filter(lot_code__icontains=query["q"])
        if query.get("expired") == "true":
            queryset = queryset.filter(expires_on__lt=timezone.localdate())
        if query.get("expiring"):
            try:
                days = max(int(query["expiring"]), 0)
            except ValueError:
                days = 30
            today = timezone.localdate()
            queryset = queryset.filter(
                expires_on__gte=today, expires_on__lte=today + timedelta(days=days),
            )
        if query.get("positive") == "true":
            queryset = queryset.filter(quantity__gt=0)
        return queryset.order_by("expires_on", "lot_code")
```

```python
class StockSerialViewSet(TenantModelViewSet):
    serializer_class = StockSerialSerializer
    permission_map = {"list": "inventory.read", "retrieve": "inventory.read"}

    def queryset_for_tenant(self, tenant):
        return StockSerial.objects.filter(company=tenant).select_related(
            "warehouse", "product", "variant", "batch", "sale_line__sale",
        )

    def filter_queryset(self, queryset):
        query = self.request.query_params
        if query.get("q"):
            queryset = queryset.filter(serial__icontains=query["q"])[:50]
        if query.get("status"):
            queryset = queryset.filter(status=query["status"])
        if query.get("warehouse"):
            queryset = queryset.filter(warehouse_id=query["warehouse"])
        if query.get("product"):
            queryset = queryset.filter(product_id=query["product"])
        return queryset.order_by("serial")
```

En `ProductViewSet` agrega dos acciones copiando el patrón de `variants`:

```python
    @action(detail=True, methods=["get"])
    def batches(self, request, pk=None):
        product = self.get_object()
        queryset = StockBatch.objects.filter(
            company=request.tenant, product=product,
        ).select_related("warehouse", "variant")
        warehouse_id = request.query_params.get("warehouse")
        if warehouse_id:
            queryset = queryset.filter(warehouse_id=warehouse_id)
        return Response(StockBatchSerializer(queryset, many=True).data)

    @action(detail=True, methods=["get"])
    def serials(self, request, pk=None):
        product = self.get_object()
        queryset = StockSerial.objects.filter(
            company=request.tenant, product=product,
        ).select_related("warehouse", "variant", "batch", "sale_line__sale")
        return Response(StockSerialSerializer(queryset, many=True).data)
```

En `config/urls.py`:

```python
inventory_router.register("batches", StockBatchViewSet, basename="inventory-batch")
inventory_router.register("serials", StockSerialViewSet, basename="inventory-serial")
```

y agrega los imports.

- [ ] **Step 5: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_traceability_api -v 2`
Expected: PASS. Verifica además que `needs_batch` viaja como `{"detail": {"detail": "...", "code": "needs_batch"}}` según `_error_payload`; ajusta la aserción al formato real que devuelva el exception handler si difiere.

---

### Task 9: Sync móvil y operaciones con lote/serie

**Files:**
- Modify: `backend/apps/mobile/sync.py`
- Modify: `backend/apps/mobile/operations.py`
- Test: `backend/apps/mobile/tests/test_traceability_sync.py` (nuevo)

**Interfaces:**
- Produce: recursos sync `batches` y `serials`.
- Produce: operación `inventory.movement` acepta `lot_code`, `expires_on`, `serials`.

- [ ] **Step 1: Escribir la prueba que falla**

```python
from decimal import Decimal

from django.test import TestCase

from apps.inventory.models import InventoryMovement
from apps.mobile.sync import SYNC_REGISTRY


class TraceabilitySyncRegistryTest(TestCase):
    def test_registra_lotes_y_series(self):
        self.assertIn("batches", SYNC_REGISTRY)
        self.assertIn("serials", SYNC_REGISTRY)
        self.assertEqual(SYNC_REGISTRY["serials"].permissions, ("inventory.read",))
```

Y una prueba de operación: construye el payload igual que `apps/mobile/tests/test_operations.py` con `type="inventory.movement"`, `payload={"warehouse": ..., "product": ..., "kind": "entry", "quantity": "2", "lot_code": "L-1", "expires_on": "2027-01-31"}`, producto con `track_batches=True`, y verifica que se crea `StockBatch` con cantidad 2.

- [ ] **Step 2: Correrla y ver que falla**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.mobile.tests.test_traceability_sync -v 2`
Expected: FAIL (`KeyError: 'batches'`).

- [ ] **Step 3: Implementar**

En `sync.py` importa `StockBatch`, `StockSerial` y sus serializers y agrega al `SYNC_REGISTRY`:

```python
    "batches": SyncResource(
        StockBatch, StockBatchSerializer, ("inventory.read",), feature="inventory",
        select_related=("warehouse", "product", "variant"),
    ),
    "serials": SyncResource(
        StockSerial, StockSerialSerializer, ("inventory.read",), feature="inventory",
        select_related=("warehouse", "product", "variant", "batch", "sale_line__sale"),
    ),
```

En `operations.py` `_inventory_movement` pasa los campos nuevos:

```python
    movement = create_manual_movement(
        company=company, warehouse=warehouse, product=data["product"],
        variant=data.get("variant"),
        kind=data["kind"], quantity=data["quantity"],
        unit_cost=data.get("unit_cost"), note=data.get("note", ""), actor=user,
        lot_code=data.get("lot_code", ""), expires_on=data.get("expires_on"),
        serials=data.get("serials"),
    )
```

- [ ] **Step 4: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.mobile.tests.test_traceability_sync -v 2`
Expected: PASS.

---

### Task 10: Admin, suite completa y checkpoint backend

**Files:**
- Modify: `backend/apps/inventory/admin.py`
- Test: suite completa

- [ ] **Step 1: Registrar modelos en admin**

```python
@admin.register(StockBatch)
class StockBatchAdmin(admin.ModelAdmin):
    list_display = ("lot_code", "product", "warehouse", "expires_on", "quantity", "active")
    list_filter = ("active", "warehouse")
    search_fields = ("lot_code", "product__name", "product__sku")


@admin.register(StockSerial)
class StockSerialAdmin(admin.ModelAdmin):
    list_display = ("serial", "product", "warehouse", "status")
    list_filter = ("status", "warehouse")
    search_fields = ("serial", "product__name", "product__sku")
```

- [ ] **Step 2: Correr migraciones pendientes y suite completa**

Run: `cd backend && DJANGO_TESTING=true python manage.py makemigrations --check --dry-run`
Expected: `No changes detected`.

Run: `cd backend && DJANGO_TESTING=true python manage.py test -v 1`
Expected: toda la suite en verde. Si falla una prueba previa por firma de `record_movement` o `receive_purchase_order`, ajusta los callers existentes sin cambiar su comportamiento para productos no trazables.

- [ ] **Step 3: Aplicar migraciones a la base local**

Run: `cd backend && python manage.py migrate`
Expected: aplica `sales.0003`, `inventory.0006`, `sales.0004`.

- [ ] **Step 4: Checkpoint**

Resume a Carlos: modelos, servicios, ventas, API, sync y pruebas backend; suites en verde; sin commit. Espera su OK antes de la Fase 2.

---

# Fase 2 — Web

### Task 11: Tipos, llamadas y query keys

**Files:**
- Modify: `web/src/api/inventory.ts`
- Modify: `web/src/api/queryKeys.ts`

**Interfaces:**
- Produce: `StockBatch`, `StockSerial`, `BatchListParams`, `SerialListParams`; `listBatches`, `listSerials` en `inventoryApi` y `createInventoryApi`.
- Produce: `queryKeys.inventoryBatches(companyId, params)`, `queryKeys.inventorySerials(companyId, params)`.

- [ ] **Step 1: Agregar tipos y llamadas**

```ts
export type BatchExpiryStatus = 'ok' | 'expiring' | 'expired';

export type StockBatch = {
  id: UUID;
  warehouse: UUID;
  warehouse_name: string;
  product: UUID;
  product_name: string;
  product_sku: string;
  variant: UUID | null;
  variant_name: string | null;
  lot_code: string;
  expires_on: string | null;
  quantity: string;
  unit_cost: string;
  active: boolean;
  expiry_status: BatchExpiryStatus;
  created_at: string;
  updated_at: string;
};

export type StockSerial = {
  id: UUID;
  warehouse: UUID;
  warehouse_name: string;
  product: UUID;
  product_name: string;
  product_sku: string;
  variant: UUID | null;
  variant_name: string | null;
  batch: UUID | null;
  lot_code: string | null;
  serial: string;
  status: 'in_stock' | 'sold' | 'returned' | 'scrapped';
  status_display: string;
  sale: UUID | null;
  sale_number: string | null;
  created_at: string;
  updated_at: string;
};

export type BatchListParams = {
  product?: UUID;
  warehouse?: UUID;
  q?: string;
  expiring?: number;
  expired?: boolean;
  positive?: boolean;
  page?: number;
};

export type SerialListParams = {
  q?: string;
  status?: StockSerial['status'];
  warehouse?: UUID;
  product?: UUID;
  page?: number;
};
```

En `inventoryApi`:

```ts
  listBatches: (client: ApiClient, params: BatchListParams = {}) =>
    client.get<Paginated<StockBatch>>('/api/v1/inventory/batches/', { ...params }),
  listSerials: (client: ApiClient, params: SerialListParams = {}) =>
    client.get<Paginated<StockSerial>>('/api/v1/inventory/serials/', { ...params }),
```

y en `createInventoryApi` los métodos con `client` fijo.

- [ ] **Step 2: Query keys**

```ts
  inventoryBatches: (companyId: UUID, params: BatchListParams) =>
    list('inventory-batches', companyId, params),
  inventorySerials: (companyId: UUID, params: SerialListParams) =>
    list('inventory-serials', companyId, params),
```

- [ ] **Step 3: Verificar tipos**

Run: `cd web && npx tsc --noEmit`
Expected: sin errores.

---

### Task 12: Pestaña Lotes con vencimientos y búsqueda de series

**Files:**
- Create: `web/src/features/inventory/InventoryBatchesTab.tsx`
- Create: `web/src/features/inventory/InventoryBatchesTab.test.tsx`

**Interfaces:**
- Consume: `inventoryApi.listBatches/listSerials`, `queryKeys.inventoryBatches/inventorySerials`, `useAuth().bootstrap.company.id`.
- Produce: `export function InventoryBatchesTab()`.

- [ ] **Step 1: Escribir la prueba que falla**

```tsx
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue, makeBootstrap } from '../../test/factories';
import { server } from '../../test/server';
import { InventoryBatchesTab } from './InventoryBatchesTab';

function renderTab() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider value={makeAuthValue({ bootstrap: makeBootstrap({ permissions: ['inventory.read'] }) })}>
      <QueryClientProvider client={client}>
        <InventoryBatchesTab />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

const batch = {
  id: 'b1', warehouse: 'w1', warehouse_name: 'Central', product: 'p1',
  product_name: 'Tinte', product_sku: 'T-1', variant: null, variant_name: null,
  lot_code: 'L-2027', expires_on: '2027-01-15', quantity: '4.000', unit_cost: '1000.0000',
  active: true, expiry_status: 'expiring', created_at: '', updated_at: '',
};

const serial = {
  id: 's1', warehouse: 'w1', warehouse_name: 'Central', product: 'p1',
  product_name: 'Tinte', product_sku: 'T-1', variant: null, variant_name: null,
  batch: 'b1', lot_code: 'L-2027', serial: 'SN-1', status: 'sold', status_display: 'Vendida',
  sale: 'sale-1', sale_number: 'VTA-1234', created_at: '', updated_at: '',
};

describe('InventoryBatchesTab', () => {
  test('muestra lotes por vencer y vencidos', async () => {
    server.use(
      http.get('http://api.test/api/v1/inventory/batches/', ({ request }) => {
        const expired = new URL(request.url).searchParams.get('expired') === 'true';
        return HttpResponse.json({
          count: 1, next: null, previous: null,
          results: [{ ...batch, expiry_status: expired ? 'expired' : 'expiring' }],
        });
      }),
    );
    renderTab();
    expect(await screen.findByText('Por vencer (30 días)')).toBeInTheDocument();
    expect((await screen.findAllByText('L-2027')).length).toBeGreaterThan(0);
  });

  test('busca series y muestra estado y venta', async () => {
    server.use(
      http.get('http://api.test/api/v1/inventory/serials/', ({ request }) => {
        const q = new URL(request.url).searchParams.get('q');
        return HttpResponse.json({
          count: q ? 1 : 0, next: null, previous: null, results: q ? [serial] : [],
        });
      }),
    );
    renderTab();
    await userEvent.type(screen.getByPlaceholderText('Buscar número de serie'), 'SN-1');
    await waitFor(() => expect(screen.getByText('VTA-1234')).toBeInTheDocument());
    expect(within(screen.getByRole('table')).getByText('Vendida')).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Correrla y ver que falla**

Run: `cd web && npx vitest run src/features/inventory/InventoryBatchesTab.test.tsx`
Expected: FAIL (`Cannot find module './InventoryBatchesTab'`).

- [ ] **Step 3: Implementar el componente**

Estructura (clase base copiada de `InventoryStockTab` para tablas y estados):

- Tres métricas `MetricCard` simples: "Por vencer (30 días)", "Vencidos", "Series en búsqueda" (esta última puede omitirse; si se omite, deja solo las dos primeras).
- Filtro `<select>` con opciones `Todos`, `Por vencer (30 días)`, `Vencidos`; estado `filter: 'all' | 'expiring' | 'expired'`.
- `useQuery({ queryKey: queryKeys.inventoryBatches(companyId, params), queryFn: () => api.listBatches(params) })` con `params` según filtro (`expiring: 30` o `expired: true`).
- Tabla con columnas: Lote, Producto, Variante, Bodega, Vence, Cantidad. `expires_on` formateado con el helper de fechas existente; badge de estado (`Vencido` rojo, `Por vencer` ámbar, `OK` neutro) usando tokens (`bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300`, etc.).
- Sección "Buscar serie": `<input placeholder="Buscar número de serie" />` + estado `q`; `useQuery` con `enabled: q.trim().length >= 2`; tabla con Serial, Producto, Estado, Bodega, Venta (`sale_number ?? "—"`).
- Estados vacíos: "No hay lotes con este filtro." y "Sin resultados para esa serie."

- [ ] **Step 4: Correr la prueba**

Run: `cd web && npx vitest run src/features/inventory/InventoryBatchesTab.test.tsx`
Expected: PASS.

---

### Task 13: Integrar la pestaña y cerrar web

**Files:**
- Modify: `web/src/features/inventory/InventoryPage.tsx`
- Modify: `web/src/features/inventory/InventoryPage.test.tsx`

**Interfaces:**
- Produce: pestaña `batches` con etiqueta `Lotes` entre `Existencias` y `Objetos`.

- [ ] **Step 1: Actualizar la prueba de la página**

Agrega un caso: al hacer click en `Lotes` se muestra `Por vencer (30 días)`; añade handlers MSW para `/inventory/batches/` y `/inventory/serials/`.

- [ ] **Step 2: Correrla y ver que falla**

Run: `cd web && npx vitest run src/features/inventory/InventoryPage.test.tsx`
Expected: FAIL (no existe la pestaña).

- [ ] **Step 3: Implementar**

En `TABS`:

```ts
  { value: 'stock', label: 'Existencias' },
  { value: 'batches', label: 'Lotes' },
  { value: 'objects', label: 'Objetos' },
```

Importa `InventoryBatchesTab` y renderízala en su `tabpanel` con `id="inventory-panel-batches"` igual que las demás. Ajusta la `description` del `PageHeader` a: "Catálogo con variantes y precios con IVA, existencias por bodega, lotes con vencimientos, series, objetos y archivos."

- [ ] **Step 4: Verificar web completo**

Run: `cd web && npm test -- --run --maxWorkers=4`
Expected: toda la suite en verde.

Run: `cd web && npm run build`
Expected: build OK.

Run: `cd web && npm run lint`
Expected: 0 errores (las 2 advertencias preexistentes de `ConsentProvider` pueden seguir).

- [ ] **Step 5: Checkpoint**

Resume a Carlos: pestaña Lotes con vencimientos, búsqueda de series, suite/build/lint en verde; sin commit. Espera su OK antes de la Fase 3.

---

# Fase 3 — Flutter

### Task 14: Modelos y estado de lotes/series

**Files:**
- Modify: `mobile/lib/data/models.dart`
- Modify: `mobile/lib/state/app_state.dart`
- Test: `mobile/test/models_test.dart` (agregar casos)

**Interfaces:**
- Produce: `ProductRecord.trackBatches/trackSerials` (bool).
- Produce: `BatchRecord`, `SerialRecord` con getters.
- Produce: `AppState.batches`, `AppState.serials`, `AppState.batchesExpiring(int days)`, `AppState.batchesExpired`, `Future<List<SerialRecord>> AppState.searchSerials(String q)`.

- [ ] **Step 1: Escribir las pruebas que fallan**

Agrega a `models_test.dart`:

```dart
test('BatchRecord interpreta vencimiento y estado', () {
  final record = BatchRecord({
    'id': 'b1', 'lot_code': 'L-1', 'product_name': 'Tinte', 'warehouse_name': 'Central',
    'expires_on': '2027-01-15', 'quantity': '4.000', 'expiry_status': 'expiring',
    'variant_name': 'Rubio / M',
  });
  expect(record.lotCode, 'L-1');
  expect(record.expiresOn, DateTime(2027, 1, 15));
  expect(record.quantity, 4);
  expect(record.isExpiring, isTrue);
  expect(record.variantName, 'Rubio / M');
});

test('SerialRecord interpreta estado y venta', () {
  final record = SerialRecord({
    'serial': 'SN-1', 'status_display': 'Vendida', 'product_name': 'Tinte',
    'warehouse_name': 'Central', 'sale_number': 'VTA-1234',
  });
  expect(record.serial, 'SN-1');
  expect(record.statusDisplay, 'Vendida');
  expect(record.saleNumber, 'VTA-1234');
});
```

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `cd mobile && flutter test test/models_test.dart`
Expected: FAIL (`BatchRecord` no existe).

- [ ] **Step 3: Implementar modelos**

```dart
class BatchRecord {
  BatchRecord(this.raw);

  final Map<String, dynamic> raw;

  String get id => (raw['id'] ?? '').toString();
  String get lotCode => (raw['lot_code'] ?? '').toString();
  String get productName => (raw['product_name'] ?? 'Producto').toString();
  String get variantName => (raw['variant_name'] ?? '').toString();
  String get warehouseName => (raw['warehouse_name'] ?? '').toString();
  double get quantity => double.tryParse('${raw['quantity']}') ?? 0;
  DateTime? get expiresOn => DateTime.tryParse((raw['expires_on'] ?? '').toString());
  String get expiryStatus => (raw['expiry_status'] ?? 'ok').toString();
  bool get isExpired => expiryStatus == 'expired';
  bool get isExpiring => expiryStatus == 'expiring';
}

class SerialRecord {
  SerialRecord(this.raw);

  final Map<String, dynamic> raw;

  String get id => (raw['id'] ?? '').toString();
  String get serial => (raw['serial'] ?? '').toString();
  String get statusDisplay => (raw['status_display'] ?? '').toString();
  String get productName => (raw['product_name'] ?? 'Producto').toString();
  String get warehouseName => (raw['warehouse_name'] ?? '').toString();
  String get saleNumber => (raw['sale_number'] ?? '').toString();
}
```

En `ProductRecord`:

```dart
  bool get trackBatches => raw['track_batches'] == true;
  bool get trackSerials => raw['track_serials'] == true;
```

- [ ] **Step 4: Estado**

```dart
  List<BatchRecord> get batches =>
      cached('batches').map(BatchRecord.new).toList();

  List<SerialRecord> get serials =>
      cached('serials').map(SerialRecord.new).toList();

  List<BatchRecord> batchesExpiring(int days) {
    final limit = DateTime.now().add(Duration(days: days));
    return batches
        .where((batch) =>
            !batch.isExpired &&
            batch.expiresOn != null &&
            !batch.expiresOn!.isAfter(limit))
        .toList();
  }

  List<BatchRecord> get batchesExpired =>
      batches.where((batch) => batch.isExpired).toList();

  Future<List<SerialRecord>> searchSerials(String q) async {
    final rows = await api.getList('/api/v1/inventory/serials/', query: {'q': q});
    return rows.map(SerialRecord.new).toList();
  }
```

- [ ] **Step 5: Correr las pruebas**

Run: `cd mobile && flutter test test/models_test.dart`
Expected: PASS.

---

### Task 15: Pantalla de inventario con sección Lotes y búsqueda de series

**Files:**
- Modify: `mobile/lib/screens/inventory_screen.dart`
- Test: `mobile/test/inventory_traceability_test.dart` (nuevo)

**Interfaces:**
- Consume: `BatchRecord`, `SerialRecord`, `AppState.batchesExpiring/batchesExpired/searchSerials`.

- [ ] **Step 1: Escribir la prueba que falla**

```dart
import 'package:agenda_mobile/core/theme.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/inventory_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('la sección de lotes muestra vencidos y por vencer', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: buildAgendaTheme(),
        home: Scaffold(
          body: BatchSection(
            expiring: [
              BatchRecord({
                'lot_code': 'L-30', 'product_name': 'Tinte', 'quantity': '2',
                'expiry_status': 'expiring', 'expires_on': '2026-12-20',
              }),
            ],
            expired: [
              BatchRecord({
                'lot_code': 'L-VIEJO', 'product_name': 'Tinte', 'quantity': '1',
                'expiry_status': 'expired', 'expires_on': '2026-11-01',
              }),
            ],
            onSearch: () {},
          ),
        ),
      ),
    );

    expect(find.text('Lotes'), findsOneWidget);
    expect(find.text('L-30'), findsOneWidget);
    expect(find.text('L-VIEJO'), findsOneWidget);
    expect(find.text('Buscar serie'), findsOneWidget);
  });
}
```

- [ ] **Step 2: Correrla y ver que falla**

Run: `cd mobile && flutter test test/inventory_traceability_test.dart`
Expected: FAIL (`BatchSection` no existe).

- [ ] **Step 3: Implementar la sección**

Agrega un widget público `BatchSection` en `inventory_screen.dart`:

```dart
class BatchSection extends StatelessWidget {
  const BatchSection({
    super.key,
    required this.expiring,
    required this.expired,
    required this.onSearch,
  });

  final List<BatchRecord> expiring;
  final List<BatchRecord> expired;
  final VoidCallback onSearch;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Text('Lotes', style: theme.textTheme.titleMedium),
                const Spacer(),
                TextButton.icon(
                  onPressed: onSearch,
                  icon: const Icon(Icons.qr_code_2),
                  label: const Text('Buscar serie'),
                ),
              ],
            ),
            if (expired.isNotEmpty) ...[
              Text('Vencidos', style: theme.textTheme.labelLarge),
              ...expired.map((batch) => _BatchLine(batch: batch, tone: Colors.red)),
            ],
            if (expiring.isNotEmpty) ...[
              Text('Por vencer (30 días)', style: theme.textTheme.labelLarge),
              ...expiring.map((batch) => _BatchLine(batch: batch, tone: Colors.orange)),
            ],
            if (expired.isEmpty && expiring.isEmpty)
              Text('Sin lotes por vencer.', style: theme.textTheme.bodySmall),
          ],
        ),
      ),
    );
  }
}

class _BatchLine extends StatelessWidget {
  const _BatchLine({required this.batch, required this.tone});

  final BatchRecord batch;
  final Color tone;

  @override
  Widget build(BuildContext context) {
    final vence = batch.expiresOn == null
        ? ''
        : ' · vence ${batch.expiresOn!.day}/${batch.expiresOn!.month}/${batch.expiresOn!.year}';
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          Icon(Icons.inventory_2_outlined, size: 16, color: tone),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              '${batch.lotCode} · ${batch.productName} · ${batch.quantity.toStringAsFixed(3)}$vence',
            ),
          ),
        ],
      ),
    );
  }
}
```

En `InventoryScreen`, donde se listan productos/stock, inserta `BatchSection(expiring: state.batchesExpiring(30), expired: state.batchesExpired, onSearch: () => _openSerialSearch(state))`, y agrega `_openSerialSearch` que muestra un `showModalBottomSheet` con `TextField` (placeholder "Número de serie") y resultados vía `state.searchSerials(q)`. Cada resultado es un `ListTile` con `serial`, `productName`, `statusDisplay`, `warehouseName` y `saleNumber` si existe.

- [ ] **Step 4: Correr la prueba**

Run: `cd mobile && flutter test test/inventory_traceability_test.dart`
Expected: PASS.

---

### Task 16: Campos de lote y series en la hoja de movimiento

**Files:**
- Modify: `mobile/lib/screens/inventory_screen.dart` (`MovementSheet`)
- Test: `mobile/test/inventory_traceability_test.dart` (agregar widget test)

**Interfaces:**
- Produce: payload con `lot_code`, `expires_on` (yyyy-mm-dd) y `serials` (lista) según `ProductRecord.trackBatches/trackSerials`.

- [ ] **Step 1: Escribir la prueba que falla**

```dart
testWidgets('el movimiento de un producto con lote envía lote y vencimiento', (tester) async {
  Map<String, dynamic>? payload;
  final product = ProductRecord({
    'id': 'p1', 'name': 'Tinte', 'sku': 'T-1', 'track_batches': true,
  });
  await tester.pumpWidget(
    MaterialApp(
      theme: buildAgendaTheme(),
      home: Builder(
        builder: (context) => Scaffold(
          body: ElevatedButton(
            onPressed: () async {
              payload = await showModalBottomSheet<Map<String, dynamic>>(
                context: context,
                isScrollControlled: true,
                builder: (_) => MovementSheet(
                  products: [product],
                  warehouses: [WarehouseRecord({'id': 'w1', 'name': 'Central'})],
                  variantsFor: (_) => const [],
                ),
              );
            },
            child: const Text('Abrir'),
          ),
        ),
      ),
    ),
  );
  await tester.tap(find.text('Abrir'));
  await tester.pumpAndSettle();
  await tester.enterText(find.widgetWithText(TextField, 'Cantidad'), '2');
  await tester.enterText(find.widgetWithText(TextField, 'Código de lote'), 'L-77');
  await tester.enterText(find.widgetWithText(TextField, 'Vence (AAAA-MM-DD)'), '2027-03-31');
  await tester.ensureVisible(find.text('Guardar movimiento'));
  await tester.tap(find.text('Guardar movimiento'));
  await tester.pumpAndSettle();

  expect(payload?['lot_code'], 'L-77');
  expect(payload?['expires_on'], '2027-03-31');
});

testWidgets('el movimiento de un producto con series exige una por unidad', (tester) async {
  Map<String, dynamic>? payload;
  final product = ProductRecord({
    'id': 'p1', 'name': 'Tinte', 'sku': 'T-1', 'track_serials': true,
  });
  await tester.pumpWidget(
    MaterialApp(
      theme: buildAgendaTheme(),
      home: Builder(
        builder: (context) => Scaffold(
          body: ElevatedButton(
            onPressed: () async {
              payload = await showModalBottomSheet<Map<String, dynamic>>(
                context: context,
                isScrollControlled: true,
                builder: (_) => MovementSheet(
                  products: [product],
                  warehouses: [WarehouseRecord({'id': 'w1', 'name': 'Central'})],
                  variantsFor: (_) => const [],
                ),
              );
            },
            child: const Text('Abrir'),
          ),
        ),
      ),
    ),
  );
  await tester.tap(find.text('Abrir'));
  await tester.pumpAndSettle();
  await tester.enterText(find.widgetWithText(TextField, 'Cantidad'), '2');
  await tester.enterText(find.widgetWithText(TextField, 'Series (una por línea)'), 'SN-1\nSN-2');
  await tester.ensureVisible(find.text('Guardar movimiento'));
  await tester.tap(find.text('Guardar movimiento'));
  await tester.pumpAndSettle();

  expect(payload?['serials'], ['SN-1', 'SN-2']);
});
```

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `cd mobile && flutter test test/inventory_traceability_test.dart`
Expected: FAIL (no existen los campos).

- [ ] **Step 3: Implementar**

En `_MovementSheetState`:

- Agrega controladores `_lotCode`, `_expiresOn`, `_serials`.
- Deriva `final selected = products.firstWhere(...)` o el producto elegido en el dropdown; expón `final product = _selectedProduct;` con getters `product.trackBatches`/`trackSerials`.
- Después del campo Cantidad, condicional:

```dart
if (product.trackBatches) ...[
  TextField(
    controller: _lotCode,
    decoration: const InputDecoration(labelText: 'Código de lote'),
  ),
  TextField(
    controller: _expiresOn,
    decoration: const InputDecoration(labelText: 'Vence (AAAA-MM-DD)'),
    keyboardType: TextInputType.datetime,
  ),
],
if (product.trackSerials)
  TextField(
    controller: _serials,
    maxLines: 3,
    decoration: const InputDecoration(
      labelText: 'Series (una por línea)',
      helperText: 'Registra una serie por unidad',
    ),
  ),
```

- En `_submit` (o el handler que arma el payload) agrega:

```dart
    if (product.trackBatches) {
      final lot = _lotCode.text.trim();
      final expires = _expiresOn.text.trim();
      if (lot.isEmpty || expires.isEmpty) {
        setState(() => _error = 'Ingresa lote y fecha de vencimiento.');
        return;
      }
      payload['lot_code'] = lot;
      payload['expires_on'] = expires;
    }
    if (product.trackSerials) {
      final serials = _serials.text
          .split(RegExp(r'[\n,]'))
          .map((value) => value.trim())
          .where((value) => value.isNotEmpty)
          .toList();
      final quantity = double.tryParse(_quantity.text.trim()) ?? 0;
      if (serials.length != quantity.round()) {
        setState(() => _error = 'Registra una serie por unidad.');
        return;
      }
      payload['serials'] = serials;
    }
```

- [ ] **Step 4: Correr las pruebas y el analizador**

Run: `cd mobile && flutter test test/inventory_traceability_test.dart`
Expected: PASS.

Run: `cd mobile && flutter test`
Expected: toda la suite en verde.

Run: `cd mobile && flutter analyze`
Expected: `No issues found!`.

- [ ] **Step 5: Checkpoint**

Resume a Carlos: sección Lotes, búsqueda de series y hoja de movimiento con lote/series; tests y analyze en verde; sin commit. Espera su OK antes de la verificación integral.

---

# Fase 4 — Verificación integral

### Task 17: Suites completas, migraciones y revisión visual

**Files:** ninguno nuevo; verificación.

- [ ] **Step 1: Backend**

Run: `cd backend && DJANGO_TESTING=true python manage.py makemigrations --check --dry-run`
Expected: `No changes detected`.

Run: `cd backend && DJANGO_TESTING=true python manage.py test -v 1`
Expected: suite completa en verde, incluida aislamiento por empresa en `test_traceability_api.py`.

- [ ] **Step 2: Web**

Run: `cd web && npm test -- --run --maxWorkers=4`
Expected: verde.

Run: `cd web && npm run build`
Expected: build OK.

Run: `cd web && npm run lint`
Expected: 0 errores.

- [ ] **Step 3: Flutter**

Run: `cd mobile && flutter test`
Expected: verde.

Run: `cd mobile && flutter analyze`
Expected: sin issues.

- [ ] **Step 4: Datos y revisión visual (claro y oscuro)**

Con el Django `runserver` y Vite activos y la empresa `prueba-autoservicio`:

1. Crear producto `Crema facial` con `track_batches=true` y otro `Secador` con `track_serials=true`.
2. Registrar entrada manual de `Crema facial` con lote `L-VENCIDO` (fecha de ayer) y lote `L-PRONTO` (fecha en 10 días) desde el movimiento de stock existente o el admin.
3. Registrar entrada de `Secador` con series `SN-DEMO-1` y `SN-DEMO-2`.
4. En web, pestaña Lotes: verificar tarjetas "Vencidos" y "Por vencer (30 días)", tabla con lotes y badge correcto; buscar `SN-DEMO-1` y ver estado "En stock", bodega y venta vacía.
5. Alternar tema oscuro y repetir la revisión de la pestaña.
6. En Flutter (emulador con la misma empresa): la pantalla Inventario muestra la sección Lotes con ambos lotes y la hoja "Buscar serie" devuelve `SN-DEMO-1`.

Expected: todo visible y coherente; sin errores de consola (`listConsoleMessages`).

- [ ] **Step 5: Cierre**

Resume a Carlos: Entrega 2 completa y verificada (backend, web, Flutter), con revisión visual claro/oscuro; todo sin commit. Indica que la siguiente entrega del spec es "Compras y traspasos" (Entrega 3).

---

## Self-review del plan

- Cobertura del spec §5: modelos (§5.1) → Tasks 1–3; comportamiento FEFO/series/alertas/búsqueda/traspaso/conteo (§5.2) → Tasks 4–7; API e interfaz (§5.3) → Tasks 8–9 y 11–16; pruebas (§5.4) → distribuidas en cada task; criterios globales (§3) → Global Constraints.
- Sin placeholders: todas las pruebas y snippets incluyen código real; las notas de "revisa `utils.py`" solo piden confirmar helpers existentes antes de correr.
- Nombres consistentes: `record_intake`, `record_consumption`, `_fefo_batches`, `NeedsBatch`, `NeedsSerials`, `StockBatch`, `StockSerial`, `expiry_status`, `inventoryBatches`, `inventorySerials`, `BatchSection`, `BatchRecord`, `SerialRecord`.
- Sin pasos de commit (regla de Carlos).
