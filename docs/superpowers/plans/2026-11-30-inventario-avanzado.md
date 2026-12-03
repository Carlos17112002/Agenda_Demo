# Inventario avanzado — Entrega 1: Catálogo y precios — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Agregar variantes, marca, IVA incluido con desglose, stock mínimo/máximo y disponible/reservado al inventario, con catálogo y existencias editables en el panel web, selector de variante y alertas coherentes en la app Flutter, sin alterar productos existentes.

**Architecture:** Se extiende `Product`, se agrega `ProductVariant` y se hace variante-aware el libro único de stock (`record_movement` + `StockBalance` con dos unicidades condicionales). Las ventas, compras, traspasos y conteos eligen variante; `Sale` expone `tax_breakdown` por línea con el IVA incluido. La regla de alerta (`min_stock` si existe, si no `reorder_point`) vive en un solo lugar (`Product.stock_alert_threshold`) y la consumen la API, el push y Flutter. El sync móvil suma `product_variants` y la web pasa de dos pestañas a Catálogo/Existencias/Objetos/Archivos.

**Tech Stack:** Django 6 + DRF, SQLite local, React 18 + Vite + TanStack Query + MSW/Vitest, Flutter + Provider.

**Spec:** `docs/superpowers/specs/2026-11-30-inventario-avanzado-design.md`

## Global Constraints

- **Sin commits ni push sin autorización explícita de Carlos.** Ninguna tarea termina con `git add`, `git commit` ni `git push`; se deja todo verificado y sin commitear.
- Ejecución inline en `master` con **checkpoint por fase**: al cerrar backend, web y Flutter, correr sus suites, resumir y esperar el OK de Carlos antes de la fase siguiente.
- Aislamiento por empresa en toda lectura y escritura, en servidor. `company` nunca se acepta del cliente (`TenantScopedModel`, `request.tenant`); un recurso de otra empresa responde 404/400.
- UUID como identificador público; `DecimalField` para dinero y cantidades; fechas con zona horaria.
- `InventoryMovement` sigue siendo un libro **inmutable**: sin edición ni borrado; correcciones por movimientos compensatorios.
- Toda operación que toca stock usa `transaction.atomic()` y `select_for_update()` sobre el saldo.
- El stock disponible nunca se muestra negativo: las salidas validan contra la cantidad del saldo exacto `(warehouse, product, variant)`.
- El backend valida `inventory.read/write`, `purchases.read/write` y `PlanFeature.Code.INVENTORY`.
- `reorder_point` se mantiene; `min_stock` es opcional y tiene prioridad cuando existe. La regla vive solo en `Product.stock_alert_threshold`.
- La base de datos sigue siendo local (SQLite); las restricciones únicas condicionales deben funcionar en SQLite y PostgreSQL.
- UI y textos en **español (Chile)**; web **claro por defecto** con variantes `dark:`.
- Nunca exponer secretos ni tokens en el frontend.
- Comandos:
  - Backend (desde la raíz): `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.<archivo> -v 2`
  - Web (desde `web/`): `npm test -- --run --maxWorkers=4`, `npm run build`, `npm run lint`
  - Flutter (desde `mobile/`): `flutter test`, `flutter analyze`

## Estructura de archivos

**Backend**

- `backend/apps/inventory/models.py`: campos nuevos de `Product`, `ProductVariant`, `variant` en saldos/movimientos y líneas de compra/traspaso/conteo, propiedad de alerta.
- `backend/apps/inventory/services.py`: `ensure_variant`, `record_movement`/`_locked_balance` con variante, normalizadores de compra/traspaso/conteo.
- `backend/apps/inventory/serializers.py`: `ProductVariantSerializer`, campos de producto y stock, variante en entradas/salidas.
- `backend/apps/inventory/views.py`: acciones `variants`/`variant_detail`, filtros de catálogo, `below_reorder` efectivo.
- `backend/apps/inventory/migrations/0005_*.py` (generada): variantes y campos nuevos.
- `backend/apps/sales/models.py`: `SaleLine.variant`, `variant_name`, `Sale.tax_breakdown`, constraints por variante.
- `backend/apps/sales/services.py`: precio/costo efectivo de variante, movimientos con variante.
- `backend/apps/sales/serializers.py`: variante en entrada/salida y `tax_breakdown`.
- `backend/apps/sales/migrations/0002_*.py` (generada): variante y snapshot en `SaleLine`.
- `backend/apps/mobile/sync.py`, `operations.py`, `push.py`: recurso `product_variants`, movimiento con variante, alerta con umbral efectivo.
- Pruebas nuevas: `backend/apps/inventory/tests/test_variants.py`, `test_variant_catalog_api.py`, `test_variant_flow_api.py`, `test_stock_availability.py`; `backend/apps/sales/tests/test_sale_variants.py`.

**Web**

- `web/src/api/inventory.ts`, `queryKeys.ts`: tipos y llamadas de productos, variantes, bodegas y stock.
- `web/src/features/inventory/InventoryPage.tsx`: cuatro pestañas con Catálogo por defecto.
- `web/src/features/inventory/InventoryCatalogTab.tsx` (+ test): tabla de catálogo, formulario de producto y gestor de variantes.
- `web/src/features/inventory/InventoryStockTab.tsx` (+ test): existencias con disponible/reservado/mín/máx y filtro bajo mínimo.
- `web/src/features/inventory/InventoryPage.test.tsx`: handlers y navegación de pestañas actualizados.

**Flutter**

- `mobile/lib/data/models.dart`: `ProductVariantRecord`, campos nuevos de producto y stock, umbral efectivo.
- `mobile/lib/state/app_state.dart`: caché `product_variants` y `variantsFor`.
- `mobile/lib/screens/inventory_screen.dart`: alerta con umbral, selector de variante público y disponible en detalle.
- `mobile/test/models_test.dart`, `mobile/test/inventory_variant_test.dart` (nuevo).

---

# Fase 1 — Backend

### Task 1: Modelos de catálogo, variantes y constraints

**Files:**
- Modify: `backend/apps/inventory/models.py`
- Create: `backend/apps/inventory/tests/test_variants.py`
- Create (por `makemigrations`): `backend/apps/inventory/migrations/0005_*.py`

**Interfaces:**
- Produce: `Product.brand: str`, `Product.tax_rate: Decimal(5,2)=19.00`, `Product.min_stock/max_stock: Decimal(14,3)|None`, `Product.track_batches/track_serials: bool`, `Product.stock_alert_threshold` (propiedad).
- Produce: `ProductVariant(company, product, name, attributes, sku, barcode, price, cost, active)` con `unique_variant_sku_per_company` y propiedades `effective_price`/`effective_cost`.
- Produce: `StockBalance.variant`, `InventoryMovement.variant`, `PurchaseLine.variant`, `TransferLine.variant`, `StocktakeLine.variant`; constraints condicionales de unicidad por variante.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `backend/apps/inventory/tests/test_variants.py`:

```python
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.inventory.models import ProductVariant, StockBalance
from apps.inventory.tests.utils import InventoryScenarioMixin


class ProductVariantModelTests(InventoryScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()

    def make_variant(self, sku="VAR-1", name="Rubio / M", **overrides):
        return ProductVariant.objects.create(
            company=self.company, product=self.product, sku=sku, name=name,
            attributes={"color": "Rubio", "talla": "M"}, **overrides,
        )

    def test_variant_sku_is_unique_per_company(self):
        self.make_variant()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_variant(name="Otra")

    def test_low_stock_threshold_prefers_min_stock(self):
        self.assertEqual(self.product.stock_alert_threshold, Decimal("5"))

        self.product.min_stock = Decimal("2")
        self.product.save(update_fields=["min_stock"])

        self.assertEqual(self.product.stock_alert_threshold, Decimal("2"))

    def test_stock_balance_unique_per_variant_and_plain_product(self):
        variant = self.make_variant()
        StockBalance.objects.create(
            company=self.company, warehouse=self.warehouse, product=self.product,
            quantity=Decimal("3"),
        )
        StockBalance.objects.create(
            company=self.company, warehouse=self.warehouse, product=self.product,
            variant=variant, quantity=Decimal("4"),
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            StockBalance.objects.create(
                company=self.company, warehouse=self.warehouse, product=self.product,
                variant=variant, quantity=Decimal("1"),
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            StockBalance.objects.create(
                company=self.company, warehouse=self.warehouse, product=self.product,
                quantity=Decimal("1"),
            )
```

- [ ] **Step 2: Correr la prueba y verificar que falla**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_variants -v 2`
Expected: FAIL con `AttributeError: type object 'Product' has no attribute 'stock_alert_threshold'` o `FieldError` por `variant`.

- [ ] **Step 3: Implementar los modelos**

En `backend/apps/inventory/models.py`, agrega dentro de `Product` (después de `reorder_point`):

```python
    brand = models.CharField(max_length=120, blank=True)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("19.00"))
    min_stock = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    max_stock = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    track_batches = models.BooleanField(default=False)
    track_serials = models.BooleanField(default=False)
```

y al final de la clase `Product`:

```python
    @property
    def stock_alert_threshold(self):
        return self.min_stock if self.min_stock is not None else self.reorder_point
```

Agrega `ProductVariant` justo después de `Product`:

```python
class ProductVariant(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="variants")
    name = models.CharField(max_length=120)
    attributes = models.JSONField(default=dict, blank=True)
    sku = models.CharField(max_length=64)
    barcode = models.CharField(max_length=64, blank=True)
    price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    cost = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["company", "product", "active"])]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "sku"], name="unique_variant_sku_per_company",
            ),
        ]

    def __str__(self):
        return f"{self.product.sku} · {self.name}"

    @property
    def effective_price(self):
        return self.price if self.price is not None else self.product.price

    @property
    def effective_cost(self):
        return self.cost if self.cost is not None else self.product.cost
```

Modifica `StockBalance`: agrega `variant` y reemplaza la unicidad de `(warehouse, product)`:

```python
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT, related_name="balances",
    )
```

```python
        constraints = [
            models.UniqueConstraint(
                fields=["warehouse", "product"], condition=models.Q(variant__isnull=True),
                name="unique_stock_per_warehouse_product_no_variant",
            ),
            models.UniqueConstraint(
                fields=["warehouse", "product", "variant"], condition=models.Q(variant__isnull=False),
                name="unique_stock_per_warehouse_product_variant",
            ),
            models.CheckConstraint(condition=models.Q(quantity__gte=0), name="stock_quantity_not_negative"),
            models.CheckConstraint(condition=models.Q(average_cost__gte=0), name="stock_cost_not_negative"),
        ]
```

En `InventoryMovement` agrega:

```python
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT, related_name="movements",
    )
```

y su índice de consulta queda:

```python
            models.Index(fields=["company", "warehouse", "product", "variant", "created_at"]),
```

En `PurchaseLine`, `TransferLine` y `StocktakeLine` agrega:

```python
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT,
        related_name="purchase_lines",  # transfer_lines / stocktake_lines en cada clase
    )
```

y en cada una reemplaza el `UniqueConstraint(fields=[..., "product"], ...)` por:

```python
            models.UniqueConstraint(
                fields=["purchase", "product"], condition=models.Q(variant__isnull=True),
                name="unique_product_without_variant_per_purchase",
            ),
            models.UniqueConstraint(
                fields=["purchase", "variant"], condition=models.Q(variant__isnull=False),
                name="unique_variant_per_purchase",
            ),
```

Para `TransferLine` usa `transfer` y los nombres `unique_product_without_variant_per_transfer` / `unique_variant_per_transfer`; para `StocktakeLine` usa `stocktake` y `unique_product_without_variant_per_stocktake` / `unique_variant_per_stocktake`.

- [ ] **Step 4: Generar la migración y correr las pruebas**

Run: `cd backend && python manage.py makemigrations inventory`
Expected: crea `apps/inventory/migrations/0005_*.py` con `AddField` y `RemoveConstraint`/`AddConstraint`.

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_variants -v 2`
Expected: PASS (3 tests).

- [ ] **Step 5: Verificar que no falten migraciones**

Run: `cd backend && python manage.py makemigrations --check --dry-run`
Expected: `No changes detected`.

---

### Task 2: Libro de stock por variante

**Files:**
- Modify: `backend/apps/inventory/services.py`
- Test: `backend/apps/inventory/tests/test_variants.py`

**Interfaces:**
- Consume: `ProductVariant`, `StockBalance.variant` (Task 1).
- Produce: `ensure_variant(variant, product, company)`, `record_movement(..., variant=None)`, `create_manual_movement(..., variant=None)`, `_locked_balance(company, warehouse, product, variant=None)`.

- [ ] **Step 1: Escribir las pruebas que fallan**

Agrega al final de `backend/apps/inventory/tests/test_variants.py`:

```python
from apps.inventory.models import InventoryMovement
from apps.inventory.services import (
    InsufficientStock, create_manual_movement, record_movement,
)
from rest_framework.exceptions import ValidationError


class VariantLedgerTests(InventoryScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()
        self.variant = ProductVariant.objects.create(
            company=self.company, product=self.product, sku="VAR-1", name="Rubio / M",
            price=Decimal("2500"), attributes={"color": "Rubio"},
        )

    def test_entry_and_exit_use_the_variant_balance(self):
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            variant=self.variant, kind="entry", quantity="10", unit_cost="1000",
            actor=self.owner,
        )
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            variant=self.variant, kind="exit", quantity="4", actor=self.owner,
        )

        balance = StockBalance.objects.get(
            company=self.company, warehouse=self.warehouse, product=self.product,
            variant=self.variant,
        )
        self.assertEqual(balance.quantity, Decimal("6"))
        self.assertFalse(StockBalance.objects.filter(
            company=self.company, warehouse=self.warehouse, product=self.product,
            variant__isnull=True,
        ).exists())
        movement = InventoryMovement.objects.filter(variant=self.variant).first()
        self.assertEqual(movement.variant_id, self.variant.id)

    def test_exit_cannot_take_more_than_the_variant_has(self):
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            variant=self.variant, kind="entry", quantity="2", unit_cost="1000",
        )

        with self.assertRaises(InsufficientStock):
            create_manual_movement(
                company=self.company, warehouse=self.warehouse, product=self.product,
                variant=self.variant, kind="exit", quantity="3",
            )

    def test_variant_of_another_product_is_rejected(self):
        foreign_variant = ProductVariant.objects.create(
            company=self.company, product=self.product2, sku="VAR-2", name="Otro",
        )

        with self.assertRaises(ValidationError):
            record_movement(
                company=self.company, warehouse=self.warehouse, product=self.product,
                variant=foreign_variant, kind="entry", direction="in", quantity="1",
            )
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_variants.VariantLedgerTests -v 2`
Expected: FAIL con `TypeError: record_movement() got an unexpected keyword argument 'variant'`.

- [ ] **Step 3: Implementar el libro variante-aware**

En `backend/apps/inventory/services.py` reemplaza `_locked_balance` y `record_movement` por:

```python
def ensure_variant(variant, product, company):
    if variant is None:
        return None
    ensure_company(variant, company, "variant")
    if variant.product_id != product.id:
        raise ValidationError({"variant": "La variante no pertenece al producto."})
    if not variant.active:
        raise ValidationError({"variant": "La variante está inactiva."})
    return variant


def _locked_balance(company, warehouse, product, variant=None):
    balance, _ = StockBalance.objects.get_or_create(
        company=company, warehouse=warehouse, product=product, variant=variant,
        defaults={"quantity": Decimal("0"), "average_cost": Decimal("0")},
    )
    return StockBalance.objects.select_for_update().get(pk=balance.pk)


def record_movement(*, company, warehouse, product, kind, direction, quantity, unit_cost=None,
                    reference_type="", reference_id="", note="", actor=None, variant=None):
    """Apply one ledger entry and update the weighted-average balance atomically."""
    if kind not in InventoryMovement.Kind.values:
        raise ValidationError({"kind": "Tipo de movimiento inválido."})
    if direction not in InventoryMovement.Direction.values:
        raise ValidationError({"direction": "Dirección de movimiento inválida."})
    quantity = _decimal(quantity)
    if quantity <= 0:
        raise ValidationError({"quantity": "La cantidad debe ser mayor que cero."})
    ensure_company(warehouse, company, "warehouse")
    ensure_company(product, company, "product")
    if product.kind != Product.Kind.STOCK:
        raise ValidationError({"product": "Los objetos no manejan stock."})
    variant = ensure_variant(variant, product, company)

    with transaction.atomic():
        balance = _locked_balance(company, warehouse, product, variant)
        if direction == InventoryMovement.Direction.IN:
            fallback = (variant.cost if variant is not None and variant.cost is not None
                        else product.cost)
            incoming_cost = _decimal(unit_cost) if unit_cost is not None else (balance.average_cost or fallback)
            if incoming_cost < 0:
                raise ValidationError({"unit_cost": "El costo no puede ser negativo."})
            new_quantity = balance.quantity + quantity
            weighted = (balance.quantity * balance.average_cost) + (quantity * incoming_cost)
            new_average = (weighted / new_quantity).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            movement_cost = incoming_cost.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        else:
            if balance.quantity < quantity:
                label = f"{product.name} · {variant.name}" if variant is not None else product.name
                raise InsufficientStock(
                    f"No hay stock suficiente de {label} en {warehouse.name}."
                )
            new_quantity = balance.quantity - quantity
            new_average = balance.average_cost
            movement_cost = balance.average_cost

        balance.quantity = new_quantity
        balance.average_cost = new_average
        balance.save(update_fields=["quantity", "average_cost", "updated_at"])

        movement = InventoryMovement.objects.create(
            company=company, warehouse=warehouse, product=product, variant=variant,
            kind=kind, direction=direction, quantity=quantity, unit_cost=movement_cost,
            balance_after=new_quantity, reference_type=reference_type,
            reference_id=str(reference_id or ""), note=note[:240],
            actor=actor if getattr(actor, "is_authenticated", False) else None,
        )
    return movement
```

En `create_manual_movement` agrega `variant=None` a la firma, pásalo a `record_movement`, y en `record_event` agrega la variante:

```python
def create_manual_movement(*, company, warehouse, product, kind, quantity, unit_cost=None,
                           note="", actor=None, variant=None):
```

```python
        movement = record_movement(
            company=company, warehouse=warehouse, product=product, variant=variant,
            kind=kind, direction=direction, quantity=quantity, unit_cost=unit_cost,
            reference_type="manual", note=note, actor=actor,
        )
        record_event(
            company=company, actor=actor, action=f"inventory.{kind}", instance=movement,
            metadata={"warehouse_id": str(warehouse.id), "product_id": str(product.id),
                      "variant_id": str(variant.id) if variant else None,
                      "quantity": str(movement.quantity), "direction": direction},
        )
```

- [ ] **Step 4: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_variants -v 2`
Expected: PASS (6 tests).

---

### Task 3: API de catálogo con variantes y filtros

**Files:**
- Modify: `backend/apps/inventory/serializers.py`
- Modify: `backend/apps/inventory/views.py`
- Test: `backend/apps/inventory/tests/test_variant_catalog_api.py`

**Interfaces:**
- Consume: modelos y `stock_alert_threshold` (Task 1).
- Produce: `ProductVariantSerializer`; acciones `GET/POST /api/v1/inventory/products/{id}/variants/` y `PATCH/DELETE /api/v1/inventory/products/{id}/variants/{variant_id}/`; filtros `brand`, `track_batches`, `track_serials`, `low_stock`, `has_variants`.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `backend/apps/inventory/tests/test_variant_catalog_api.py`:

```python
from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from apps.inventory.models import Product, ProductVariant
from apps.inventory.tests.utils import InventoryScenarioMixin


class VariantCatalogApiTests(InventoryScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario()

    def payload(self, **overrides):
        data = {
            "name": "Rubio / M",
            "attributes": {"color": "Rubio", "talla": "M"},
            "sku": "SKU-1-RM",
            "price": "2500.00",
            "cost": "1100.00",
            "active": True,
        }
        data.update(overrides)
        return data

    def create_variant(self, **overrides):
        return self.client.post(
            f"/api/v1/inventory/products/{self.product.id}/variants/",
            self.payload(**overrides), format="json",
        )

    def test_creates_and_lists_variants(self):
        created = self.create_variant()
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        self.assertEqual(created.data["sku"], "SKU-1-RM")
        self.assertEqual(created.data["effective_price"], "2500.00")

        listed = self.client.get(f"/api/v1/inventory/products/{self.product.id}/variants/")
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual([row["name"] for row in listed.data], ["Rubio / M"])

    def test_variant_sku_cannot_collide_with_product_sku(self):
        response = self.create_variant(sku=self.product.sku)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("sku", response.data)

    def test_duplicate_attributes_are_rejected(self):
        self.create_variant()
        response = self.create_variant(sku="SKU-1-RM-2")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("attributes", response.data)

    def test_assets_do_not_admit_variants(self):
        asset = Product.objects.create(
            company=self.company, sku="ACT-1", name="Máquina", kind=Product.Kind.ASSET,
        )
        response = self.client.post(
            f"/api/v1/inventory/products/{asset.id}/variants/", self.payload(), format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_patch_and_delete_variant(self):
        variant = self.create_variant().data
        patched = self.client.patch(
            f"/api/v1/inventory/products/{self.product.id}/variants/{variant['id']}/",
            {"price": "3000.00"}, format="json",
        )
        self.assertEqual(patched.status_code, status.HTTP_200_OK)
        self.assertEqual(patched.data["price"], "3000.00")

        deleted = self.client.delete(
            f"/api/v1/inventory/products/{self.product.id}/variants/{variant['id']}/",
        )
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(ProductVariant.objects.get(pk=variant["id"]).active)

    def test_catalog_filters_by_brand_and_variants(self):
        self.product.brand = "Marca Sur"
        self.product.save(update_fields=["brand"])
        self.create_variant()

        branded = self.client.get("/api/v1/inventory/products/", {"brand": "marca"})
        with_variants = self.client.get("/api/v1/inventory/products/", {"has_variants": "true"})
        without = self.client.get("/api/v1/inventory/products/", {"has_variants": "false"})

        self.assertEqual(branded.data["count"], 1)
        self.assertEqual([row["id"] for row in with_variants.data["results"]], [str(self.product.id)])
        self.assertEqual([row["id"] for row in without.data["results"]], [str(self.product2.id)])

    def test_low_stock_filter_uses_min_stock(self):
        self.product.reorder_point = Decimal("0")
        self.product.min_stock = Decimal("2")
        self.product.save(update_fields=["reorder_point", "min_stock"])
        self.entry(quantity="1")

        response = self.client.get("/api/v1/inventory/products/", {"low_stock": "true"})

        self.assertEqual([row["id"] for row in response.data["results"]], [str(self.product.id)])

    def test_variants_are_tenant_scoped(self):
        from apps.tenancy.tests.utils import make_company

        other = make_company("inventario-otro", "Otra")
        foreign_product = Product.objects.create(company=other, sku="F-1", name="Ajeno")

        response = self.client.get(f"/api/v1/inventory/products/{foreign_product.id}/variants/")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_variant_catalog_api -v 2`
Expected: FAIL con 404 porque la ruta `variants` no existe.

- [ ] **Step 3: Implementar serializers**

En `backend/apps/inventory/serializers.py` importa `ProductVariant` y agrega después de `ProductSerializer`:

```python
class ProductVariantSerializer(TenantOwnedSerializer):
    product = serializers.PrimaryKeyRelatedField(read_only=True)
    effective_price = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    effective_cost = serializers.DecimalField(max_digits=14, decimal_places=4, read_only=True)
    price = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, allow_null=True, min_value=Decimal("0"),
    )
    cost = serializers.DecimalField(
        max_digits=14, decimal_places=4, required=False, allow_null=True, min_value=Decimal("0"),
    )

    class Meta:
        model = ProductVariant
        fields = [
            "id", "company", "product", "name", "attributes", "sku", "barcode",
            "price", "cost", "effective_price", "effective_cost", "active",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        tenant = request_tenant(self.context["request"])
        product = attrs.get("product", getattr(self.instance, "product", None))
        if product is None:
            product = self.context.get("product")
        if product is None:
            raise serializers.ValidationError({"product": "Indica el producto."})
        if product.company_id != tenant.id:
            raise serializers.ValidationError({"product": "El producto no pertenece a la empresa activa."})
        if product.kind != Product.Kind.STOCK:
            raise serializers.ValidationError({"product": "Los objetos no admiten variantes."})

        sku = (attrs.get("sku") or getattr(self.instance, "sku", "")).strip()
        if not sku:
            raise serializers.ValidationError({"sku": "El SKU de la variante es obligatorio."})
        attrs["sku"] = sku
        collision = (
            Product.objects.filter(company=tenant, sku=sku).exists()
            or ProductVariant.objects.filter(company=tenant, sku=sku)
            .exclude(pk=getattr(self.instance, "pk", None)).exists()
        )
        if collision:
            raise serializers.ValidationError({"sku": "Ya existe un producto o variante con este SKU."})

        attributes = attrs.get("attributes", getattr(self.instance, "attributes", {}))
        if not isinstance(attributes, dict):
            raise serializers.ValidationError({"attributes": "Los atributos deben ser un objeto."})
        duplicates = ProductVariant.objects.filter(
            company=tenant, product=product, attributes=attributes,
        )
        if self.instance is not None:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if attributes and duplicates.exists():
            raise serializers.ValidationError(
                {"attributes": "Ya existe una variante con esos atributos."}
            )
        return attrs
```

Agrega a `ProductSerializer` los campos nuevos y validación:

```python
    brand = serializers.CharField(required=False, allow_blank=True, max_length=120)
    tax_rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("0"), max_value=Decimal("100"),
        required=False,
    )
    min_stock = serializers.DecimalField(
        max_digits=14, decimal_places=3, required=False, allow_null=True, min_value=Decimal("0"),
    )
    max_stock = serializers.DecimalField(
        max_digits=14, decimal_places=3, required=False, allow_null=True, min_value=Decimal("0"),
    )
```

En `Meta.fields` agrega `"brand", "tax_rate", "min_stock", "max_stock", "track_batches", "track_serials"` después de `"reorder_point"`.

Al final de `ProductSerializer.validate`, antes de `return attrs`:

```python
        min_stock = attrs.get("min_stock", getattr(instance, "min_stock", None))
        max_stock = attrs.get("max_stock", getattr(instance, "max_stock", None))
        if min_stock is not None and max_stock is not None and min_stock > max_stock:
            raise serializers.ValidationError(
                {"max_stock": "El máximo debe ser mayor o igual que el mínimo."}
            )
```

- [ ] **Step 4: Implementar las acciones y filtros**

En `backend/apps/inventory/views.py` importa `ProductVariant` y `ProductVariantSerializer`, y reemplaza el `permission_map` de `ProductViewSet` por:

```python
    permission_map = {
        **INVENTORY_READ, **INVENTORY_WRITE,
        "photo": "inventory.write", "variants": "inventory.write",
        "variant_detail": "inventory.write",
    }
```

Reemplaza `get_required_tenant_permission` de `ProductViewSet` por:

```python
    def get_required_tenant_permission(self):
        if self.action in {"photo", "variants"} and self.request.method == "GET":
            return "inventory.read"
        return super().get_required_tenant_permission()
```

Agrega las acciones antes de `queryset_for_tenant`:

```python
    @action(detail=True, methods=["get", "post"], url_path="variants")
    def variants(self, request, pk=None):
        product = self.get_object()
        tenant = self.get_tenant()
        if request.method == "GET":
            queryset = ProductVariant.objects.filter(
                company=tenant, product=product,
            ).order_by("name")
            return Response(ProductVariantSerializer(queryset, many=True).data)

        serializer = ProductVariantSerializer(
            data=request.data, context={**self.get_serializer_context(), "product": product},
        )
        serializer.is_valid(raise_exception=True)
        variant = serializer.save(company=tenant, product=product)
        record_event(
            company=tenant, actor=request.user, action="inventory.variant.created",
            instance=variant, metadata={"sku": variant.sku},
        )
        return Response(
            ProductVariantSerializer(variant).data, status=status.HTTP_201_CREATED,
        )

    @action(
        detail=True, methods=["patch", "delete"],
        url_path=r"variants/(?P<variant_id>[^/.]+)",
    )
    def variant_detail(self, request, pk=None, variant_id=None):
        product = self.get_object()
        tenant = self.get_tenant()
        variant = get_object_or_404(
            ProductVariant, company=tenant, product=product, pk=variant_id,
        )
        if request.method == "DELETE":
            variant.active = False
            variant.save(update_fields=["active", "updated_at"])
            record_event(
                company=tenant, actor=request.user, action="inventory.variant.deactivated",
                instance=variant, metadata={"sku": variant.sku},
            )
            return Response(status=status.HTTP_204_NO_CONTENT)

        serializer = ProductVariantSerializer(
            variant, data=request.data, partial=True,
            context={**self.get_serializer_context(), "product": product},
        )
        serializer.is_valid(raise_exception=True)
        variant = serializer.save()
        record_event(
            company=tenant, actor=request.user, action="inventory.variant.updated",
            instance=variant, metadata={"sku": variant.sku},
        )
        return Response(ProductVariantSerializer(variant).data)
```

Agrega los imports `from django.shortcuts import get_object_or_404` y `from apps.inventory.models import ProductVariant` (junto a los modelos ya importados).

En `ProductViewSet.queryset_for_tenant`, agrega `prefetch_related("variants")` al queryset y los filtros:

```python
        queryset = (Product.objects.filter(company=tenant)
                    .select_related("category", "branch", "assigned_worker", "supplier")
                    .prefetch_related("variants"))
```

```python
        brand = self.request.query_params.get("brand")
        if brand:
            queryset = queryset.filter(brand__icontains=brand)
        for flag in ("track_batches", "track_serials"):
            value = self.request.query_params.get(flag)
            if value in {"true", "false"}:
                queryset = queryset.filter(**{flag: value == "true"})
        has_variants = self.request.query_params.get("has_variants")
        if has_variants == "true":
            queryset = queryset.filter(variants__isnull=False).distinct()
        elif has_variants == "false":
            queryset = queryset.filter(variants__isnull=True)
        if self.request.query_params.get("low_stock") in {"true", "1"}:
            threshold = Coalesce(
                F("min_stock"), F("reorder_point"),
                output_field=DecimalField(max_digits=14, decimal_places=3),
            )
            queryset = queryset.filter(balances__isnull=False).annotate(
                stock_total=Coalesce(
                    Sum("balances__quantity"), Value(Decimal("0")),
                    output_field=DecimalField(max_digits=14, decimal_places=3),
                ),
                alert_threshold=threshold,
            ).filter(stock_total__lte=F("alert_threshold"), alert_threshold__gt=0)
```

Importa en `views.py`: `from django.db.models import DecimalField, F, Q, Sum, Value` y `from django.db.models.functions import Coalesce` (reemplaza el import actual de `F, Q`).

- [ ] **Step 5: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_variant_catalog_api -v 2`
Expected: PASS (9 tests).

---

### Task 4: Compras, traspasos y conteos por variante

**Files:**
- Modify: `backend/apps/inventory/services.py`
- Modify: `backend/apps/inventory/serializers.py`
- Test: `backend/apps/inventory/tests/test_variant_flow_api.py`

**Interfaces:**
- Consume: `ensure_variant` y libro variante-aware (Task 2); modelos (Task 1).
- Produce: líneas de compra/traspaso/conteo con `variant`; recepción y conteo que mueven el saldo exacto de la variante.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `backend/apps/inventory/tests/test_variant_flow_api.py`:

```python
from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from apps.inventory.models import ProductVariant, StockBalance
from apps.inventory.tests.utils import InventoryScenarioMixin


class VariantFlowApiTests(InventoryScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario()
        self.variant = ProductVariant.objects.create(
            company=self.company, product=self.product, sku="VAR-1", name="Rubio / M",
            attributes={"color": "Rubio"},
        )

    def test_purchase_receipt_moves_the_variant_balance(self):
        created = self.client.post("/api/v1/inventory/purchases/", self.purchase_payload(
            lines=[{"product": str(self.product.id), "variant": str(self.variant.id),
                    "quantity": "5", "unit_cost": "1000"}],
        ), format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        order_id = created.data["id"]
        self.client.post(f"/api/v1/inventory/purchases/{order_id}/submit/")
        received = self.client.post(f"/api/v1/inventory/purchases/{order_id}/receive/")

        self.assertEqual(received.status_code, status.HTTP_200_OK, received.data)
        balance = StockBalance.objects.get(variant=self.variant)
        self.assertEqual(balance.quantity, Decimal("5"))

    def test_transfer_moves_the_variant_between_warehouses(self):
        self.entry(quantity="4", product=self.product, warehouse=self.warehouse)
        self.client.post("/api/v1/inventory/movements/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
            "variant": str(self.variant.id), "kind": "entry", "quantity": "4",
        }, format="json")
        created = self.client.post("/api/v1/inventory/transfers/", self.transfer_payload(
            lines=[{"product": str(self.product.id), "variant": str(self.variant.id),
                    "quantity": "3"}],
        ), format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        transfer_id = created.data["id"]
        self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/dispatch/")
        self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/complete/")

        self.assertEqual(
            StockBalance.objects.get(warehouse=self.warehouse, variant=self.variant).quantity,
            Decimal("1"),
        )
        self.assertEqual(
            StockBalance.objects.get(warehouse=self.warehouse2, variant=self.variant).quantity,
            Decimal("3"),
        )

    def test_stocktake_adjusts_each_variant(self):
        self.client.post("/api/v1/inventory/movements/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
            "variant": str(self.variant.id), "kind": "entry", "quantity": "2",
        }, format="json")
        created = self.client.post("/api/v1/inventory/stocktakes/", self.stocktake_payload(
            lines=[{"product": str(self.product.id), "variant": str(self.variant.id),
                    "counted_quantity": "5"}],
        ), format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        done = self.client.post(f"/api/v1/inventory/stocktakes/{created.data['id']}/complete/")

        self.assertEqual(done.status_code, status.HTTP_200_OK, done.data)
        balance = StockBalance.objects.get(variant=self.variant)
        self.assertEqual(balance.quantity, Decimal("5"))

    def test_duplicate_variants_in_one_document_are_rejected(self):
        response = self.client.post("/api/v1/inventory/purchases/", self.purchase_payload(
            lines=[
                {"product": str(self.product.id), "variant": str(self.variant.id), "quantity": "1"},
                {"product": str(self.product.id), "variant": str(self.variant.id), "quantity": "2"},
            ],
        ), format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_variant_flow_api -v 2`
Expected: FAIL porque las líneas no aceptan `variant` y el movimiento manual lo ignora.

- [ ] **Step 3: Implementar servicios**

En `backend/apps/inventory/services.py`, actualiza `_normalize_purchase_lines`:

```python
def _normalize_purchase_lines(lines, company):
    if not lines:
        raise ValidationError({"lines": "Agrega al menos una línea."})
    seen, normalized = set(), []
    for raw in lines:
        product = ensure_company(raw["product"], company, "product")
        if not product.active:
            raise ValidationError({"lines": f"El producto {product.sku} está inactivo."})
        if product.kind != Product.Kind.STOCK:
            raise ValidationError({"lines": f"El objeto {product.sku} no maneja stock."})
        variant = ensure_variant(raw.get("variant"), product, company)
        quantity = _decimal(raw["quantity"])
        unit_cost = _decimal(raw.get("unit_cost", 0))
        if quantity <= 0:
            raise ValidationError({"lines": "Las cantidades deben ser mayores que cero."})
        if unit_cost < 0:
            raise ValidationError({"lines": "Los costos no pueden ser negativos."})
        key = (product.pk, variant.pk if variant is not None else None)
        if key in seen:
            raise ValidationError({"lines": "No repitas productos o variantes en las líneas."})
        seen.add(key)
        normalized.append({
            "product": product, "variant": variant, "quantity": quantity, "unit_cost": unit_cost,
        })
    return normalized
```

En `receive_purchase_order`, incluye la variante y evita pisar el costo del producto cuando la línea es de variante:

```python
        lines = list(current.lines.select_related("product", "variant").order_by("product_id"))
        for line in lines:
            record_movement(
                company=current.company, warehouse=current.warehouse, product=line.product,
                variant=line.variant,
                kind=InventoryMovement.Kind.PURCHASE_RECEIPT,
                direction=InventoryMovement.Direction.IN, quantity=line.quantity,
                unit_cost=line.unit_cost, reference_type="purchase_order",
                reference_id=current.id, note=f"Recepción {current.number}", actor=actor,
            )
            if line.variant_id is None and line.product.cost != line.unit_cost:
                line.product.cost = line.unit_cost
                line.product.save(update_fields=["cost", "updated_at"])
```

En `_normalize_transfer_lines` usa el mismo patrón que compras (sin costo) y devuelve `{"product", "variant", "quantity"}`. En `dispatch_transfer`, `complete_transfer` y la reversa de `cancel_transfer`, agrega `variant=line.variant` a `record_movement` y `select_related("product", "variant")`.

En `_normalize_stocktake_lines` agrega `variant = ensure_variant(raw.get("variant"), product, company)`, clave `(product.pk, variant.pk if variant else None)` y `{"product", "variant", "counted_quantity"}`. En `complete_stocktake`:

```python
        lines = list(current.lines.select_related("product", "variant").order_by("product_id"))
        for line in lines:
            balance = _locked_balance(
                current.company, current.warehouse, line.product, line.variant,
            )
```

y agrega `variant=line.variant` a `record_movement`.

- [ ] **Step 4: Implementar serializers**

En `backend/apps/inventory/serializers.py` agrega `variant` y campos derivados a las entradas y salidas:

```python
class PurchaseLineInputSerializer(RejectCompanyMixin, serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    variant = serializers.PrimaryKeyRelatedField(
        queryset=ProductVariant.objects.all(), required=False, allow_null=True,
    )
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    unit_cost = serializers.DecimalField(
        max_digits=14, decimal_places=4, min_value=Decimal("0"), required=False, default=Decimal("0"),
    )
```

En `PurchaseLineSerializer`, `TransferLineSerializer` y `StocktakeLineSerializer` agrega:

```python
    variant = serializers.UUIDField(source="variant_id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True, allow_null=True)
```

y sus nombres a `fields` (`"variant", "variant_name"`).

En `TransferLineInputSerializer` y `StocktakeLineInputSerializer` agrega la misma relación `variant` opcional que en compras.

- [ ] **Step 5: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_variant_flow_api -v 2`
Expected: PASS (4 tests).

---

### Task 5: Ventas por variante y desglose de IVA

**Files:**
- Modify: `backend/apps/inventory/models.py` (importa `tenant.TenantScopedModel` ya presente)
- Modify: `backend/apps/sales/models.py`
- Modify: `backend/apps/sales/services.py`
- Modify: `backend/apps/sales/serializers.py`
- Create: `backend/apps/sales/tests/test_sale_variants.py`
- Create (por `makemigrations`): `backend/apps/sales/migrations/0002_*.py`

**Interfaces:**
- Consume: `ProductVariant`, `ensure_variant`, `record_movement(variant=...)` (Tasks 1–2).
- Produce: `SaleLine.variant`, `SaleLine.variant_name`, `Sale.tax_breakdown` (`{"base": Decimal, "tax": Decimal}`), `SaleSerializer.tax_breakdown` (`{"base": "1000.00", "tax": "190.00"}`).

- [ ] **Step 1: Escribir la prueba que falla**

Crea `backend/apps/sales/tests/test_sale_variants.py`:

```python
from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from apps.inventory.models import ProductVariant, StockBalance
from apps.sales.tests.utils import SalesScenarioMixin


class SaleVariantTests(SalesScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario()
        self.product.tax_rate = Decimal("19.00")
        self.product.save(update_fields=["tax_rate"])
        self.variant = ProductVariant.objects.create(
            company=self.company, product=self.product, sku="SKU-1-RM",
            name="Rubio / M", attributes={"color": "Rubio"},
            price=Decimal("2380"), cost=Decimal("1200"),
        )
        self.client.post("/api/v1/inventory/movements/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
            "variant": str(self.variant.id), "kind": "entry", "quantity": "10",
            "unit_cost": "1200",
        }, format="json")

    def variant_sale(self, quantity="2", **overrides):
        return self.create_sale(lines=[{
            "product": str(self.product.id), "variant": str(self.variant.id),
            "quantity": quantity,
        }], **overrides)

    def test_sale_line_uses_variant_price_and_snapshot(self):
        response = self.variant_sale()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        line = response.data["lines"][0]
        self.assertEqual(line["unit_price"], "2380.00")
        self.assertEqual(line["variant_name"], "Rubio / M")
        self.assertEqual(line["sku"], "SKU-1-RM")
        self.assertEqual(response.data["total"], "4760.00")

    def test_completion_moves_the_variant_and_cancel_restores_it(self):
        sale = self.variant_sale().data
        cash = self.open_cash().data
        completed = self.client.post(f"/api/v1/sales/{sale['id']}/complete/", {
            "payments": [{
                "method": "cash", "amount": sale["total"],
                "cash_session": cash["id"],
            }],
        }, format="json")
        self.assertEqual(completed.status_code, status.HTTP_200_OK, completed.data)
        self.assertEqual(StockBalance.objects.get(variant=self.variant).quantity, Decimal("8"))

        self.client.post(f"/api/v1/sales/{sale['id']}/cancel/", {"reason": "Prueba"})
        self.assertEqual(StockBalance.objects.get(variant=self.variant).quantity, Decimal("10"))

    def test_two_variants_of_the_same_product_can_share_a_sale(self):
        second = ProductVariant.objects.create(
            company=self.company, product=self.product, sku="SKU-1-NEG",
            name="Negro / L", attributes={"color": "Negro"},
        )
        response = self.create_sale(lines=[
            {"product": str(self.product.id), "variant": str(self.variant.id), "quantity": "1"},
            {"product": str(self.product.id), "variant": str(second.id), "quantity": "1"},
        ])

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(len(response.data["lines"]), 2)

    def test_tax_breakdown_splits_included_vat(self):
        response = self.variant_sale(quantity="1")

        self.assertEqual(response.data["tax_breakdown"], {
            "base": "2000.00", "tax": "380.00",
        })
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.sales.tests.test_sale_variants -v 2`
Expected: FAIL porque `SaleLine` no acepta `variant` y `tax_breakdown` no existe.

- [ ] **Step 3: Implementar modelos de venta**

En `backend/apps/sales/models.py`, dentro de `Sale`, agrega la propiedad:

```python
    @property
    def tax_breakdown(self):
        base = Decimal("0")
        tax = Decimal("0")
        for line in self.lines.all():
            rate = line.product.tax_rate if line.product_id else Decimal("0")
            line_total = line.line_total
            line_base = (
                line_total / (Decimal("1") + rate / Decimal("100"))
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            base += line_base
            tax += line_total - line_base
        return {
            "base": base.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            "tax": tax.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        }
```

En `SaleLine` agrega:

```python
    variant = models.ForeignKey(
        "inventory.ProductVariant", null=True, blank=True,
        on_delete=models.PROTECT, related_name="sale_lines",
    )
    variant_name = models.CharField(max_length=160, blank=True)
```

y reemplaza la constraint `unique_product_per_sale` por:

```python
            models.UniqueConstraint(
                fields=["sale", "product"],
                condition=Q(product__isnull=False, variant__isnull=True),
                name="unique_product_without_variant_per_sale",
            ),
            models.UniqueConstraint(
                fields=["sale", "variant"], condition=Q(variant__isnull=False),
                name="unique_variant_per_sale",
            ),
```

- [ ] **Step 4: Implementar servicios de venta**

En `backend/apps/sales/services.py` importa `ensure_variant` desde `apps.inventory.services`. Reemplaza el bloque de producto en `_normalize_sale_lines`:

```python
        if product is not None:
            _ensure_company(product, company, "product")
            if not product.active:
                raise ValidationError({"lines": f"El producto {product.sku} está inactivo."})
            if product.kind != "stock":
                raise ValidationError({"lines": f"El objeto {product.sku} no maneja stock."})
            variant = ensure_variant(raw.get("variant"), product, company)
            if variant is not None:
                key = ("variant", variant.pk)
                default_price = variant.effective_price
                description = f"{product.name} · {variant.name}"
                sku = variant.sku
            else:
                key = ("product", product.pk)
                default_price = product.price
                description = product.name
                sku = product.sku
            price = raw.get("unit_price")
            price = default_price if price is None else _decimal(price)
            entry = {
                "kind": SaleLine.Kind.PRODUCT, "product": product, "variant": variant,
                "variant_name": variant.name if variant is not None else "",
                "service": None, "description": description, "sku": sku,
            }
```

En la rama de servicio agrega `"variant": None, "variant_name": ""` y rechaza variante:

```python
        else:
            _ensure_company(service, company, "service")
            if raw.get("variant") is not None:
                raise ValidationError({"lines": "Un servicio no admite variantes."})
```

En `complete_sale`, `select_related("product", "variant")` y agrega `variant=line.variant` a `record_movement`. En `cancel_sale` haz lo mismo en el listado y en el movimiento de anulación.

- [ ] **Step 5: Implementar serializer y migración**

En `backend/apps/sales/serializers.py` agrega a `SaleLineSerializer`:

```python
    variant = serializers.UUIDField(source="variant_id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(read_only=True)
```

y sus nombres a `fields`. En `SaleSerializer` agrega:

```python
    tax_breakdown = serializers.SerializerMethodField()

    def get_tax_breakdown(self, obj):
        breakdown = obj.tax_breakdown
        return {"base": f"{breakdown['base']:.2f}", "tax": f"{breakdown['tax']:.2f}"}
```

y `"tax_breakdown"` a `fields` (después de `"total"`). En `SaleLineInputSerializer` agrega:

```python
    variant = serializers.PrimaryKeyRelatedField(
        queryset=ProductVariant.objects.all(), required=False, allow_null=True,
    )
```

con `from apps.inventory.models import Product, ProductVariant, Warehouse`.

Run: `cd backend && python manage.py makemigrations sales`
Expected: crea `apps/sales/migrations/0002_*.py`.

- [ ] **Step 6: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.sales.tests.test_sale_variants -v 2`
Expected: PASS (4 tests).

---

### Task 6: Existencias con disponible, mínimo/máximo y alerta efectiva

**Files:**
- Modify: `backend/apps/inventory/serializers.py`
- Modify: `backend/apps/inventory/views.py`
- Create: `backend/apps/inventory/tests/test_stock_availability.py`
- Modify: `backend/apps/mobile/push.py`
- Modify: `backend/apps/mobile/tests/test_notifications.py`

**Interfaces:**
- Consume: `Product.stock_alert_threshold`, `InventoryMovement.variant` (Tasks 1–2).
- Produce: `StockBalanceSerializer` con `variant`, `variant_name`, `reserved`, `available`, `min_stock`, `max_stock`, `low_stock`; `below_reorder` con umbral efectivo; push con umbral efectivo y variante.

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `backend/apps/inventory/tests/test_stock_availability.py`:

```python
from decimal import Decimal

from rest_framework import status
from rest_framework.test import APITestCase

from apps.inventory.models import ProductVariant
from apps.inventory.tests.utils import InventoryScenarioMixin


class StockAvailabilityTests(InventoryScenarioMixin, APITestCase):
    def setUp(self):
        self.build_scenario()

    def test_stock_payload_includes_reserved_available_and_limits(self):
        self.product.min_stock = Decimal("2")
        self.product.max_stock = Decimal("20")
        self.product.save(update_fields=["min_stock", "max_stock"])
        variant = ProductVariant.objects.create(
            company=self.company, product=self.product, sku="VAR-1", name="Rubio / M",
        )
        self.client.post("/api/v1/inventory/movements/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
            "variant": str(variant.id), "kind": "entry", "quantity": "3",
        }, format="json")

        response = self.client.get("/api/v1/inventory/stock/", {"product": str(self.product.id)})

        row = response.data["results"][0]
        self.assertEqual(row["variant"], str(variant.id))
        self.assertEqual(row["variant_name"], "Rubio / M")
        self.assertEqual(row["quantity"], "3.000")
        self.assertEqual(row["reserved"], "0.000")
        self.assertEqual(row["available"], "3.000")
        self.assertEqual(row["min_stock"], "2.000")
        self.assertEqual(row["max_stock"], "20.000")
        self.assertFalse(row["low_stock"])

    def test_below_reorder_prefers_min_stock(self):
        self.product.reorder_point = Decimal("5")
        self.product.min_stock = Decimal("1")
        self.product.save(update_fields=["reorder_point", "min_stock"])
        self.entry(quantity="2")

        response = self.client.get("/api/v1/inventory/stock/", {"below_reorder": "true"})

        self.assertEqual(response.data["results"], [])

    def test_below_reorder_falls_back_to_reorder_point(self):
        self.entry(quantity="3")

        response = self.client.get("/api/v1/inventory/stock/", {"below_reorder": "true"})

        self.assertEqual([row["product_sku"] for row in response.data["results"]], ["SKU-1"])
```

En `backend/apps/mobile/tests/test_notifications.py`, agrega este test a `MobileNotificationTests`:

```python
    def test_low_stock_push_uses_min_stock_when_defined(self):
        warehouse = Warehouse.objects.create(
            company=self.company, name="Bodega mínimos", code="BMIN",
        )
        product = Product.objects.create(
            company=self.company, sku="SKU-MIN", name="Tinte",
            reorder_point=Decimal("0"), min_stock=Decimal("1"),
            cost=Decimal("100"), price=Decimal("200"),
        )
        from apps.inventory.models import StockBalance

        StockBalance.objects.create(
            company=self.company, warehouse=warehouse, product=product,
            quantity=Decimal("5"), average_cost=Decimal("100"),
        )
        with self.captureOnCommitCallbacks(execute=True):
            create_manual_movement(
                company=self.company, warehouse=warehouse, product=product,
                kind="exit", quantity=Decimal("4"), actor=self.owner,
            )

        message = PushMessage.objects.get(
            company=self.company, kind=PushMessage.Kind.LOW_STOCK,
        )
        self.assertIn("SKU-MIN", message.body)
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_stock_availability apps.mobile.tests.test_notifications.MobileNotificationTests.test_low_stock_push_uses_min_stock_when_defined -v 2`
Expected: FAIL por campos `reserved`/`available` ausentes y porque el push con `reorder_point=0` no se dispara.

- [ ] **Step 3: Implementar el serializer de stock**

En `backend/apps/inventory/serializers.py` reemplaza `StockBalanceSerializer` por:

```python
class StockBalanceSerializer(serializers.ModelSerializer):
    company = serializers.UUIDField(source="company_id", read_only=True)
    warehouse = serializers.UUIDField(source="warehouse_id", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    product = serializers.UUIDField(source="product_id", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    variant = serializers.UUIDField(source="variant_id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True, allow_null=True)
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    average_cost = serializers.DecimalField(max_digits=14, decimal_places=4, read_only=True)
    value = serializers.DecimalField(max_digits=18, decimal_places=4, read_only=True)
    reserved = serializers.SerializerMethodField()
    available = serializers.SerializerMethodField()
    min_stock = serializers.SerializerMethodField()
    max_stock = serializers.SerializerMethodField()
    low_stock = serializers.SerializerMethodField()

    class Meta:
        model = StockBalance
        fields = ["id", "company", "warehouse", "warehouse_name", "product", "product_name",
                  "product_sku", "variant", "variant_name", "quantity", "average_cost", "value",
                  "reserved", "available", "min_stock", "max_stock", "low_stock", "updated_at"]
        read_only_fields = fields

    def get_reserved(self, obj):
        return "0.000"

    def get_available(self, obj):
        return f"{obj.quantity:.3f}"

    def get_min_stock(self, obj):
        return f"{obj.product.stock_alert_threshold:.3f}"

    def get_max_stock(self, obj):
        return f"{obj.product.max_stock:.3f}" if obj.product.max_stock is not None else None

    def get_low_stock(self, obj):
        threshold = obj.product.stock_alert_threshold
        return bool(threshold) and obj.quantity <= threshold
```

- [ ] **Step 4: Implementar el filtro y cargar la variante**

En `backend/apps/inventory/views.py`, en `StockBalanceViewSet.queryset_for_tenant` cambia el `select_related` y el filtro:

```python
        queryset = (StockBalance.objects.filter(company=tenant)
                    .select_related("warehouse", "product", "variant"))
```

```python
        if self.request.query_params.get("below_reorder") in {"true", "1"}:
            queryset = queryset.filter(
                Q(product__min_stock__isnull=False, quantity__lte=F("product__min_stock"))
                | Q(
                    product__min_stock__isnull=True,
                    product__reorder_point__gt=0,
                    quantity__lte=F("product__reorder_point"),
                )
            )
```

- [ ] **Step 5: Actualizar el push**

En `backend/apps/mobile/push.py` reemplaza `push_low_stock_event` por:

```python
def push_low_stock_event(movement):
    product = movement.product
    threshold = product.stock_alert_threshold
    if not threshold or movement.balance_after > threshold:
        return
    recipients = (
        movement.company.memberships
        .filter(active=True)
        .select_related("user")
        .order_by("user_id")
    )
    variant = movement.variant
    label = f"{product.name} · {variant.name}" if variant is not None else product.name
    data = {
        "type": PushMessage.Kind.LOW_STOCK,
        "product_id": str(product.id),
        "variant_id": str(variant.id) if variant is not None else None,
        "warehouse_id": str(movement.warehouse_id),
        "balance": str(movement.balance_after),
        "reorder_point": str(threshold),
    }
    title = f"Stock bajo · {label}"
    body = (
        f"{variant.sku if variant is not None else product.sku} quedó en "
        f"{movement.balance_after} unidades en {movement.warehouse.name} "
        f"(mínimo {threshold})."
    )
    for membership in recipients:
        if not has_tenant_permission(membership, "inventory.write"):
            continue
        enqueue_push(
            company=movement.company, user=membership.user,
            kind=PushMessage.Kind.LOW_STOCK, title=title, body=body, data=data,
        )
```

- [ ] **Step 6: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_stock_availability apps.mobile.tests.test_notifications -v 2`
Expected: PASS.

---

### Task 7: Sync móvil y operaciones con variante

**Files:**
- Modify: `backend/apps/mobile/sync.py`
- Modify: `backend/apps/inventory/serializers.py` (`ManualMovementSerializer`)
- Modify: `backend/apps/mobile/operations.py`
- Modify: `backend/apps/mobile/tests/test_inventory_mobile.py`
- Modify: `backend/apps/mobile/tests/test_sync.py`

**Interfaces:**
- Consume: `ProductVariantSerializer`, `StockBalanceSerializer` (Tasks 3 y 6).
- Produce: recurso `product_variants` en bootstrap/sync; `inventory.movement` con `variant`.

- [ ] **Step 1: Escribir las pruebas que fallan**

En `backend/apps/mobile/tests/test_inventory_mobile.py`, cambia la tupla del bootstrap y agrega la prueba de variante:

```python
        for resource in ("categories", "suppliers", "documents", "products", "product_variants"):
            self.assertIn(resource, response.data["sync_resources"])
```

```python
    def test_variants_sync_and_movement_with_variant(self):
        from decimal import Decimal

        from apps.inventory.models import ProductVariant, StockBalance

        variant = ProductVariant.objects.create(
            company=self.company, product=self.product, sku="VAR-1", name="Rubio / M",
        )
        synced = self.client.get("/api/v1/mobile/sync/product_variants/")
        self.assertEqual(synced.status_code, status.HTTP_200_OK)
        self.assertEqual([row["sku"] for row in synced.data["results"]], ["VAR-1"])

        response = self.client.post("/api/v1/mobile/operations/", {
            "operations": [{
                "client_id": "33333333-3333-4333-8333-333333333333",
                "type": "inventory.movement",
                "payload": {
                    "warehouse": str(self.warehouse.id), "product": str(self.product.id),
                    "variant": str(variant.id), "kind": "entry", "quantity": "2",
                },
            }],
        }, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["results"][0]["status"], "applied")
        self.assertEqual(
            response.data["results"][0]["data"]["variant"], str(variant.id),
        )
        self.assertEqual(
            StockBalance.objects.get(variant=variant).quantity, Decimal("2"),
        )
```

En `backend/apps/mobile/tests/test_sync.py` agrega:

```python
    def test_variant_stock_rows_are_tenant_scoped(self):
        from apps.inventory.models import ProductVariant

        variant = ProductVariant.objects.create(
            company=self.company, product=self.product, sku="SKU-1-V", name="Variante",
        )
        self.client.post("/api/v1/inventory/movements/", {
            "warehouse": str(self.warehouse.id), "product": str(self.product.id),
            "variant": str(variant.id), "kind": "entry", "quantity": "2",
        }, format="json")

        response = self.client.get("/api/v1/mobile/sync/stock/")

        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        row = response.data["results"][0]
        self.assertEqual(row["variant"], str(variant.id))
        self.assertEqual(row["available"], "2.000")
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.mobile.tests.test_inventory_mobile apps.mobile.tests.test_sync -v 2`
Expected: FAIL por recurso `product_variants` inexistente y `variant` no aceptado.

- [ ] **Step 3: Implementar el recurso de sync**

En `backend/apps/mobile/sync.py` agrega `ProductVariant` al import de modelos y `ProductVariantSerializer` al de serializers, y registra:

```python
    "product_variants": SyncResource(
        ProductVariant, ProductVariantSerializer, ("inventory.read",), feature="inventory",
        select_related=("product",),
    ),
```

En `stock` y `movements` agrega `"variant"` a `select_related`.

- [ ] **Step 4: Implementar la operación con variante**

En `backend/apps/inventory/serializers.py`, agrega `ProductVariant` al import de `.models` y en `ManualMovementSerializer` agrega el campo:

```python
    variant = serializers.PrimaryKeyRelatedField(
        queryset=ProductVariant.objects.all(), required=False, allow_null=True,
    )
```

Después de las dos líneas `_ensure_company(...)` del `validate` existente (la variable `company` ya está definida con `request_tenant`), agrega:

```python
        variant = attrs.get("variant")
        if variant is not None:
            _ensure_company(variant, company, "variant")
            if variant.product_id != attrs["product"].id:
                raise serializers.ValidationError(
                    {"variant": "La variante no pertenece al producto."}
                )
```

En `backend/apps/mobile/operations.py`, en `_inventory_movement` pasa la variante:

```python
        company=company, warehouse=warehouse, product=data["product"],
        variant=data.get("variant"),
        kind=data["kind"], quantity=data["quantity"],
```

- [ ] **Step 5: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.mobile.tests.test_inventory_mobile apps.mobile.tests.test_sync -v 2`
Expected: PASS.

- [ ] **Step 6: Checkpoint backend**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory apps.sales apps.mobile -v 1`
Expected: toda la suite de inventario, ventas y móvil en OK. Resumir a Carlos y esperar OK antes de la fase web.

---

# Fase 2 — Web

### Task 8: Tipos, API y query keys de catálogo, variantes, bodegas y stock

**Files:**
- Modify: `web/src/api/inventory.ts`
- Modify: `web/src/api/queryKeys.ts`
- Create: `web/src/api/inventory.test.ts`

**Interfaces:**
- Produce: `InventoryProduct` con campos nuevos, `ProductInput`, `ProductVariant`, `VariantInput`, `InventoryWarehouse`, `InventoryStockRow`, `StockListParams`; `createInventoryApi` con `listProducts`, `createProduct`, `updateProduct`, `listVariants`, `createVariant`, `updateVariant`, `deleteVariant`, `listWarehouses`, `listStock`; `queryKeys.inventoryVariants/inventoryWarehouses/inventoryStock`.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `web/src/api/inventory.test.ts`:

```ts
import { describe, expect, test, vi } from 'vitest';

import type { ApiClient } from './client';
import { createInventoryApi } from './inventory';

function fakeClient() {
  const calls: { method: string; path: string; payload?: unknown }[] = [];
  const client = {
    get: vi.fn(async (path: string, params?: unknown) => {
      calls.push({ method: 'get', path, payload: params });
      return { results: [], count: 0, next: null, previous: null } as never;
    }),
    post: vi.fn(async (path: string, body?: unknown) => {
      calls.push({ method: 'post', path, payload: body });
      return {} as never;
    }),
    patch: vi.fn(async (path: string, body?: unknown) => {
      calls.push({ method: 'patch', path, payload: body });
      return {} as never;
    }),
    delete: vi.fn(async (path: string) => {
      calls.push({ method: 'delete', path });
      return undefined as never;
    }),
    download: vi.fn(),
  } as unknown as ApiClient;
  return { client, calls };
}

describe('inventory api', () => {
  test('lista productos con kind stock por defecto', async () => {
    const { client, calls } = fakeClient();
    await createInventoryApi(client).listProducts({ search: 'tinte' });
    expect(calls[0]).toEqual({
      method: 'get',
      path: '/api/v1/inventory/products/',
      payload: { search: 'tinte', kind: 'stock' },
    });
  });

  test('crea y edita variantes en la ruta anidada', async () => {
    const { client, calls } = fakeClient();
    const api = createInventoryApi(client);
    await api.createVariant('product-1', {
      name: 'Rubio / M', sku: 'SKU-RM', attributes: {}, active: true,
    });
    await api.updateVariant('product-1', 'variant-1', { active: false });
    await api.deleteVariant('product-1', 'variant-1');

    expect(calls.map((call) => `${call.method} ${call.path}`)).toEqual([
      'post /api/v1/inventory/products/product-1/variants/',
      'patch /api/v1/inventory/products/product-1/variants/variant-1/',
      'delete /api/v1/inventory/products/product-1/variants/variant-1/',
    ]);
  });

  test('consulta stock con filtros y bodegas', async () => {
    const { client, calls } = fakeClient();
    const api = createInventoryApi(client);
    await api.listStock({ below_reorder: true, warehouse: 'w1' });
    await api.listWarehouses();

    expect(calls[0].path).toBe('/api/v1/inventory/stock/');
    expect(calls[0].payload).toEqual({ below_reorder: true, warehouse: 'w1' });
    expect(calls[1].path).toBe('/api/v1/inventory/warehouses/');
  });
});
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `cd web && npx vitest run src/api/inventory.test.ts`
Expected: FAIL de TypeScript porque `listProducts`/`createVariant`/`listStock` no existen.

- [ ] **Step 3: Implementar tipos y llamadas**

Modifica `web/src/api/inventory.ts` conservando `AssetListParams`, `DocumentListParams` y los métodos `listAssets`, `listDocuments`, `downloadDocument` y `productPhoto` actuales (los usa la pestaña Objetos/Archivos). El archivo queda así:

```ts
import type { ApiClient } from './client';
import type { Paginated, UUID } from './types';

export type AssetStatus = 'available' | 'assigned' | 'maintenance' | 'retired';
export type ProductKind = 'stock' | 'asset';

export type InventoryProduct = {
  id: UUID;
  company: UUID;
  kind: ProductKind;
  kind_display: string;
  status: AssetStatus;
  status_display: string;
  sku: string;
  name: string;
  description: string;
  category: UUID | null;
  category_name: string | null;
  unit: string;
  unit_display: string;
  cost: string;
  price: string;
  reorder_point: string;
  brand: string;
  tax_rate: string;
  min_stock: string | null;
  max_stock: string | null;
  track_batches: boolean;
  track_serials: boolean;
  barcode: string;
  branch: UUID | null;
  branch_name: string | null;
  assigned_worker: UUID | null;
  assigned_worker_name: string;
  serial_number: string;
  internal_code: string;
  quantity: number;
  purchase_date: string | null;
  supplier: UUID | null;
  supplier_name: string | null;
  warranty_until: string | null;
  notes: string;
  photo_url: string;
  photo_content_type: string;
  photo_size: number;
  active: boolean;
  created_at: string;
  updated_at: string;
};

export type ProductInput = {
  name: string;
  sku: string;
  description: string;
  unit: string;
  cost: string;
  price: string;
  reorder_point: string;
  brand: string;
  tax_rate: string;
  min_stock: string | null;
  max_stock: string | null;
  track_batches: boolean;
  track_serials: boolean;
  barcode: string;
  active: boolean;
};

export type ProductVariant = {
  id: UUID;
  company: UUID;
  product: UUID;
  name: string;
  attributes: Record<string, string>;
  sku: string;
  barcode: string;
  price: string | null;
  cost: string | null;
  effective_price: string;
  effective_cost: string;
  active: boolean;
  created_at: string;
  updated_at: string;
};

export type VariantInput = {
  name: string;
  sku: string;
  attributes: Record<string, string>;
  barcode: string;
  price: string | null;
  cost: string | null;
  active: boolean;
};

export type InventoryWarehouse = {
  id: UUID;
  name: string;
  code: string;
  branch: UUID | null;
  active: boolean;
};

export type InventoryStockRow = {
  id: UUID;
  warehouse: UUID;
  warehouse_name: string;
  product: UUID;
  product_name: string;
  product_sku: string;
  variant: UUID | null;
  variant_name: string | null;
  quantity: string;
  average_cost: string;
  value: string;
  reserved: string;
  available: string;
  min_stock: string;
  max_stock: string | null;
  low_stock: boolean;
};

export type ProductListParams = {
  search?: string;
  brand?: string;
  kind?: ProductKind;
  status?: AssetStatus;
  branch?: UUID;
  active?: boolean;
  has_variants?: boolean;
  low_stock?: boolean;
  page?: number;
};

export type StockListParams = {
  search?: string;
  warehouse?: UUID;
  product?: UUID;
  below_reorder?: boolean;
  positive?: boolean;
  page?: number;
};

export type AssetListParams = {
  search?: string;
  branch?: UUID;
  status?: AssetStatus;
  active?: boolean;
  page?: number;
};

export type InventoryDocument = {
  id: UUID;
  company: UUID;
  client_id: UUID | null;
  name: string;
  original_name: string;
  content_type: string;
  size: number;
  product: UUID | null;
  product_name: string | null;
  product_sku: string | null;
  uploaded_by_email: string | null;
  download_url: string;
  created_at: string;
  updated_at: string;
};

export type DocumentListParams = {
  search?: string;
  linked?: boolean;
  product?: UUID;
  page?: number;
};

export const inventoryApi = {
  listProducts: (client: ApiClient, params: ProductListParams = {}) =>
    client.get<Paginated<InventoryProduct>>('/api/v1/inventory/products/', {
      kind: 'stock',
      ...params,
    }),
  createProduct: (client: ApiClient, input: ProductInput) =>
    client.post<InventoryProduct>('/api/v1/inventory/products/', input),
  updateProduct: (client: ApiClient, id: UUID, input: Partial<ProductInput>) =>
    client.patch<InventoryProduct>(`/api/v1/inventory/products/${id}/`, input),
  listVariants: (client: ApiClient, productId: UUID) =>
    client.get<ProductVariant[]>(`/api/v1/inventory/products/${productId}/variants/`),
  createVariant: (client: ApiClient, productId: UUID, input: VariantInput) =>
    client.post<ProductVariant>(`/api/v1/inventory/products/${productId}/variants/`, input),
  updateVariant: (client: ApiClient, productId: UUID, variantId: UUID, input: Partial<VariantInput>) =>
    client.patch<ProductVariant>(
      `/api/v1/inventory/products/${productId}/variants/${variantId}/`,
      input,
    ),
  deleteVariant: (client: ApiClient, productId: UUID, variantId: UUID) =>
    client.delete(`/api/v1/inventory/products/${productId}/variants/${variantId}/`),
  listWarehouses: (client: ApiClient) =>
    client.get<Paginated<InventoryWarehouse>>('/api/v1/inventory/warehouses/', {
      active: true,
    }),
  listStock: (client: ApiClient, params: StockListParams = {}) =>
    client.get<Paginated<InventoryStockRow>>('/api/v1/inventory/stock/', { ...params }),
};

export function createInventoryApi(client: ApiClient) {
  return {
    listProducts: (params: ProductListParams = {}) =>
      inventoryApi.listProducts(client, params),
    createProduct: (input: ProductInput) => inventoryApi.createProduct(client, input),
    updateProduct: (id: UUID, input: Partial<ProductInput>) =>
      inventoryApi.updateProduct(client, id, input),
    listVariants: (productId: UUID) => inventoryApi.listVariants(client, productId),
    createVariant: (productId: UUID, input: VariantInput) =>
      inventoryApi.createVariant(client, productId, input),
    updateVariant: (productId: UUID, variantId: UUID, input: Partial<VariantInput>) =>
      inventoryApi.updateVariant(client, productId, variantId, input),
    deleteVariant: (productId: UUID, variantId: UUID) =>
      inventoryApi.deleteVariant(client, productId, variantId),
    listWarehouses: () => inventoryApi.listWarehouses(client),
    listStock: (params: StockListParams = {}) => inventoryApi.listStock(client, params),
    listAssets: (params: { search?: string; branch?: UUID; status?: AssetStatus; active?: boolean; page?: number } = {}) =>
      client.get<Paginated<InventoryProduct>>('/api/v1/inventory/products/', {
        ...params,
        kind: 'asset',
      }),
    listDocuments: (params: DocumentListParams = {}) =>
      client.get<Paginated<InventoryDocument>>('/api/v1/inventory/documents/', { ...params }),
    downloadDocument: (file: Pick<InventoryDocument, 'download_url'>) =>
      client.download(file.download_url),
    productPhoto: (path: string) => client.download(path),
  };
}

export type InventoryApi = ReturnType<typeof createInventoryApi>;
```

- [ ] **Step 4: Actualizar query keys**

En `web/src/api/queryKeys.ts` actualiza el import y agrega:

```ts
import type {
  AssetListParams, DocumentListParams, ProductListParams, StockListParams,
} from './inventory';
```

```ts
  inventoryProducts: (companyId: UUID, params: ProductListParams | AssetListParams) =>
    list('inventory-products', companyId, params),
```

y después de `inventoryPhoto`:

```ts
  inventoryVariants: (companyId: UUID, productId: UUID) =>
    ['inventory-variants', companyId, productId] as const,
  inventoryWarehouses: (companyId: UUID) =>
    ['inventory-warehouses', companyId] as const,
  inventoryStock: (companyId: UUID, params: StockListParams) =>
    list('inventory-stock', companyId, params),
```

- [ ] **Step 5: Correr la prueba y el typecheck**

Run: `cd web && npx vitest run src/api/inventory.test.ts && npx tsc --noEmit`
Expected: PASS y sin errores de tipos en `inventory.ts`/`queryKeys.ts`.

---

### Task 9: Pestaña Catálogo con formulario de producto y gestor de variantes

**Files:**
- Create: `web/src/features/inventory/InventoryCatalogTab.tsx`
- Create: `web/src/features/inventory/InventoryCatalogTab.test.tsx`

**Interfaces:**
- Consume: `inventoryApi`, `queryKeys.inventoryProducts/inventoryVariants`, `useAuth().can('inventory.write')` (Task 8).
- Produce: `<InventoryCatalogTab />` con tabla de insumos, diálogo «Nuevo/Editar producto» y diálogo «Variantes».

- [ ] **Step 1: Escribir la prueba que falla**

Crea `web/src/features/inventory/InventoryCatalogTab.test.tsx`:

```tsx
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { InventoryProduct, ProductVariant } from '../../api/inventory';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue, makeBootstrap } from '../../test/factories';
import { server } from '../../test/server';
import { InventoryCatalogTab } from './InventoryCatalogTab';

const product: InventoryProduct = {
  id: 'product-1', company: 'company-a', kind: 'stock', kind_display: 'Insumo con stock',
  status: 'available', status_display: 'Disponible', sku: 'SKU-1', name: 'Tinte',
  description: '', category: null, category_name: null, unit: 'unit', unit_display: 'Unidad',
  cost: '1000.00', price: '2380.00', reorder_point: '5.000', brand: 'Marca Sur',
  tax_rate: '19.00', min_stock: '2.000', max_stock: '40.000', track_batches: false,
  track_serials: false, barcode: '', branch: null, branch_name: null, assigned_worker: null,
  assigned_worker_name: '', serial_number: '', internal_code: '', quantity: 1, purchase_date: null,
  supplier: null, supplier_name: null, warranty_until: null, notes: '', photo_url: '',
  photo_content_type: '', photo_size: 0, active: true,
  created_at: '2026-11-30T12:00:00Z', updated_at: '2026-11-30T12:00:00Z',
};

const variant: ProductVariant = {
  id: 'variant-1', company: 'company-a', product: 'product-1', name: 'Rubio / M',
  attributes: { color: 'Rubio' }, sku: 'SKU-1-RM', barcode: '', price: '2500.00',
  cost: null, effective_price: '2500.00', effective_cost: '1000.0000', active: true,
  created_at: '2026-11-30T12:00:00Z', updated_at: '2026-11-30T12:00:00Z',
};

function auth() {
  const base = makeBootstrap();
  return makeAuthValue({
    bootstrap: makeBootstrap({
      permissions: ['inventory.read', 'inventory.write'],
      features: { ...base.features, inventory: true },
      modules: { ...base.modules, inventory: true },
    }),
  });
}

function renderTab() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider value={auth()}>
      <QueryClientProvider client={client}>
        <InventoryCatalogTab />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

describe('InventoryCatalogTab', () => {
  test('lista insumos con marca, IVA y mínimos', async () => {
    server.use(http.get('http://api.test/api/v1/inventory/products/', () =>
      HttpResponse.json({ count: 1, next: null, previous: null, results: [product] })));

    renderTab();

    const row = await screen.findByRole('row', { name: /Tinte/ });
    expect(within(row).getByText('Marca Sur')).toBeInTheDocument();
    expect(within(row).getByText('19 %')).toBeInTheDocument();
    expect(within(row).getByText('2 / 40')).toBeInTheDocument();
  });

  test('crea un producto con IVA y stock mínimo', async () => {
    let body: Record<string, unknown> | undefined;
    server.use(
      http.get('http://api.test/api/v1/inventory/products/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [product] })),
      http.post('http://api.test/api/v1/inventory/products/', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ ...product, id: 'product-2', name: 'Brillo' }, { status: 201 });
      }),
    );
    renderTab();

    await userEvent.click(await screen.findByRole('button', { name: 'Nuevo producto' }));
    await userEvent.type(screen.getByLabelText('Nombre'), 'Brillo');
    await userEvent.type(screen.getByLabelText('SKU'), 'SKU-B');
    await userEvent.clear(screen.getByLabelText('Precio'));
    await userEvent.type(screen.getByLabelText('Precio'), '5000');
    await userEvent.type(screen.getByLabelText('Marca'), 'Norte');
    await userEvent.type(screen.getByLabelText('Stock mínimo'), '3');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar producto' }));

    await waitFor(() => expect(body).toBeDefined());
    expect(body).toMatchObject({
      name: 'Brillo', sku: 'SKU-B', brand: 'Norte', price: '5000',
      tax_rate: '19.00', min_stock: '3',
    });
  });

  test('agrega una variante al producto', async () => {
    let body: Record<string, unknown> | undefined;
    server.use(
      http.get('http://api.test/api/v1/inventory/products/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [product] })),
      http.get('http://api.test/api/v1/inventory/products/product-1/variants/', () =>
        HttpResponse.json([])),
      http.post('http://api.test/api/v1/inventory/products/product-1/variants/', async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json(variant, { status: 201 });
      }),
    );
    renderTab();

    await userEvent.click(await screen.findByRole('button', { name: 'Variantes de Tinte' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Nueva variante' }));
    await userEvent.type(screen.getByLabelText('Nombre de la variante'), 'Rubio / M');
    await userEvent.type(screen.getByLabelText('SKU de la variante'), 'SKU-1-RM');
    await userEvent.type(screen.getByLabelText('Atributos'), 'color=Rubio');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar variante' }));

    await waitFor(() => expect(body).toBeDefined());
    expect(body).toMatchObject({
      name: 'Rubio / M', sku: 'SKU-1-RM', attributes: { color: 'Rubio' },
    });
  });
});
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `cd web && npx vitest run src/features/inventory/InventoryCatalogTab.test.tsx`
Expected: FAIL porque el módulo no existe.

- [ ] **Step 3: Implementar la pestaña**

Crea `web/src/features/inventory/InventoryCatalogTab.tsx`:

```tsx
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import type { Resolver } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';

import { ApiError } from '../../api/client';
import type {
  InventoryProduct, ProductInput, ProductVariant, VariantInput,
} from '../../api/inventory';
import { queryKeys } from '../../api/queryKeys';
import { inventoryApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, FormRow, Input } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatMoney, formatPercent } from '../../lib/format';
import { useDebouncedValue } from '../../lib/useDebouncedValue';

const money = z.string().trim().regex(/^\d+(\.\d{1,2})?$/, 'Usa un monto como 12000 o 12000.50.');
const quantity = z.string().trim().regex(/^\d+(\.\d{1,3})?$/, 'Usa una cantidad como 2 o 2.500.');

const productSchema = z.object({
  name: z.string().trim().min(2, 'Ingresa al menos 2 caracteres.').max(180, 'Máximo 180 caracteres.'),
  sku: z.string().trim().min(1, 'El SKU es obligatorio.').max(64, 'Máximo 64 caracteres.'),
  brand: z.string().trim().max(120, 'Máximo 120 caracteres.'),
  price: money,
  cost: money,
  tax_rate: z.string().trim().regex(/^\d{1,3}(\.\d{1,2})?$/, 'Usa una tasa como 19 o 19.00.'),
  min_stock: z.union([z.literal(''), quantity]),
  max_stock: z.union([z.literal(''), quantity]),
  reorder_point: quantity,
  barcode: z.string().trim().max(64, 'Máximo 64 caracteres.'),
  active: z.boolean(),
});

type ProductFormValues = z.infer<typeof productSchema>;

const variantSchema = z.object({
  name: z.string().trim().min(2, 'Ingresa al menos 2 caracteres.').max(120, 'Máximo 120 caracteres.'),
  sku: z.string().trim().min(1, 'El SKU es obligatorio.').max(64, 'Máximo 64 caracteres.'),
  attributes: z.string().trim(),
  price: z.union([z.literal(''), money]),
  cost: z.union([z.literal(''), money]),
  active: z.boolean(),
});

type VariantFormValues = z.infer<typeof variantSchema>;

function parseAttributes(text: string): Record<string, string> {
  return Object.fromEntries(
    text
      .split(',')
      .map((entry) => entry.split('='))
      .filter(([key, value]) => key?.trim() && value !== undefined)
      .map(([key, value]) => [key.trim(), value.trim()]),
  );
}

function productValues(product: InventoryProduct | null): ProductFormValues {
  return {
    name: product?.name ?? '',
    sku: product?.sku ?? '',
    brand: product?.brand ?? '',
    price: product?.price ?? '0',
    cost: product?.cost ?? '0',
    tax_rate: product?.tax_rate ?? '19.00',
    min_stock: product?.min_stock ?? '',
    max_stock: product?.max_stock ?? '',
    reorder_point: product?.reorder_point ?? '0',
    barcode: product?.barcode ?? '',
    active: product?.active ?? true,
  };
}

function ProductFormDialog({
  open, product, onOpenChange, onSaved,
}: {
  open: boolean;
  product: InventoryProduct | null;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}) {
  const {
    register, handleSubmit, formState: { errors },
  } = useForm<ProductFormValues>({
    resolver: zodResolver(productSchema) as Resolver<ProductFormValues>,
    defaultValues: productValues(product),
  });
  const mutation = useMutation({
    mutationFn: (input: ProductInput) =>
      product ? inventoryApi.updateProduct(product.id, input) : inventoryApi.createProduct(input),
    onSuccess: () => {
      onSaved();
      onOpenChange(false);
    },
  });

  const onSubmit = handleSubmit((values) => {
    mutation.mutate({
      name: values.name,
      sku: values.sku,
      description: product?.description ?? '',
      unit: product?.unit ?? 'unit',
      cost: values.cost,
      price: values.price,
      reorder_point: values.reorder_point,
      brand: values.brand,
      tax_rate: values.tax_rate,
      min_stock: values.min_stock || null,
      max_stock: values.max_stock || null,
      track_batches: product?.track_batches ?? false,
      track_serials: product?.track_serials ?? false,
      barcode: values.barcode,
      active: values.active,
    });
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={product ? 'Editar producto' : 'Nuevo producto'} wide>
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {mutation.error ? (
          <ErrorBanner
            message={mutation.error instanceof ApiError ? mutation.error.message : 'No se pudo guardar el producto.'}
          />
        ) : null}
        <FormRow>
          <Field label="Nombre" htmlFor="catalog-name" error={errors.name?.message}>
            <Input id="catalog-name" {...register('name')} />
          </Field>
          <Field label="SKU" htmlFor="catalog-sku" error={errors.sku?.message}>
            <Input id="catalog-sku" {...register('sku')} />
          </Field>
        </FormRow>
        <FormRow>
          <Field label="Marca" htmlFor="catalog-brand" error={errors.brand?.message}>
            <Input id="catalog-brand" {...register('brand')} />
          </Field>
          <Field label="Código de barras" htmlFor="catalog-barcode" error={errors.barcode?.message}>
            <Input id="catalog-barcode" {...register('barcode')} />
          </Field>
        </FormRow>
        <FormRow>
          <Field label="Precio" htmlFor="catalog-price" error={errors.price?.message} hint="IVA incluido.">
            <Input id="catalog-price" inputMode="decimal" {...register('price')} />
          </Field>
          <Field label="Costo" htmlFor="catalog-cost" error={errors.cost?.message}>
            <Input id="catalog-cost" inputMode="decimal" {...register('cost')} />
          </Field>
          <Field label="IVA (%)" htmlFor="catalog-tax" error={errors.tax_rate?.message}>
            <Input id="catalog-tax" inputMode="decimal" {...register('tax_rate')} />
          </Field>
        </FormRow>
        <FormRow>
          <Field label="Stock mínimo" htmlFor="catalog-min" error={errors.min_stock?.message}>
            <Input id="catalog-min" inputMode="decimal" {...register('min_stock')} />
          </Field>
          <Field label="Stock máximo" htmlFor="catalog-max" error={errors.max_stock?.message}>
            <Input id="catalog-max" inputMode="decimal" {...register('max_stock')} />
          </Field>
          <Field label="Punto de reorden" htmlFor="catalog-reorder" error={errors.reorder_point?.message}>
            <Input id="catalog-reorder" inputMode="decimal" {...register('reorder_point')} />
          </Field>
        </FormRow>
        <label className="flex items-center gap-2 text-sm text-ink">
          <input type="checkbox" className="h-4 w-4 accent-brand" {...register('active')} />
          Producto activo
        </label>
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>
            Cancelar
          </Button>
          <Button type="submit" loading={mutation.isPending} loadingLabel="Guardando…">
            Guardar producto
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function VariantDialog({
  open, product, onOpenChange,
}: {
  open: boolean;
  product: InventoryProduct | null;
  onOpenChange: (open: boolean) => void;
}) {
  const { company } = useAuth();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<ProductVariant | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [formError, setFormError] = useState('');
  const [values, setValues] = useState<VariantFormValues>({
    name: '', sku: '', attributes: '', price: '', cost: '', active: true,
  });
  const variants = useQuery({
    queryKey: queryKeys.inventoryVariants(company?.id ?? '', product?.id ?? ''),
    queryFn: () => inventoryApi.listVariants(product!.id),
    enabled: Boolean(company && product),
  });
  const save = useMutation({
    mutationFn: (input: VariantInput) =>
      editing
        ? inventoryApi.updateVariant(product!.id, editing.id, input)
        : inventoryApi.createVariant(product!.id, input),
    onSuccess: () => {
      if (company && product) {
        void queryClient.invalidateQueries({
          queryKey: queryKeys.inventoryVariants(company.id, product.id),
        });
      }
      setFormOpen(false);
      setEditing(null);
    },
    onError: (error) => {
      setFormError(error instanceof ApiError ? error.message : 'No se pudo guardar la variante.');
    },
  });

  function openForm(variant: ProductVariant | null) {
    setEditing(variant);
    setFormError('');
    setValues({
      name: variant?.name ?? '',
      sku: variant?.sku ?? '',
      attributes: Object.entries(variant?.attributes ?? {}).map(([key, value]) => `${key}=${value}`).join(', '),
      price: variant?.price ?? '',
      cost: variant?.cost ?? '',
      active: variant?.active ?? true,
    });
    setFormOpen(true);
  }

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={`Variantes de ${product?.name ?? ''}`}
      description="Cada variante maneja su propio SKU, precio y saldo de stock."
      wide
    >
      <div className="mb-3 flex justify-end">
        <Button onClick={() => openForm(null)}>Nueva variante</Button>
      </div>
      {variants.isError ? (
        <ErrorBanner message="No se pudieron cargar las variantes." onRetry={() => void variants.refetch()} />
      ) : variants.isLoading ? (
        <Skeleton rows={3} />
      ) : (variants.data ?? []).length === 0 ? (
        <EmptyState title="Sin variantes" description="Agrega la primera variante para vender por color o talla." />
      ) : (
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
            <tr>
              <th scope="col" className="p-2">Variante</th>
              <th scope="col" className="p-2">SKU</th>
              <th scope="col" className="p-2">Precio</th>
              <th scope="col" className="p-2">Estado</th>
              <th scope="col" className="p-2">Acciones</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {(variants.data ?? []).map((item) => (
              <tr key={item.id}>
                <td className="p-2">{item.name}</td>
                <td className="p-2">{item.sku}</td>
                <td className="p-2">{formatMoney(item.effective_price)}</td>
                <td className="p-2">{item.active ? 'Activa' : 'Inactiva'}</td>
                <td className="p-2">
                  <div className="flex gap-2">
                    <Button variant="secondary" onClick={() => openForm(item)}>Editar</Button>
                    <Button
                      variant="danger"
                      onClick={() =>
                        inventoryApi.deleteVariant(product!.id, item.id).then(() => {
                          if (company && product) {
                            void queryClient.invalidateQueries({
                              queryKey: queryKeys.inventoryVariants(company.id, product.id),
                            });
                          }
                        })
                      }
                    >
                      Desactivar
                    </Button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <Dialog
        open={formOpen}
        onOpenChange={setFormOpen}
        title={editing ? 'Editar variante' : 'Nueva variante'}
      >
        <form
          className="space-y-3"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate({
              name: values.name,
              sku: values.sku,
              attributes: parseAttributes(values.attributes),
              barcode: '',
              price: values.price || null,
              cost: values.cost || null,
              active: values.active,
            });
          }}
        >
          {formError ? <ErrorBanner message={formError} /> : null}
          <Field label="Nombre de la variante" htmlFor="variant-name">
            <Input
              id="variant-name"
              value={values.name}
              onChange={(event) => setValues({ ...values, name: event.target.value })}
            />
          </Field>
          <Field label="SKU de la variante" htmlFor="variant-sku">
            <Input
              id="variant-sku"
              value={values.sku}
              onChange={(event) => setValues({ ...values, sku: event.target.value })}
            />
          </Field>
          <Field label="Atributos" htmlFor="variant-attributes" hint="Formato clave=valor separado por comas.">
            <Input
              id="variant-attributes"
              value={values.attributes}
              onChange={(event) => setValues({ ...values, attributes: event.target.value })}
            />
          </Field>
          <FormRow>
            <Field label="Precio de la variante" htmlFor="variant-price">
              <Input
                id="variant-price"
                inputMode="decimal"
                value={values.price}
                onChange={(event) => setValues({ ...values, price: event.target.value })}
              />
            </Field>
            <Field label="Costo de la variante" htmlFor="variant-cost">
              <Input
                id="variant-cost"
                inputMode="decimal"
                value={values.cost}
                onChange={(event) => setValues({ ...values, cost: event.target.value })}
              />
            </Field>
          </FormRow>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setFormOpen(false)}>
              Cancelar
            </Button>
            <Button type="submit" loading={save.isPending} loadingLabel="Guardando…">
              Guardar variante
            </Button>
          </div>
        </form>
      </Dialog>
    </Dialog>
  );
}

export function InventoryCatalogTab() {
  const { company, can } = useAuth();
  const canWrite = can('inventory.write');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [productFormOpen, setProductFormOpen] = useState(false);
  const [editing, setEditing] = useState<InventoryProduct | null>(null);
  const [variantProduct, setVariantProduct] = useState<InventoryProduct | null>(null);
  const debouncedSearch = useDebouncedValue(search, 300);
  const query = useQuery({
    queryKey: queryKeys.inventoryProducts(company?.id ?? '', {
      search: debouncedSearch || undefined, kind: 'stock', active: true, page,
    }),
    queryFn: () => inventoryApi.listProducts({
      search: debouncedSearch || undefined, kind: 'stock', active: true, page,
    }),
    enabled: Boolean(company),
  });
  const products = query.data?.results ?? [];

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
        <Field label="Buscar producto" htmlFor="catalog-search" className="min-w-[240px]">
          <Input
            id="catalog-search"
            value={search}
            placeholder="Nombre, SKU o código de barras"
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
          />
        </Field>
        {canWrite ? (
          <Button onClick={() => { setEditing(null); setProductFormOpen(true); }}>
            Nuevo producto
          </Button>
        ) : null}
      </div>

      {query.isError ? (
        <ErrorBanner message="No se pudo cargar el catálogo." onRetry={() => void query.refetch()} />
      ) : query.isLoading ? (
        <Skeleton rows={5} />
      ) : products.length === 0 ? (
        <EmptyState title="Sin productos" description="Crea el primer insumo para controlar su stock." />
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-line bg-panel">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="p-3">Producto</th>
                  <th scope="col" className="p-3">Marca</th>
                  <th scope="col" className="p-3">Precio</th>
                  <th scope="col" className="p-3">IVA</th>
                  <th scope="col" className="p-3">Mín / Máx</th>
                  <th scope="col" className="p-3">Estado</th>
                  <th scope="col" className="p-3">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {products.map((item) => (
                  <tr key={item.id}>
                    <td className="p-3">
                      <p className="font-medium text-ink">{item.name}</p>
                      <p className="text-xs text-muted">{item.sku}</p>
                    </td>
                    <td className="p-3 text-ink">{item.brand || '—'}</td>
                    <td className="p-3 text-ink">{formatMoney(item.price)}</td>
                    <td className="p-3 text-ink">{formatPercent(item.tax_rate)}</td>
                    <td className="p-3 text-ink">
                      {`${item.min_stock ?? item.reorder_point} / ${item.max_stock ?? '—'}`}
                    </td>
                    <td className="p-3 text-ink">{item.active ? 'Activo' : 'Inactivo'}</td>
                    <td className="p-3">
                      <div className="flex flex-wrap gap-2">
                        <Button
                          variant="secondary"
                          aria-label={`Variantes de ${item.name}`}
                          onClick={() => setVariantProduct(item)}
                        >
                          Variantes
                        </Button>
                        {canWrite ? (
                          <Button
                            variant="secondary"
                            onClick={() => { setEditing(item); setProductFormOpen(true); }}
                          >
                            Editar
                          </Button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {query.data ? <Pagination page={page} count={query.data.count} onPage={setPage} /> : null}
        </>
      )}

      <ProductFormDialog
        open={productFormOpen}
        product={editing}
        onOpenChange={setProductFormOpen}
        onSaved={() => {
          if (company) {
            void queryClientInvalidate(company.id);
          }
        }}
      />
      <VariantDialog
        open={variantProduct !== null}
        product={variantProduct}
        onOpenChange={(next) => { if (!next) setVariantProduct(null); }}
      />
    </div>
  );
}
```

`ProductFormDialog` necesita invalidar la lista al guardar. Agrega `const queryClient = useQueryClient();` y antes del `return` de `InventoryCatalogTab` define:

```tsx
  const queryClient = useQueryClient();
  function queryClientInvalidate(companyId: string) {
    void queryClient.invalidateQueries({
      queryKey: queryKeys.inventoryProducts(companyId, {
        search: debouncedSearch || undefined, kind: 'stock', active: true, page,
      }),
    });
  }
```

- [ ] **Step 4: Correr la prueba**

Run: `cd web && npx vitest run src/features/inventory/InventoryCatalogTab.test.tsx`
Expected: PASS (3 tests).

---

### Task 10: Pestaña Existencias con disponible, reservado y bajo mínimo

**Files:**
- Create: `web/src/features/inventory/InventoryStockTab.tsx`
- Create: `web/src/features/inventory/InventoryStockTab.test.tsx`

**Interfaces:**
- Consume: `inventoryApi.listStock/listWarehouses`, `queryKeys.inventoryStock/inventoryWarehouses` (Task 8).
- Produce: `<InventoryStockTab />` con filtros de bodega y «solo bajo mínimo».

- [ ] **Step 1: Escribir la prueba que falla**

Crea `web/src/features/inventory/InventoryStockTab.test.tsx`:

```tsx
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { InventoryStockRow } from '../../api/inventory';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue, makeBootstrap } from '../../test/factories';
import { server } from '../../test/server';
import { InventoryStockTab } from './InventoryStockTab';

const row: InventoryStockRow = {
  id: 'balance-1', warehouse: 'warehouse-1', warehouse_name: 'Central',
  product: 'product-1', product_name: 'Tinte', product_sku: 'SKU-1',
  variant: 'variant-1', variant_name: 'Rubio / M', quantity: '3.000',
  average_cost: '1000.0000', value: '3000.00', reserved: '0.000', available: '3.000',
  min_stock: '5.000', max_stock: '40.000', low_stock: true,
};

function auth() {
  const base = makeBootstrap();
  return makeAuthValue({
    bootstrap: makeBootstrap({
      permissions: ['inventory.read'],
      features: { ...base.features, inventory: true },
      modules: { ...base.modules, inventory: true },
    }),
  });
}

function renderTab() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider value={auth()}>
      <QueryClientProvider client={client}>
        <InventoryStockTab />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

function handlers(urls: string[]) {
  server.use(
    http.get('http://api.test/api/v1/inventory/warehouses/', () =>
      HttpResponse.json({
        count: 1, next: null, previous: null,
        results: [{ id: 'warehouse-1', name: 'Central', code: 'CEN', branch: null, active: true }],
      })),
    http.get('http://api.test/api/v1/inventory/stock/', ({ request }) => {
      urls.push(request.url);
      return HttpResponse.json({ count: 1, next: null, previous: null, results: [row] });
    }),
  );
}

describe('InventoryStockTab', () => {
  test('muestra disponible, reservado y alerta de mínimo', async () => {
    handlers([]);
    renderTab();

    const table = await screen.findByRole('table');
    expect(within(table).getByText('Rubio / M')).toBeInTheDocument();
    expect(within(table).getByText('3.000')).toBeInTheDocument();
    expect(within(table).getByText('0.000')).toBeInTheDocument();
    expect(within(table).getByText('Bajo mínimo')).toBeInTheDocument();
  });

  test('filtra por bodega y bajo mínimo', async () => {
    const urls: string[] = [];
    handlers(urls);
    renderTab();
    await screen.findByRole('table');

    await userEvent.click(screen.getByLabelText('Solo bajo mínimo'));
    await waitFor(() => expect(urls.at(-1)).toContain('below_reorder=true'));

    await userEvent.selectOptions(screen.getByLabelText('Bodega'), 'warehouse-1');
    await waitFor(() => expect(urls.at(-1)).toContain('warehouse=warehouse-1'));
  });
});
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `cd web && npx vitest run src/features/inventory/InventoryStockTab.test.tsx`
Expected: FAIL porque el módulo no existe.

- [ ] **Step 3: Implementar la pestaña**

Crea `web/src/features/inventory/InventoryStockTab.tsx`:

```tsx
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { queryKeys } from '../../api/queryKeys';
import { inventoryApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Badge } from '../../components/ui/Badge';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatMoney } from '../../lib/format';
import { useDebouncedValue } from '../../lib/useDebouncedValue';

export function InventoryStockTab() {
  const { company } = useAuth();
  const [search, setSearch] = useState('');
  const [warehouseId, setWarehouseId] = useState('');
  const [onlyLow, setOnlyLow] = useState(false);
  const [page, setPage] = useState(1);
  const debouncedSearch = useDebouncedValue(search, 300);
  const warehouses = useQuery({
    queryKey: queryKeys.inventoryWarehouses(company?.id ?? ''),
    queryFn: () => inventoryApi.listWarehouses(),
    enabled: Boolean(company),
  });
  const params = {
    search: debouncedSearch || undefined,
    warehouse: warehouseId || undefined,
    below_reorder: onlyLow || undefined,
    page,
  };
  const query = useQuery({
    queryKey: queryKeys.inventoryStock(company?.id ?? '', params),
    queryFn: () => inventoryApi.listStock(params),
    enabled: Boolean(company),
  });
  const rows = query.data?.results ?? [];

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-end gap-2">
        <Field label="Buscar" htmlFor="stock-search" className="min-w-[220px]">
          <Input
            id="stock-search"
            value={search}
            placeholder="Producto, SKU o bodega"
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
          />
        </Field>
        <Field label="Bodega" htmlFor="stock-warehouse">
          <Select
            id="stock-warehouse"
            value={warehouseId}
            onChange={(event) => {
              setWarehouseId(event.target.value);
              setPage(1);
            }}
          >
            <option value="">Todas</option>
            {(warehouses.data?.results ?? []).map((warehouse) => (
              <option key={warehouse.id} value={warehouse.id}>{warehouse.name}</option>
            ))}
          </Select>
        </Field>
        <label className="flex items-center gap-2 pb-2 text-sm text-ink">
          <input
            type="checkbox"
            className="h-4 w-4 accent-brand"
            checked={onlyLow}
            onChange={(event) => {
              setOnlyLow(event.target.checked);
              setPage(1);
            }}
          />
          Solo bajo mínimo
        </label>
      </div>

      {query.isError ? (
        <ErrorBanner message="No se pudieron cargar las existencias." onRetry={() => void query.refetch()} />
      ) : query.isLoading ? (
        <Skeleton rows={5} />
      ) : rows.length === 0 ? (
        <EmptyState
          title={onlyLow ? 'Sin alertas de stock' : 'Sin existencias registradas'}
          description="Los saldos aparecen al registrar entradas, compras, traspasos o ventas."
        />
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-line bg-panel">
            <table className="w-full min-w-[900px] text-left text-sm">
              <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="p-3">Producto</th>
                  <th scope="col" className="p-3">Variante</th>
                  <th scope="col" className="p-3">Bodega</th>
                  <th scope="col" className="p-3">Cantidad</th>
                  <th scope="col" className="p-3">Reservado</th>
                  <th scope="col" className="p-3">Disponible</th>
                  <th scope="col" className="p-3">Mín / Máx</th>
                  <th scope="col" className="p-3">Valor</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map((item) => (
                  <tr key={item.id}>
                    <td className="p-3">
                      <p className="font-medium text-ink">{item.product_name}</p>
                      <p className="text-xs text-muted">{item.product_sku}</p>
                    </td>
                    <td className="p-3 text-ink">
                      {item.variant_name ?? <span className="text-muted">Sin variante</span>}
                    </td>
                    <td className="p-3 text-ink">{item.warehouse_name}</td>
                    <td className="p-3 text-ink">{item.quantity}</td>
                    <td className="p-3 text-ink">{item.reserved}</td>
                    <td className="p-3 text-ink">
                      <div className="flex items-center gap-2">
                        {item.available}
                        {item.low_stock ? <Badge tone="scheduled">Bajo mínimo</Badge> : null}
                      </div>
                    </td>
                    <td className="p-3 text-ink">
                      {`${item.min_stock} / ${item.max_stock ?? '—'}`}
                    </td>
                    <td className="p-3 text-ink">{formatMoney(item.value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {query.data ? <Pagination page={page} count={query.data.count} onPage={setPage} /> : null}
        </>
      )}
    </div>
  );
}
```

- [ ] **Step 4: Correr la prueba**

Run: `cd web && npx vitest run src/features/inventory/InventoryStockTab.test.tsx`
Expected: PASS (2 tests).

---

### Task 11: Integrar Catálogo y Existencias en la página de inventario

**Files:**
- Modify: `web/src/features/inventory/InventoryPage.tsx`
- Modify: `web/src/features/inventory/InventoryPage.test.tsx`

**Interfaces:**
- Consume: `<InventoryCatalogTab />` (Task 9), `<InventoryStockTab />` (Task 10).
- Produce: pestañas `catalog`, `stock`, `objects`, `files`; Catálogo por defecto.

- [ ] **Step 1: Actualizar las pruebas que fallan**

En `web/src/features/inventory/InventoryPage.test.tsx`, dentro de `useInventoryHandlers`, agrega handlers para las nuevas pestañas:

```tsx
    http.get('http://api.test/api/v1/inventory/warehouses/', () =>
      HttpResponse.json({ count: 0, next: null, previous: null, results: [] })),
    http.get('http://api.test/api/v1/inventory/stock/', () =>
      HttpResponse.json({ count: 0, next: null, previous: null, results: [] })),
    http.get('http://api.test/api/v1/inventory/products/product-1/variants/', () =>
      HttpResponse.json([])),
```

Agrega la prueba de pestañas:

```tsx
  test('abre en Catálogo y navega a Existencias', async () => {
    useInventoryHandlers();
    renderInventory(['inventory.read', 'inventory.write']);

    expect(await screen.findByRole('tab', { name: 'Catálogo' })).toHaveAttribute('aria-selected', 'true');
    await userEvent.click(screen.getByRole('tab', { name: 'Existencias' }));
    expect(screen.getByRole('tabpanel', { name: 'Existencias' })).toBeInTheDocument();
  });
```

Como solo se monta la pestaña activa, actualiza las pruebas existentes:

1. En «lista los objetos activos de la empresa», haz clic antes en la pestaña Objetos y reemplaza `expect(urls[0]).toContain('kind=asset')` por `expect(urls.some((url) => url.includes('kind=asset'))).toBe(true)` (la pestaña Catálogo hace su propia consulta al montar).
2. En «descarga un archivo como blob autenticado», haz clic en `Objetos` antes de esperar «Máquina de corte».
3. En «filtra objetos por búsqueda y sucursal», haz clic en `Objetos` antes de esperar la tabla.

```tsx
    renderInventory();
    await userEvent.click(screen.getByRole('tab', { name: 'Objetos' }));
    const objects = screen.getByRole('tabpanel', { name: 'Objetos' });
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `cd web && npx vitest run src/features/inventory/InventoryPage.test.tsx`
Expected: FAIL porque solo existen las pestañas Objetos/Archivos.

- [ ] **Step 3: Implementar la página**

Reemplaza `web/src/features/inventory/InventoryPage.tsx` por:

```tsx
import { useState } from 'react';

import { useAuth } from '../../auth/AuthProvider';
import { EmptyState } from '../../components/ui/EmptyState';
import { PageHeader } from '../../components/ui/PageHeader';
import { InventoryCatalogTab } from './InventoryCatalogTab';
import { InventoryFilesTab } from './InventoryFilesTab';
import { InventoryObjectsTab } from './InventoryObjectsTab';
import { InventoryStockTab } from './InventoryStockTab';

const TABS = [
  { value: 'catalog', label: 'Catálogo' },
  { value: 'stock', label: 'Existencias' },
  { value: 'objects', label: 'Objetos' },
  { value: 'files', label: 'Archivos' },
] as const;

type TabValue = (typeof TABS)[number]['value'];

export function InventoryPage() {
  const { can } = useAuth();
  const [tab, setTab] = useState<TabValue>('catalog');

  if (!can('inventory.read')) {
    return (
      <EmptyState
        title="Sin acceso a inventario"
        description="Tu rol no tiene permiso para consultar el inventario de la empresa."
      />
    );
  }

  return (
    <section>
      <PageHeader
        title="Inventario"
        description="Catálogo con variantes y precios con IVA, existencias por bodega, objetos y archivos."
      />

      <div role="tablist" aria-label="Inventario" className="mb-4 flex flex-wrap gap-2 border-b border-line">
        {TABS.map((item) => (
          <button
            key={item.value}
            type="button"
            role="tab"
            id={`inventory-tab-${item.value}`}
            aria-selected={tab === item.value}
            aria-controls={`inventory-panel-${item.value}`}
            tabIndex={tab === item.value ? 0 : -1}
            onClick={() => setTab(item.value)}
            onKeyDown={(event) => {
              if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return;
              event.preventDefault();
              const index = TABS.findIndex((entry) => entry.value === tab);
              const nextIndex =
                event.key === 'ArrowRight'
                  ? (index + 1) % TABS.length
                  : (index - 1 + TABS.length) % TABS.length;
              const next = TABS[nextIndex];
              setTab(next.value);
              window.document.getElementById(`inventory-tab-${next.value}`)?.focus();
            }}
            className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand ${
              tab === item.value
                ? 'border-brand text-ink'
                : 'border-transparent text-muted hover:text-ink'
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === 'catalog' ? (
        <section
          role="tabpanel"
          id="inventory-panel-catalog"
          aria-labelledby="inventory-tab-catalog"
        >
          <InventoryCatalogTab />
        </section>
      ) : null}
      {tab === 'stock' ? (
        <section
          role="tabpanel"
          id="inventory-panel-stock"
          aria-labelledby="inventory-tab-stock"
        >
          <InventoryStockTab />
        </section>
      ) : null}
      {tab === 'objects' ? (
        <section
          role="tabpanel"
          id="inventory-panel-objects"
          aria-labelledby="inventory-tab-objects"
        >
          <InventoryObjectsTab />
        </section>
      ) : null}
      {tab === 'files' ? (
        <section
          role="tabpanel"
          id="inventory-panel-files"
          aria-labelledby="inventory-tab-files"
        >
          <InventoryFilesTab />
        </section>
      ) : null}
    </section>
  );
}
```

- [ ] **Step 4: Correr la suite web con build y lint**

Run: `cd web && npm test -- --run --maxWorkers=4`
Expected: PASS toda la suite.

Run: `cd web && npm run build`
Expected: `tsc --noEmit` y `vite build` sin errores.

Run: `cd web && npm run lint`
Expected: sin errores.

- [ ] **Step 5: Checkpoint web**

Resumir a Carlos el resultado de la suite, build y lint, y esperar OK antes de Flutter.

---

# Fase 3 — Flutter

### Task 12: Modelos y estado con variantes y disponible

**Files:**
- Modify: `mobile/lib/data/models.dart`
- Modify: `mobile/lib/state/app_state.dart`
- Modify: `mobile/test/models_test.dart`

**Interfaces:**
- Produce: `ProductRecord.brand`, `taxRate`, `minStock`, `alertThreshold`; `ProductVariantRecord`; `StockRow.reserved/available/minStock/variantName/lowStock` con `low_stock` del servidor; `AppState.variantRecords`/`variantsFor(productId)`.

- [ ] **Step 1: Escribir las pruebas que fallan**

Agrega a `mobile/test/models_test.dart` dentro de `main()`:

```dart
  test('ProductRecord usa min_stock como umbral de alerta', () {
    final product = ProductRecord({
      'id': 'p1', 'name': 'Tinte', 'reorder_point': '5.000', 'min_stock': '2.000',
    });

    expect(product.alertThreshold, 2);
    expect(ProductRecord({'reorder_point': '5.000'}).alertThreshold, 5);
  });

  test('StockRow expone disponible, reservado y variante', () {
    final row = StockRow({
      'product': 'p1',
      'quantity': '3.000',
      'reserved': '0.000',
      'available': '3.000',
      'variant_name': 'Rubio / M',
      'low_stock': true,
    }, ProductRecord({'id': 'p1', 'min_stock': '2.000'}));

    expect(row.available, 3);
    expect(row.reserved, 0);
    expect(row.variantName, 'Rubio / M');
    expect(row.lowStock, isTrue);
  });

  test('ProductVariantRecord parsea precio y SKU', () {
    final variant = ProductVariantRecord({
      'id': 'v1', 'product': 'p1', 'name': 'Rubio / M', 'sku': 'SKU-1-RM',
      'price': '2500.00', 'active': true,
    });

    expect(variant.id, 'v1');
    expect(variant.productId, 'p1');
    expect(variant.sku, 'SKU-1-RM');
    expect(variant.price, 2500);
    expect(variant.active, isTrue);
  });
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `cd mobile && flutter test test/models_test.dart`
Expected: FAIL porque `alertThreshold`, `ProductVariantRecord`, `available` y `reserved` no existen.

- [ ] **Step 3: Implementar los modelos**

En `mobile/lib/data/models.dart` reemplaza `ProductRecord` por:

```dart
class ProductRecord {
  ProductRecord(this.raw);

  final Map<String, dynamic> raw;

  String get id => (raw['id'] ?? '').toString();
  String get sku => (raw['sku'] ?? '').toString();
  String get name => (raw['name'] ?? 'Producto').toString();
  String get brand => (raw['brand'] ?? '').toString();
  String get price => (raw['price'] ?? '0').toString();
  bool get active => raw['active'] != false;
  double get reorderPoint => double.tryParse('${raw['reorder_point']}') ?? 0;
  double? get minStock =>
      raw['min_stock'] == null ? null : double.tryParse('${raw['min_stock']}');
  double get alertThreshold => minStock ?? reorderPoint;
}
```

Agrega después de `ProductRecord`:

```dart
class ProductVariantRecord {
  ProductVariantRecord(this.raw);

  final Map<String, dynamic> raw;

  String get id => (raw['id'] ?? '').toString();
  String get productId => (raw['product'] ?? '').toString();
  String get name => (raw['name'] ?? 'Variante').toString();
  String get sku => (raw['sku'] ?? '').toString();
  double get price => double.tryParse('${raw['price']}') ?? 0;
  bool get active => raw['active'] != false;
}
```

Reemplaza `StockRow` por:

```dart
class StockRow {
  StockRow(this.raw, this.product);

  final Map<String, dynamic> raw;
  final ProductRecord? product;

  String get warehouseName => (raw['warehouse_name'] ?? '').toString();
  String get variantName => (raw['variant_name'] ?? '').toString();
  double get quantity => double.tryParse('${raw['quantity']}') ?? 0;
  double get averageCost => double.tryParse('${raw['average_cost']}') ?? 0;
  double get reserved => double.tryParse('${raw['reserved']}') ?? 0;
  double get available => double.tryParse('${raw['available']}') ?? quantity;
  double? get minStock => raw['min_stock'] == null
      ? product?.minStock
      : double.tryParse('${raw['min_stock']}');
  bool get lowStock {
    if (raw['low_stock'] is bool) return raw['low_stock'] as bool;
    final point = minStock ?? product?.alertThreshold ?? 0;
    return point > 0 && quantity <= point;
  }
}
```

- [ ] **Step 4: Implementar el estado**

En `mobile/lib/state/app_state.dart`, después del getter `products`, agrega:

```dart
  List<ProductVariantRecord> get productVariants =>
      cached('product_variants')
          .map(ProductVariantRecord.new)
          .where((variant) => variant.active)
          .toList();

  List<ProductVariantRecord> variantsFor(String productId) =>
      productVariants.where((variant) => variant.productId == productId).toList();
```

- [ ] **Step 5: Correr las pruebas**

Run: `cd mobile && flutter test test/models_test.dart`
Expected: PASS.

---

### Task 13: Pantalla de inventario con selector de variante y disponible

**Files:**
- Modify: `mobile/lib/screens/inventory_screen.dart`
- Create: `mobile/test/inventory_variant_test.dart`

**Interfaces:**
- Consume: `ProductRecord.alertThreshold`, `ProductVariantRecord`, `StockRow.available/variantName`, `AppState.variantsFor` (Task 12).
- Produce: `MovementSheet({products, warehouses, variantsFor, product})` público que devuelve `variant` en el payload.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `mobile/test/inventory_variant_test.dart`:

```dart
import 'package:agenda_mobile/core/theme.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/inventory_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('el movimiento incluye la variante elegida', (tester) async {
    Map<String, dynamic>? payload;
    final product = ProductRecord({'id': 'p1', 'name': 'Tinte', 'sku': 'T-1'});
    final variant = ProductVariantRecord({
      'id': 'v1', 'product': 'p1', 'name': 'Rubio / M', 'sku': 'T-1-RM',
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
                    warehouses: [
                      WarehouseRecord({'id': 'w1', 'name': 'Central'}),
                    ],
                    variantsFor: (_) => [variant],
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
    await tester.tap(find.text('Sin variante').first);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Rubio / M').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, 'Cantidad'), '2');
    await tester.tap(find.text('Guardar movimiento'));
    await tester.pumpAndSettle();

    expect(payload?['variant'], 'v1');
    expect(payload?['quantity'], '2.000');
  });
}
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `cd mobile && flutter test test/inventory_variant_test.dart`
Expected: FAIL porque `MovementSheet` es privado y no acepta esos parámetros.

- [ ] **Step 3: Implementar la pantalla**

En `mobile/lib/screens/inventory_screen.dart`:

1. Cambia `_MovementSheet` a `MovementSheet` (widget y estado `_MovementSheetState` puede seguir privado) y su constructor:

```dart
class MovementSheet extends StatefulWidget {
  const MovementSheet({
    required this.products,
    required this.warehouses,
    required this.variantsFor,
    this.product,
    super.key,
  });

  final List<ProductRecord> products;
  final List<WarehouseRecord> warehouses;
  final List<ProductVariantRecord> Function(String productId) variantsFor;
  final ProductRecord? product;

  @override
  State<MovementSheet> createState() => _MovementSheetState();
}
```

2. En `_MovementSheetState` agrega `String _variantId = '';` y ajusta `initState` para no leer `context.read<AppState>()`:

```dart
  @override
  void initState() {
    super.initState();
    _productId = widget.product?.id ??
        (widget.products.isNotEmpty ? widget.products.first.id : null);
    _warehouseId =
        widget.warehouses.isNotEmpty ? widget.warehouses.first.id : null;
  }
```

3. En `build` reemplaza `final app = context.watch<AppState>();` por:

```dart
    final product = widget.products
        .where((entry) => entry.id == _productId)
        .firstOrNull;
    final variants =
        _productId == null ? <ProductVariantRecord>[] : widget.variantsFor(_productId!);
```

4. Reemplaza el `_Picker` de producto por:

```dart
            _Picker(
              label: 'Producto',
              value: _productId,
              items: {for (final product in widget.products) product.id: product.name},
              onChanged: (value) => setState(() {
                _productId = value;
                _variantId = '';
              }),
            ),
            if (variants.isNotEmpty) ...[
              const SizedBox(height: 12),
              _Picker(
                label: 'Variante',
                value: _variantId,
                items: {
                  '': 'Sin variante',
                  for (final variant in variants) variant.id: variant.name,
                },
                onChanged: (value) => setState(() => _variantId = value ?? ''),
              ),
            ],
```

5. En `_submit` agrega al payload la variante:

```dart
    if (_variantId.isNotEmpty) {
      payload['variant'] = _variantId;
    }
```

6. Reemplaza las dos llamadas que abren la hoja:

```dart
      builder: (_) => MovementSheet(
        products: app.products,
        warehouses: app.warehouses,
        variantsFor: app.variantsFor,
        product: product,
      ),
```

7. En `_isLow` usa el umbral efectivo:

```dart
  static bool _isLow(ProductRecord product, double quantity) =>
      product.alertThreshold > 0 && quantity <= product.alertThreshold;
```

8. En `_ProductCard` reemplaza `product.reorderPoint` por `product.alertThreshold` en la condición y el texto `mín.`.

9. En el detalle de producto, muestra variante y disponible:

```dart
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  row.warehouseName.isEmpty
                                      ? 'Bodega'
                                      : row.warehouseName,
                                  style: const TextStyle(fontSize: 13.5),
                                ),
                                if (row.variantName.isNotEmpty)
                                  Text(
                                    row.variantName,
                                    style: TextStyle(
                                      color: context.palette.muted,
                                      fontSize: 11.5,
                                    ),
                                  ),
                              ],
                            ),
                          ),
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.end,
                            children: [
                              Text(
                                formatQuantity(row.available),
                                style: TextStyle(
                                  fontWeight: FontWeight.w800,
                                  color: row.lowStock
                                      ? Theme.of(context).colorScheme.error
                                      : context.palette.onSurface,
                                ),
                              ),
                              Text(
                                'disp. · ${formatQuantity(row.quantity)} total',
                                style: TextStyle(
                                  color: context.palette.muted,
                                  fontSize: 10.5,
                                ),
                              ),
                            ],
                          ),
```

10. Cambia el texto «Punto de reorden» del detalle por:

```dart
                  'Mínimo: ${formatQuantity(product.alertThreshold)}',
```

- [ ] **Step 4: Correr las pruebas y el análisis**

Run: `cd mobile && flutter test`
Expected: PASS toda la suite.

Run: `cd mobile && flutter analyze`
Expected: sin errores.

- [ ] **Step 5: Checkpoint Flutter**

Resumir a Carlos el resultado de tests y analyze, y esperar OK antes de la verificación integral.

---

# Fase 4 — Verificación integral

### Task 14: Verificación completa de la entrega

**Files:**
- Sin archivos nuevos.

- [ ] **Step 1: Backend completo**

Run: `cd backend && DJANGO_TESTING=true python manage.py test -v 1`
Expected: toda la suite en OK (incluye inventario, ventas, móvil y las pruebas nuevas).

Run: `cd backend && python manage.py makemigrations --check --dry-run`
Expected: `No changes detected`.

- [ ] **Step 2: Web completa**

Run: `cd web && npm test -- --run --maxWorkers=4`
Expected: PASS.

Run: `cd web && npm run build`
Expected: sin errores de TypeScript ni de build.

Run: `cd web && npm run lint`
Expected: sin errores.

- [ ] **Step 3: Flutter completo**

Run: `cd mobile && flutter test && flutter analyze`
Expected: PASS y sin observaciones.

- [ ] **Step 4: Verificación visual en navegador (claro y oscuro)**

1. Backend: `cd backend && DJANGO_TESTING=true python manage.py runserver`
2. Web: `cd web && npm run dev`
3. Abre `http://localhost:5173/inventario`, entra con una empresa demo con inventario.
4. En Catálogo: crea un producto con marca, IVA 19 y mínimo 2; abre Variantes y agrega «Rubio / M» con atributo `color=Rubio`.
5. En Existencias: registra una entrada desde la app o la API para esa variante y confirma que la fila muestra variante, reservado `0.000`, disponible y la etiqueta «Bajo mínimo» cuando corresponda; prueba el filtro «Solo bajo mínimo» y la bodega.
6. Usa `evaluate_script` con `document.documentElement.setAttribute('data-theme', 'dark')` y repite la revisión de ambas pestañas; luego vuelve a `light`.
7. Confirma que Objetos y Archivos siguen funcionando con sus pruebas manuales básicas.

- [ ] **Step 5: Cierre**

Resume a Carlos: tests backend/web/Flutter, build, lint, analyze y revisión visual claro/oscuro. No crear commit ni push; los cambios quedan listos para su autorización.
