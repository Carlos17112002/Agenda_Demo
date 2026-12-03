# Inventario avanzado — Entrega 3: Compras y traspasos — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Permitir recibir compras en partes con lotes/series y saldo por pagar correcto, y recorrer traspasos por etapas (solicitud, aprobación, despacho, recepción) registrando cualquier diferencia como pérdida, con pantallas en el panel web y en Flutter.

**Architecture:** Se extienden los modelos existentes de `PurchaseOrder`/`PurchaseLine` y `Transfer`/`TransferLine` en `apps/inventory`: nuevos estados, `received_quantity` por línea, pagos a proveedor inmutables y un tipo de movimiento `transfer_loss`. La recepción parcial acumula cantidades y cierra la orden al completar; cada recepción genera movimientos `purchase_receipt` (el costo promedio lo sigue calculando `record_movement`). En traspasos, el despacho exige aprobación previa; al recibir se reingresa el stock despachado al destino y la diferencia se registra inmediatamente como `transfer_loss` en el destino con motivo obligatorio. El panel web suma pestañas Compras y Traspasos; Flutter suma pantallas equivalentes (online) accesibles desde Inventario.

**Tech Stack:** Django 6 + DRF, SQLite local, React 18 + Vite + TanStack Query + MSW/Vitest, Flutter + Provider.

**Spec:** `docs/superpowers/specs/2026-11-30-inventario-avanzado-design.md` (§6 Entrega 3, §10 criterios de aceptación)

## Global Constraints

- **Sin commits ni push sin autorización explícita de Carlos.** Ninguna tarea termina con `git add`, `git commit` ni `git push`.
- Ejecución inline en `master` con **checkpoint por fase**: al cerrar backend, web y Flutter, correr sus suites, resumir en español y esperar el OK de Carlos antes de la fase siguiente.
- Aislamiento por empresa en toda lectura y escritura, en servidor. `company` nunca se acepta del cliente; un recurso de otra empresa responde 404/400. Toda acción nueva usa `select_for_update()` sobre el documento y `transaction.atomic()`.
- `InventoryMovement` es un libro **inmutable**: la recepción y la pérdida de traspaso crean movimientos; nada se edita ni se borra.
- Los pagos a proveedor **no se editan ni se borran**; se compensan con un pago negativo auditado.
- Un traspaso **no puede saltar etapas**: `draft → requested → approved → dispatched → received`; cualquier estado no recibido puede cancelarse. La diferencia de recepción nunca hace desaparecer stock sin movimiento.
- Cantidades con `DecimalField(14,3)`; dinero de pagos con `DecimalField(14,2)`; fechas con zona horaria; `due_date`/`expires_on` son fechas sin hora.
- La base de datos sigue siendo local (SQLite); los constraints deben funcionar en SQLite y PostgreSQL.
- El backend valida `purchases.read/write` (compras y pagos) e `inventory.read/write` (traspasos). Recepción de compras y registro de pagos exigen `purchases.write`.
- UI y textos en **español (Chile)**; web **claro por defecto** con variantes `dark:`.
- Nunca exponer secretos ni tokens en el frontend.
- Comandos:
  - Backend: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.<archivo> -v 2`
  - Migraciones (sin `DJANGO_TESTING` para evitar el falso `AlterField`): `cd backend && python manage.py makemigrations --check --dry-run`
  - Web: `cd web && npx vitest run <archivo>`, `npm test -- --run --maxWorkers=4`, `npm run build`, `npm run lint`
  - Flutter: `cd mobile && flutter test [archivo]`, `flutter analyze`

## Orden de migraciones

Una sola migración nueva, sin dependencias cruzadas entre apps: `backend/apps/inventory/migrations/0008_purchase_payments_transfer_stages.py` (generada y luego editada para el `RunPython` de estados).

## Estructura de archivos

**Backend**

- `backend/apps/inventory/models.py`: `PurchaseOrder.Status`/`due_date`/propiedades de pago, `PurchaseLine.received_quantity`/`pending_quantity`, `SupplierPayment`, `Transfer.Status`/`requested_at`/`approved_at`, `TransferLine.received_quantity`, `InventoryMovement.Kind.TRANSFER_LOSS`.
- `backend/apps/inventory/services.py`: `receive_purchase_order` reescrito para recepciones parciales, `record_supplier_payment`, `request_transfer`, `approve_transfer`, `dispatch_transfer` (solo desde `approved`), `receive_transfer` con diferencia, `cancel_transfer` sobre estados nuevos.
- `backend/apps/inventory/serializers.py`: campos de línea y orden, `SupplierPaymentSerializer`, `PurchaseReceipt*`, `SupplierPaymentInputSerializer`, `TransferReceive*`, `StockBalanceSerializer.in_transit`.
- `backend/apps/inventory/views.py`: acciones `receive`/`payments` de compras, filtro `payment_status`, acciones `request`/`approve`/`dispatch`/`receive` de traspasos, `in_transit` anotado en existencias.
- `backend/apps/inventory/admin.py`: `SupplierPayment` solo lectura; columnas nuevas.
- Pruebas: `backend/apps/inventory/tests/test_purchase_receipts.py`, `test_supplier_payments.py`, `test_transfer_stages.py` (nuevos); ajustes en `test_inventory_api.py` y `test_traceability_flows.py`.

**Web**

- `web/src/api/purchases.ts`, `web/src/api/transfers.ts` (nuevos), `web/src/api/queryKeys.ts`, `web/src/api/runtime.ts`.
- `web/src/features/inventory/InventoryPurchasesTab.tsx` (+ test), `InventoryTransfersTab.tsx` (+ test).
- `web/src/features/inventory/InventoryPage.tsx` (+ test): pestañas Compras y Traspasos.

**Flutter**

- `mobile/lib/data/models.dart`: `SupplierRecord`, `PurchaseLineRecord`, `SupplierPaymentRecord`, `PurchaseRecord`, `TransferLineRecord`, `TransferRecord`.
- `mobile/lib/state/app_state.dart`: listas y acciones de compras/traspasos.
- `mobile/lib/screens/purchases_screen.dart`, `mobile/lib/screens/transfers_screen.dart` (nuevos).
- `mobile/lib/screens/inventory_screen.dart`: accesos a Compras y Traspasos.
- Pruebas: `mobile/test/purchases_state_test.dart`, `mobile/test/transfers_state_test.dart` (nuevos), `mobile/test/models_test.dart` (ampliado).

---

# Fase 1 — Backend

### Task 1: Modelos, migración y datos existentes

**Files:**
- Modify: `backend/apps/inventory/models.py` (PurchaseOrder:444, PurchaseLine:480, Transfer:516, TransferLine:555, InventoryMovement.Kind:378)
- Create (por `makemigrations` + edición): `backend/apps/inventory/migrations/0008_purchase_payments_transfer_stages.py`
- Test: `backend/apps/inventory/tests/test_purchase_receipts.py` (nuevo)

**Interfaces:**
- Produce: `PurchaseOrder.Status.PARTIALLY_RECEIVED`; `PurchaseOrder.due_date: date | None`; `PurchaseOrder.paid_amount/balance_due/payment_status: Decimal | str`; `PurchaseLine.received_quantity: Decimal`, `PurchaseLine.pending_quantity: Decimal`; `SupplierPayment` (`purchase, amount, method, paid_at, reference, actor`, inmutable); `Transfer.Status` = draft/requested/approved/dispatched/received/canceled; `Transfer.requested_at/approved_at`; `TransferLine.received_quantity`; `InventoryMovement.Kind.TRANSFER_LOSS = "transfer_loss"`.

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `backend/apps/inventory/tests/test_purchase_receipts.py`:

```python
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
```

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_purchase_receipts -v 2`

Expected: FAIL con `ImportError`/`AttributeError` (`SupplierPayment`, `received_quantity`, estados nuevos).

- [ ] **Step 3: Implementar los modelos**

En `backend/apps/inventory/models.py`:

`InventoryMovement.Kind` agrega:

```python
        TRANSFER_LOSS = "transfer_loss", "Pérdida en traspaso"
```

`PurchaseOrder` queda así (reemplaza la clase `Status` y agrega campos/propiedades; cambia `status` a `max_length=24`):

```python
class PurchaseOrder(TenantScopedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Borrador"
        ORDERED = "ordered", "Pedida"
        PARTIALLY_RECEIVED = "partially_received", "Recibida parcialmente"
        RECEIVED = "received", "Recibida"
        CANCELED = "canceled", "Cancelada"

    class PaymentStatus(models.TextChoices):
        PENDING = "pending", "Pendiente"
        PARTIAL = "partial", "Abonada"
        PAID = "paid", "Pagada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    number = models.CharField(max_length=32, default=default_purchase_number)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="purchase_orders")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="purchase_orders")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.DRAFT)
    expected_at = models.DateTimeField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    ordered_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    canceled_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        "identity.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="purchase_orders",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["company", "status", "created_at"])]
        constraints = [
            models.UniqueConstraint(fields=["company", "number"], name="unique_purchase_number_per_company"),
        ]

    def __str__(self):
        return f"{self.number} · {self.supplier}"

    @property
    def total(self):
        return sum((line.subtotal for line in self.lines.all()), Decimal("0"))

    @property
    def paid_amount(self):
        return sum((payment.amount for payment in self.payments.all()), Decimal("0"))

    @property
    def balance_due(self):
        return max(self.total - self.paid_amount, Decimal("0"))

    @property
    def payment_status(self):
        if self.balance_due <= 0:
            return self.PaymentStatus.PAID
        if self.paid_amount > 0:
            return self.PaymentStatus.PARTIAL
        return self.PaymentStatus.PENDING
```

`PurchaseLine` agrega el campo y la propiedad (junto a `expires_on` / `subtotal`):

```python
    received_quantity = models.DecimalField(max_digits=14, decimal_places=3, default=Decimal("0"))
```

```python
    @property
    def pending_quantity(self):
        return self.quantity - self.received_quantity
```

y en `Meta.constraints` agrega:

```python
            models.CheckConstraint(
                condition=models.Q(received_quantity__gte=0),
                name="purchase_received_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(received_quantity__lte=models.F("quantity")),
                name="purchase_received_within_quantity",
            ),
```

Después de `PurchaseLine`, antes de `Transfer`, agrega:

```python
class SupplierPayment(TenantScopedModel):
    """Pago a proveedor: inmutable; se compensa con un pago negativo."""

    class Method(models.TextChoices):
        CASH = "cash", "Efectivo"
        TRANSFER = "transfer", "Transferencia"
        CARD = "card", "Tarjeta"
        CHECK = "check", "Cheque"
        OTHER = "other", "Otro"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    purchase = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    method = models.CharField(max_length=16, choices=Method.choices, default=Method.TRANSFER)
    paid_at = models.DateTimeField(default=timezone.now)
    reference = models.CharField(max_length=120, blank=True)
    actor = models.ForeignKey(
        "identity.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="supplier_payments",
    )

    class Meta:
        ordering = ["-paid_at", "-created_at"]
        indexes = [models.Index(fields=["company", "purchase", "paid_at"])]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(amount=0), name="supplier_payment_amount_nonzero",
            ),
        ]

    def __str__(self):
        return f"{self.purchase.number} · {self.amount}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError(
                "Los pagos no se editan; registra un pago de compensación."
            )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Los pagos no se eliminan; registra un pago de compensación."
        )
```

`Transfer` reemplaza `Status` y agrega marcas de tiempo (mantén `completed_at` como marca de recepción; el serializer lo expondrá como `received_at`):

```python
class Transfer(TenantScopedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Borrador"
        REQUESTED = "requested", "Solicitada"
        APPROVED = "approved", "Aprobada"
        DISPATCHED = "dispatched", "Despachada"
        RECEIVED = "received", "Recibida"
        CANCELED = "canceled", "Cancelada"

    ...
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.DRAFT)
    requested_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    canceled_at = models.DateTimeField(null=True, blank=True)
```

`TransferLine` agrega:

```python
    received_quantity = models.DecimalField(max_digits=14, decimal_places=3, default=Decimal("0"))
```

y en su `Meta.constraints`:

```python
            models.CheckConstraint(
                condition=models.Q(received_quantity__gte=0),
                name="transfer_received_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(received_quantity__lte=models.F("quantity")),
                name="transfer_received_within_quantity",
            ),
```

Verifica que `models.py` importe `ValidationError` desde `django.core.exceptions` (ya se usa para la inmutabilidad de `InventoryMovement`).

- [ ] **Step 4: Generar la migración**

Run: `cd backend && DJANGO_TESTING=true python manage.py makemigrations inventory --name purchase_payments_transfer_stages`

Expected: crea `0008_purchase_payments_transfer_stages.py`.

Edita esa migración y agrega al final de `operations`:

```python
        migrations.RunPython(forwards, backwards),
```

y al inicio del archivo, debajo de los imports:

```python
def forwards(apps, schema_editor):
    Transfer = apps.get_model("inventory", "Transfer")
    Transfer.objects.filter(status="in_transit").update(status="dispatched")
    Transfer.objects.filter(status="completed").update(status="received")


def backwards(apps, schema_editor):
    Transfer = apps.get_model("inventory", "Transfer")
    Transfer.objects.filter(status="dispatched").update(status="in_transit")
    Transfer.objects.filter(status="received").update(status="completed")
```

- [ ] **Step 5: Aplicar y correr la prueba**

Run: `cd backend && DJANGO_TESTING=true python manage.py migrate inventory`
Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_purchase_receipts -v 2`

Expected: PASS (3 pruebas).

- [ ] **Step 6: Verificar que no faltan migraciones**

Run: `cd backend && python manage.py makemigrations --check --dry-run`

Expected: `No changes detected`.

---

### Task 2: Recepción parcial de compras

**Files:**
- Modify: `backend/apps/inventory/services.py:460-491` (`receive_purchase_order`)
- Modify: `backend/apps/inventory/serializers.py:409-471` (serializers de compra)
- Modify: `backend/apps/inventory/views.py:636-642` (acción `receive`)
- Test: `backend/apps/inventory/tests/test_purchase_receipts.py` (ampliar)

**Interfaces:**
- Consumes: modelos de Task 1; `record_intake` (E2) para lotes/series.
- Produce: `receive_purchase_order(*, order, actor=None, receipt_lines=None, note="", serials_by_line=None)`; `POST /api/v1/purchases/{id}/receive/` con `{"lines": [{"line", "quantity", "lot_code", "expires_on", "serials"}], "note"}`; `PurchaseLineSerializer` expone `received_quantity` y `pending_quantity`; `PurchaseOrderSerializer` expone `due_date`.

- [ ] **Step 1: Escribir las pruebas que fallan**

Agrega al final de `backend/apps/inventory/tests/test_purchase_receipts.py`:

```python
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
```

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_purchase_receipts.PartialPurchaseReceiptTests -v 2`

Expected: FAIL (`received_quantity` no existe en la respuesta; la recepción con líneas no se procesa).

- [ ] **Step 3: Reescribir el servicio de recepción**

En `backend/apps/inventory/services.py` reemplaza `receive_purchase_order` (líneas 460-491) por:

```python
def receive_purchase_order(*, order, actor=None, receipt_lines=None, note="",
                           serials_by_line=None):
    receipt_lines = receipt_lines or []
    serials_by_line = serials_by_line or {}
    with transaction.atomic():
        current = (PurchaseOrder.objects.select_for_update()
                   .select_related("company", "supplier", "warehouse").get(pk=order.pk))
        if current.status == PurchaseOrder.Status.RECEIVED:
            return current
        if current.status not in {PurchaseOrder.Status.ORDERED,
                                  PurchaseOrder.Status.PARTIALLY_RECEIVED}:
            raise InvalidInventoryState(
                "Solo se puede recibir una orden pedida o parcialmente recibida."
            )
        lines = {
            line.id: line
            for line in current.lines.select_related("product", "variant")
            .select_for_update().order_by("product_id")
        }
        if not lines:
            raise InventoryError("La orden no tiene líneas.")

        if receipt_lines:
            requested = {}
            for raw in receipt_lines:
                line = raw["line"]
                ensure_company(line, current.company, "line")
                if line.purchase_id != current.id:
                    raise ValidationError({"lines": "La línea no pertenece a la orden."})
                if line.id in requested:
                    raise ValidationError({"lines": "No repitas la misma línea en la recepción."})
                pending = line.quantity - line.received_quantity
                if raw["quantity"] > pending:
                    raise ValidationError(
                        {"lines": f"No puedes recibir más de lo pedido en {line.product.sku}."}
                    )
                requested[line.id] = raw
            targets = [(lines[line_id], raw) for line_id, raw in requested.items()]
        else:
            targets = [
                (line, {"quantity": line.quantity - line.received_quantity})
                for line in lines.values() if line.quantity > line.received_quantity
            ]
        if not targets:
            raise ValidationError({"lines": "No quedan cantidades pendientes por recibir."})

        for line, raw in targets:
            quantity = _decimal(raw["quantity"])
            record_intake(
                company=current.company, warehouse=current.warehouse, product=line.product,
                variant=line.variant,
                kind=InventoryMovement.Kind.PURCHASE_RECEIPT,
                direction=InventoryMovement.Direction.IN, quantity=quantity,
                unit_cost=line.unit_cost, reference_type="purchase_order",
                reference_id=current.id,
                note=note or f"Recepción {current.number}", actor=actor,
                lot_code=str(raw.get("lot_code") or line.lot_code or "").strip(),
                expires_on=raw.get("expires_on") or line.expires_on,
                serials=(raw.get("serials") or serials_by_line.get(str(line.id))
                         or serials_by_line.get(line.id)),
            )
            line.received_quantity = line.received_quantity + quantity
            line.save(update_fields=["received_quantity", "updated_at"])
            if line.variant_id is None and line.product.cost != line.unit_cost:
                line.product.cost = line.unit_cost
                line.product.save(update_fields=["cost", "updated_at"])

        complete = all(line.received_quantity >= line.quantity for line in lines.values())
        current.status = (PurchaseOrder.Status.RECEIVED if complete
                          else PurchaseOrder.Status.PARTIALLY_RECEIVED)
        if complete:
            current.received_at = timezone.now()
            current.save(update_fields=["status", "received_at", "updated_at"])
            action = "purchase_order.received"
        else:
            current.save(update_fields=["status", "updated_at"])
            action = "purchase_order.partially_received"
        record_event(company=current.company, actor=actor, action=action, instance=current,
                     metadata={"total": str(current.total)})
    return current
```

- [ ] **Step 4: Serializers de compra**

En `backend/apps/inventory/serializers.py`, en `PurchaseLineSerializer` agrega:

```python
    received_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    pending_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
```

y agrégalos a `fields` (después de `"quantity"`).

En `PurchaseOrderSerializer` agrega `due_date` al listado de `fields` (junto a `"expected_at"`).

Después de `PurchaseLineInputSerializer`, agrega:

```python
class PurchaseReceiptLineInputSerializer(RejectCompanyMixin, serializers.Serializer):
    line = serializers.PrimaryKeyRelatedField(queryset=PurchaseLine.objects.all())
    quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, min_value=Decimal("0.001"),
    )
    lot_code = serializers.CharField(required=False, allow_blank=True, max_length=64)
    expires_on = serializers.DateField(required=False, allow_null=True)
    serials = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, allow_empty=True,
    )


class PurchaseReceiveSerializer(RejectCompanyMixin, serializers.Serializer):
    lines = PurchaseReceiptLineInputSerializer(many=True, required=False)
    note = serializers.CharField(required=False, allow_blank=True, max_length=240)
```

En `PurchaseOrderWriteSerializer` agrega:

```python
    due_date = serializers.DateField(required=False, allow_null=True)
```

Verifica que `PurchaseLine` esté importado en `serializers.py` (ya lo está para `PurchaseLineSerializer`).

- [ ] **Step 5: Acción del viewset**

En `backend/apps/inventory/views.py`, reemplaza la acción `receive` (líneas 636-642) por:

```python
    @action(detail=True, methods=["post"])
    def receive(self, request, pk=None):
        serializer = PurchaseReceiveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = receive_purchase_order(
            order=self.get_object(), actor=request.user,
            receipt_lines=serializer.validated_data.get("lines") or [],
            note=serializer.validated_data.get("note", ""),
            serials_by_line=request.data.get("serials") or {},
        )
        return Response(PurchaseOrderSerializer(order, context=self.get_serializer_context()).data)
```

Agrega `PurchaseReceiveSerializer` a los imports de serializers del viewset.

- [ ] **Step 6: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_purchase_receipts -v 2`

Expected: PASS (7 pruebas).

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_inventory_api apps.inventory.tests.test_traceability_flows -v 1`

Expected: las pruebas de compras y las no relacionadas con traspasos siguen verdes. Las pruebas de traspaso (`test_inventory_api.TransferTests`, `test_traceability_flows.TransferTraceabilityTest`) quedan rojas en este punto porque el modelo renombró los estados y Task 4 reescribe el servicio de despacho y sus pruebas; se validan al cerrar Task 4 (no se tocan aquí).

---

### Task 3: Pagos a proveedor, saldo y filtro `payment_status`

**Files:**
- Modify: `backend/apps/inventory/services.py` (nuevo `record_supplier_payment`, imports)
- Modify: `backend/apps/inventory/serializers.py` (serializers de pago y orden)
- Modify: `backend/apps/inventory/views.py` (acción `payments`, filtro en `queryset_for_tenant`)
- Test: `backend/apps/inventory/tests/test_supplier_payments.py` (nuevo)

**Interfaces:**
- Consumes: `SupplierPayment`, propiedades de `PurchaseOrder` (Task 1).
- Produce: `record_supplier_payment(*, purchase, amount, method=..., paid_at=None, reference="", actor=None) -> SupplierPayment`; `POST /api/v1/purchases/{id}/payments/`; `GET /api/v1/purchases/?payment_status=pending|partial|paid`; `PurchaseOrderSerializer` con `paid_amount`, `balance_due`, `payment_status`, `payment_status_display`, `payments`.

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `backend/apps/inventory/tests/test_supplier_payments.py`:

```python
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
```

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_supplier_payments -v 2`

Expected: FAIL (404 en `/payments/`, campos de saldo ausentes).

- [ ] **Step 3: Servicio de pago**

En `backend/apps/inventory/services.py`, agrega `SupplierPayment` al import de `.models` y, después de `cancel_purchase_order`, agrega:

```python
def record_supplier_payment(*, purchase, amount, method=SupplierPayment.Method.TRANSFER,
                            paid_at=None, reference="", actor=None):
    with transaction.atomic():
        current = PurchaseOrder.objects.select_for_update().get(pk=purchase.pk)
        if current.status == PurchaseOrder.Status.CANCELED:
            raise InvalidInventoryState("No se registran pagos en una orden cancelada.")
        amount = _decimal(amount)
        if amount == 0:
            raise ValidationError({"amount": "El monto no puede ser cero."})
        payment = SupplierPayment.objects.create(
            company=current.company, purchase=current, amount=amount, method=method,
            paid_at=paid_at or timezone.now(), reference=reference,
            actor=actor if getattr(actor, "is_authenticated", False) else None,
        )
        record_event(
            company=current.company, actor=actor,
            action="purchase_order.payment_registered", instance=current,
            metadata={"payment_id": str(payment.id), "amount": str(amount)},
        )
    return payment
```

- [ ] **Step 4: Serializers**

En `backend/apps/inventory/serializers.py`, agrega `SupplierPayment` al import de `.models` y, antes de `PurchaseOrderSerializer`, agrega:

```python
class SupplierPaymentSerializer(serializers.ModelSerializer):
    purchase = serializers.UUIDField(source="purchase_id", read_only=True)
    method_display = serializers.CharField(source="get_method_display", read_only=True)
    actor_email = serializers.EmailField(source="actor.email", read_only=True, allow_null=True)

    class Meta:
        model = SupplierPayment
        fields = ["id", "purchase", "amount", "method", "method_display", "paid_at",
                  "reference", "actor_email", "created_at"]
        read_only_fields = fields
```

En `PurchaseOrderSerializer` agrega:

```python
    paid_amount = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    balance_due = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    payment_status = serializers.CharField(read_only=True)
    payment_status_display = serializers.SerializerMethodField()
    payments = SupplierPaymentSerializer(many=True, read_only=True)

    def get_payment_status_display(self, obj):
        return PurchaseOrder.PaymentStatus(obj.payment_status).label
```

y agrégalos a `fields` (después de `"total"`), junto con `"due_date"`.

Después de `PurchaseReceiveSerializer`, agrega:

```python
class SupplierPaymentInputSerializer(RejectCompanyMixin, serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    method = serializers.ChoiceField(
        choices=SupplierPayment.Method.choices, default=SupplierPayment.Method.TRANSFER,
    )
    paid_at = serializers.DateTimeField(required=False)
    reference = serializers.CharField(required=False, allow_blank=True, max_length=120)

    def validate_amount(self, value):
        if value == 0:
            raise serializers.ValidationError("El monto no puede ser cero.")
        return value
```

- [ ] **Step 5: Viewset de compras**

En `backend/apps/inventory/views.py`:

1. Importa `Sum`, `OuterRef`, `Subquery`, `Coalesce`, `DecimalField` desde `django.db.models` (según lo que falte) y `SupplierPaymentInputSerializer`, `SupplierPaymentSerializer` desde `.serializers`; `SupplierPayment` y `PurchaseLine` desde `.models` si no están.
2. En `permission_map` agrega `"payments": "purchases.write"`.
3. Reemplaza `queryset_for_tenant` por:

```python
    def queryset_for_tenant(self, tenant):
        queryset = (PurchaseOrder.objects.filter(company=tenant)
                    .select_related("supplier", "warehouse", "created_by")
                    .prefetch_related("lines__product", "payments"))
        params = self.request.query_params
        if params.get("status") in PurchaseOrder.Status.values:
            queryset = queryset.filter(status=params["status"])
        if params.get("supplier"):
            queryset = queryset.filter(supplier_id=params["supplier"])
        if params.get("warehouse"):
            queryset = queryset.filter(warehouse_id=params["warehouse"])
        payment_status = params.get("payment_status")
        if payment_status in PurchaseOrder.PaymentStatus.values:
            paid_total = Coalesce(Subquery(
                SupplierPayment.objects.filter(purchase=OuterRef("pk"))
                .values("purchase").annotate(total=Sum("amount")).values("total"),
                output_field=DecimalField(max_digits=18, decimal_places=2),
            ), Decimal("0"))
            lines_total = Coalesce(Subquery(
                PurchaseLine.objects.filter(purchase=OuterRef("pk"))
                .values("purchase")
                .annotate(total=Sum(F("quantity") * F("unit_cost")))
                .values("total"),
                output_field=DecimalField(max_digits=18, decimal_places=4),
            ), Decimal("0"))
            queryset = queryset.annotate(paid_total=paid_total, lines_total=lines_total)
            if payment_status == PurchaseOrder.PaymentStatus.PAID:
                queryset = queryset.filter(paid_total__gte=F("lines_total"))
            elif payment_status == PurchaseOrder.PaymentStatus.PARTIAL:
                queryset = queryset.filter(paid_total__gt=0, paid_total__lt=F("lines_total"))
            else:
                queryset = queryset.filter(paid_total__lte=0)
        return queryset
```

4. Agrega la acción antes de `cancel`:

```python
    @action(detail=True, methods=["post"])
    def payments(self, request, pk=None):
        order = self.get_object()
        serializer = SupplierPaymentInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payment = record_supplier_payment(
            purchase=order, actor=request.user, **serializer.validated_data,
        )
        return Response(
            SupplierPaymentSerializer(payment).data, status=status.HTTP_201_CREATED,
        )
```

- [ ] **Step 6: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_supplier_payments -v 2`

Expected: PASS (4 pruebas).

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_inventory_api -v 1`

Expected: PASS todo lo de compras e inventario; siguen rojas solo las 4 pruebas de traspaso por el renombre de estados, que Task 4 arregla junto con su servicio.

---

### Task 4: Etapas de traspaso (solicitar, aprobar, despachar)

**Files:**
- Modify: `backend/apps/inventory/services.py:559-605` (nuevos `request_transfer`/`approve_transfer`, `dispatch_transfer` solo desde `approved`)
- Modify: `backend/apps/inventory/views.py:652-710` (acciones del viewset)
- Modify: `backend/apps/inventory/serializers.py:474-506` (líneas y timestamps)
- Modify: `backend/apps/inventory/tests/test_inventory_api.py:245-330` y `tests/test_traceability_flows.py:126-190`
- Test: `backend/apps/inventory/tests/test_transfer_stages.py` (nuevo)

**Interfaces:**
- Produce: `request_transfer(*, transfer, actor=None)`, `approve_transfer(*, transfer, actor=None)`; `dispatch_transfer` exige `approved`; `POST transfers/{id}/request|approve|dispatch`; `TransferSerializer` con `requested_at`, `approved_at`, `received_at` (alias de `completed_at`), y líneas con `received_quantity`.

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `backend/apps/inventory/tests/test_transfer_stages.py`:

```python
from rest_framework import status
from rest_framework.test import APITestCase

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
        self.act(transfer_id, "complete")
        self.assertEqual(self.act(transfer_id, "cancel").status_code, status.HTTP_409_CONFLICT)
```

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_transfer_stages.TransferStageTests -v 2`

Expected: FAIL (404 en `/request/`, `/approve/`, `/receive/`; el despacho desde borrador todavía pasa).

- [ ] **Step 3: Servicios de etapas**

En `backend/apps/inventory/services.py`, antes de `dispatch_transfer`, agrega:

```python
def request_transfer(*, transfer, actor=None):
    with transaction.atomic():
        current = Transfer.objects.select_for_update().get(pk=transfer.pk)
        if current.status == Transfer.Status.REQUESTED:
            return current
        if current.status != Transfer.Status.DRAFT:
            raise InvalidInventoryState("Solo se puede solicitar una transferencia en borrador.")
        if not current.lines.exists():
            raise InventoryError("La transferencia no tiene líneas.")
        current.status = Transfer.Status.REQUESTED
        current.requested_at = timezone.now()
        current.save(update_fields=["status", "requested_at", "updated_at"])
        record_event(company=current.company, actor=actor, action="transfer.requested",
                     instance=current)
    return current


def approve_transfer(*, transfer, actor=None):
    with transaction.atomic():
        current = Transfer.objects.select_for_update().get(pk=transfer.pk)
        if current.status == Transfer.Status.APPROVED:
            return current
        if current.status != Transfer.Status.REQUESTED:
            raise InvalidInventoryState("Solo se puede aprobar una transferencia solicitada.")
        current.status = Transfer.Status.APPROVED
        current.approved_at = timezone.now()
        current.save(update_fields=["status", "approved_at", "updated_at"])
        record_event(company=current.company, actor=actor, action="transfer.approved",
                     instance=current)
    return current
```

En `dispatch_transfer` cambia el estado de origen:

```python
        if current.status == Transfer.Status.DISPATCHED:
            return current
        if current.status != Transfer.Status.APPROVED:
            raise InvalidInventoryState("Solo se puede despachar una transferencia aprobada.")
```

y el estado final:

```python
        current.status = Transfer.Status.DISPATCHED
```

`complete_transfer` se reemplaza en Task 5; por ahora agrega el método nuevo `receive_transfer` en Task 5 y **no** cambies `complete_transfer` todavía. Para que el viewset deje de exponer `/complete/`, haz el cambio de acciones en el paso 4 y deja `complete_transfer` como función auxiliar sin ruta (se elimina en Task 5).

- [ ] **Step 4: Acciones del viewset**

En `backend/apps/inventory/views.py`, en `TransferViewSet` reemplaza `permission_map` y las acciones por:

```python
    permission_map = {
        **INVENTORY_READ, "create": "inventory.write",
        "request": "inventory.write", "approve": "inventory.write",
        "dispatch": "inventory.write", "receive": "inventory.write",
        "cancel": "inventory.write",
        "update": "inventory.write", "partial_update": "inventory.write", "destroy": "inventory.write",
    }
```

```python
    @action(detail=True, methods=["post"])
    def request(self, request, pk=None):
        transfer = request_transfer(transfer=self.get_object(), actor=request.user)
        return Response(TransferSerializer(transfer, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        transfer = approve_transfer(transfer=self.get_object(), actor=request.user)
        return Response(TransferSerializer(transfer, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def dispatch(self, request, pk=None):
        transfer = dispatch_transfer(transfer=self.get_object(), actor=request.user)
        return Response(TransferSerializer(transfer, context=self.get_serializer_context()).data)
```

(las acciones `receive` y `cancel` se agregan en Task 5; deja `cancel` apuntando a `cancel_transfer` como hoy).

Actualiza los imports del viewset: `request_transfer`, `approve_transfer`.

- [ ] **Step 5: Serializers de traspaso**

En `backend/apps/inventory/serializers.py`:

- `TransferLineSerializer` agrega `received_quantity` (Decimal read_only) y lo incluye en `fields`.
- `TransferSerializer` agrega:

```python
    received_at = serializers.DateTimeField(source="completed_at", read_only=True)
    requested_at = serializers.DateTimeField(read_only=True)
    approved_at = serializers.DateTimeField(read_only=True)
```

y en `fields` reemplaza `"completed_at"` por `"requested_at", "approved_at", "received_at"`.

- [ ] **Step 6: Actualizar pruebas existentes de traspasos**

En `backend/apps/inventory/tests/test_inventory_api.py` (`TransferTests`):

- En `test_transfer_dispatch_complete_and_idempotency`: antes de cada `dispatch`, agrega `self.client.post(f"/api/v1/inventory/transfers/{transfer_id}/request/")` y `.../approve/`; deja `/complete/` como está (Task 5 lo cambia a `/receive/`).
- En `test_transfer_insufficient_stock_and_cancel_in_transit`: agrega `request` y `approve` antes de los `dispatch`; el segundo bloque (cancel en tránsito) igual.
- `test_transfer_validation` no cambia.

En `backend/apps/inventory/tests/test_traceability_flows.py` (`TransferTraceabilityTest`):

- `create_transfer` no cambia.
- En `test_transferencia_mueve_lote_y_serie_al_destino` y `test_cancelar_transferencia_restaura_el_lote`: agrega `request` y `approve` antes de `dispatch`; deja `/complete/` como está (Task 5 lo cambia a `/receive/`).

- [ ] **Step 7: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_transfer_stages apps.inventory.tests.test_inventory_api apps.inventory.tests.test_traceability_flows -v 1`

Expected: PASS.

---

### Task 5: Recepción de traspaso con diferencia y stock en tránsito

**Files:**
- Modify: `backend/apps/inventory/services.py` (`receive_transfer`, `cancel_transfer`, eliminar `complete_transfer`)
- Modify: `backend/apps/inventory/serializers.py` (`TransferReceive*`, `StockBalanceSerializer.in_transit`)
- Modify: `backend/apps/inventory/views.py` (acción `receive`, anotación `in_transit` en existencias)
- Test: `backend/apps/inventory/tests/test_transfer_stages.py` (ampliar)

**Interfaces:**
- Produce: `receive_transfer(*, transfer, actor=None, received_lines=None, reason="")`; `POST transfers/{id}/receive/` con `{"lines": [{"line", "received_quantity", "serials"}], "reason"}`; `StockBalanceSerializer.in_transit` (lo expone `GET /api/v1/inventory/stock/`).

- [ ] **Step 1: Escribir las pruebas que fallan**

Agrega al final de `backend/apps/inventory/tests/test_transfer_stages.py`:

```python
from decimal import Decimal

from apps.inventory.models import InventoryMovement, StockBalance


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
```

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_transfer_stages.TransferReceiptDifferenceTests -v 2`

Expected: FAIL (404 en `/receive/`, sin campo `in_transit`).

- [ ] **Step 3: Implementar `receive_transfer` y ajustar cancelación**

En `backend/apps/inventory/services.py`:

1. Elimina `complete_transfer` (líneas 608-625).
2. Ajusta `cancel_transfer`: reemplaza el chequeo `COMPLETED` por `RECEIVED` y el chequeo `IN_TRANSIT` por `DISPATCHED`:

```python
        if current.status == Transfer.Status.RECEIVED:
            raise InvalidInventoryState("Una transferencia recibida no se cancela.")
        if current.status == Transfer.Status.DISPATCHED:
            _move_transfer_stock(
                current, warehouse=current.from_warehouse,
                kind=InventoryMovement.Kind.TRANSFER_IN,
                note=f"Devolución por cancelación {current.number}", actor=actor,
                serial_status=StockSerial.Status.IN_STOCK,
            )
```

3. Agrega después de `dispatch_transfer`:

```python
def receive_transfer(*, transfer, actor=None, received_lines=None, reason=""):
    received_lines = received_lines or {}
    reason = str(reason or "").strip()
    with transaction.atomic():
        current = (Transfer.objects.select_for_update()
                   .select_related("company", "from_warehouse", "to_warehouse").get(pk=transfer.pk))
        if current.status == Transfer.Status.RECEIVED:
            return current
        if current.status != Transfer.Status.DISPATCHED:
            raise InvalidInventoryState("Solo se puede recibir una transferencia despachada.")
        lines = list(current.lines.select_related("product", "variant").order_by("product_id"))
        if not lines:
            raise InventoryError("La transferencia no tiene líneas.")

        received, received_serials = {}, {}
        for line in lines:
            raw = (received_lines.get(str(line.id)) or received_lines.get(line.id)
                   or {})
            if line.product.track_serials:
                dispatched = [str(value) for value in (line.serials or [])]
                if raw.get("serials") is None:
                    values = dispatched
                else:
                    values = _clean_serials(raw["serials"])
                    if not set(values).issubset(set(dispatched)):
                        raise ValidationError(
                            {"lines": f"La serie no pertenece al despacho de {line.product.sku}."}
                        )
                received_serials[line.id] = values
                received[line.id] = Decimal(len(values))
            else:
                quantity = (_decimal(raw["received_quantity"])
                            if raw.get("received_quantity") is not None else line.quantity)
                if quantity < 0 or quantity > line.quantity:
                    raise ValidationError(
                        {"lines": f"La cantidad recibida de {line.product.sku} está fuera de rango."}
                    )
                received[line.id] = quantity

        difference = sum((line.quantity - received[line.id] for line in lines), Decimal("0"))
        if difference > 0 and not reason:
            raise ValidationError({"reason": "Indica el motivo de la diferencia."})

        _move_transfer_stock(
            current, warehouse=current.to_warehouse, kind=InventoryMovement.Kind.TRANSFER_IN,
            note=f"Recepción {current.number}", actor=actor,
            serial_status=StockSerial.Status.IN_STOCK,
        )
        for line in lines:
            missing = line.quantity - received[line.id]
            if missing > 0:
                note = f"Pérdida en tránsito {current.number}: {reason}"[:240]
                if line.product.track_serials:
                    for value in (set(map(str, line.serials or []))
                                  - set(received_serials[line.id])):
                        serial = (StockSerial.objects.select_for_update()
                                  .filter(company=current.company, warehouse=current.to_warehouse,
                                          product=line.product, serial=value,
                                          status=StockSerial.Status.IN_STOCK).first())
                        if serial is None:
                            continue
                        record_movement(
                            company=current.company, warehouse=current.to_warehouse,
                            product=line.product, variant=line.variant,
                            kind=InventoryMovement.Kind.TRANSFER_LOSS,
                            direction=InventoryMovement.Direction.OUT, quantity=Decimal("1"),
                            unit_cost=serial.batch.unit_cost if serial.batch else None,
                            reference_type="transfer", reference_id=current.id,
                            note=note, actor=actor, serial=serial,
                        )
                        serial.status = StockSerial.Status.SCRAPPED
                        serial.save(update_fields=["status", "updated_at"])
                elif line.product.track_batches:
                    record_consumption(
                        company=current.company, warehouse=current.to_warehouse,
                        product=line.product, variant=line.variant,
                        kind=InventoryMovement.Kind.TRANSFER_LOSS, quantity=missing,
                        reference_type="transfer", reference_id=current.id,
                        note=note, actor=actor,
                    )
                else:
                    record_movement(
                        company=current.company, warehouse=current.to_warehouse,
                        product=line.product, variant=line.variant,
                        kind=InventoryMovement.Kind.TRANSFER_LOSS,
                        direction=InventoryMovement.Direction.OUT, quantity=missing,
                        reference_type="transfer", reference_id=current.id,
                        note=note, actor=actor,
                    )
            line.received_quantity = received[line.id]
            line.save(update_fields=["received_quantity", "updated_at"])

        current.status = Transfer.Status.RECEIVED
        current.completed_at = timezone.now()
        current.save(update_fields=["status", "completed_at", "updated_at"])
        record_event(company=current.company, actor=actor, action="transfer.received",
                     instance=current, metadata={"lost": str(difference)})
    return current
```

- [ ] **Step 4: Serializers de recepción**

En `backend/apps/inventory/serializers.py`, después de `TransferWriteSerializer`, agrega:

```python
class TransferReceiveLineInputSerializer(RejectCompanyMixin, serializers.Serializer):
    line = serializers.PrimaryKeyRelatedField(queryset=TransferLine.objects.all())
    received_quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, min_value=Decimal("0"), required=False,
    )
    serials = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, allow_empty=True,
    )


class TransferReceiveSerializer(RejectCompanyMixin, serializers.Serializer):
    lines = TransferReceiveLineInputSerializer(many=True, required=False)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=240)
```

Agrega `in_transit` a `StockBalanceSerializer`:

```python
    in_transit = serializers.SerializerMethodField()
```

```python
    def get_in_transit(self, obj):
        return f"{getattr(obj, 'in_transit', Decimal('0')) or Decimal('0'):.3f}"
```

y agrégalo a `fields` (después de `"available"`).

- [ ] **Step 5: Viewset de traspasos y stock**

En `backend/apps/inventory/views.py`:

1. Reemplaza la acción `complete` por:

```python
    @action(detail=True, methods=["post"])
    def receive(self, request, pk=None):
        serializer = TransferReceiveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        transfer = receive_transfer(
            transfer=self.get_object(), actor=request.user,
            received_lines={item["line"].id: item
                            for item in serializer.validated_data.get("lines") or []},
            reason=serializer.validated_data.get("reason", ""),
        )
        return Response(TransferSerializer(transfer, context=self.get_serializer_context()).data)
```

2. En `StockBalanceViewSet.queryset_for_tenant`, agrega la anotación `in_transit` antes de devolver el queryset:

```python
        in_transit = Subquery(
            TransferLine.objects.filter(
                transfer__company=OuterRef("company"),
                transfer__status=Transfer.Status.DISPATCHED,
                transfer__from_warehouse=OuterRef("warehouse"),
                product=OuterRef("product"),
                variant=OuterRef("variant"),
            ).values("transfer__from_warehouse")
            .annotate(total=Sum("quantity")).values("total"),
            output_field=DecimalField(max_digits=14, decimal_places=3),
        )
        queryset = queryset.annotate(
            in_transit=Coalesce(in_transit, Decimal("0")),
        )
```

3. Actualiza imports: `receive_transfer` (y quita `complete_transfer`), `TransferReceiveSerializer`, `TransferLine`, `Transfer`, `Sum`, `OuterRef`, `Subquery`, `Coalesce`, `DecimalField`, `Decimal`.

4. Cambia en `backend/apps/inventory/tests/test_inventory_api.py` y `backend/apps/inventory/tests/test_traceability_flows.py` cada `/complete/` por `/receive/` (la acción anterior deja de existir).

- [ ] **Step 6: Correr las pruebas**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_transfer_stages -v 2`

Expected: PASS (6 pruebas).

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_inventory_api apps.inventory.tests.test_traceability_flows apps.inventory.tests.test_stock_availability -v 1`

Expected: PASS.

---

### Task 6: Admin, suite completa y checkpoint backend

**Files:**
- Modify: `backend/apps/inventory/admin.py:104-152`
- Verify: suite de inventario, ventas, móvil y auditoría

**Interfaces:**
- Consume todo lo anterior. No produce API nueva.

- [ ] **Step 1: Admin**

En `backend/apps/inventory/admin.py`:

- Importa `SupplierPayment`.
- `PurchaseLineInline.readonly_fields` agrega `"received_quantity"`.
- `PurchaseOrderAdmin.list_display` agrega `"due_date"`.
- `TransferLineInline.readonly_fields` agrega `"received_quantity"`.
- `TransferAdmin.list_display` reemplaza `"completed_at"` por `"requested_at", "approved_at", "completed_at"`.
- Agrega al final del bloque de compras:

```python
@admin.register(SupplierPayment)
class SupplierPaymentAdmin(TenantScopedAdmin):
    list_display = ("paid_at", "purchase", "amount", "method", "reference", "company")
    list_filter = ("method", "company")
    search_fields = ("purchase__number", "reference")
    date_hierarchy = "paid_at"
    readonly_fields = [field.name for field in SupplierPayment._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
```

- [ ] **Step 2: Correr la suite backend completa**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps -v 1`

Expected: PASS, sin fallos.

- [ ] **Step 3: Verificar migraciones y arranque**

Run: `cd backend && python manage.py makemigrations --check --dry-run`

Expected: `No changes detected`.

Run: `cd backend && DJANGO_TESTING=true python manage.py check`

Expected: `System check identified no issues`.

- [ ] **Step 4: Checkpoint backend**

Publica en español un resumen con: pruebas totales, endpoints nuevos (`receive`, `payments`, filtro, `request/approve/dispatch/receive`), y las decisiones (pago inmutable, pérdida de traspaso entra y sale en destino, stock en tránsito como líneas despachadas). **Espera el OK de Carlos antes de la Fase 2.**

---

# Fase 2 — Web

### Task 7: API web de compras y traspasos

**Files:**
- Create: `web/src/api/purchases.ts`, `web/src/api/transfers.ts`
- Modify: `web/src/api/queryKeys.ts`, `web/src/api/runtime.ts`

**Interfaces:**
- Produce: `purchasesApi` (list/get/create/submit/receive/pay/cancel/listSuppliers), `transfersApi` (list/get/create/request/approve/dispatch/receive/cancel), tipos `PurchaseOrder`, `Transfer`, `SupplierOption`; query keys `purchases`, `transfers`, `suppliers`.

- [ ] **Step 1: Crear `web/src/api/purchases.ts`**

```ts
import type { ApiClient } from './client';
import type { Paginated, UUID } from './types';

export type PurchaseStatus =
  | 'draft' | 'ordered' | 'partially_received' | 'received' | 'canceled';
export type PaymentStatus = 'pending' | 'partial' | 'paid';

export type SupplierOption = { id: UUID; name: string; active: boolean };

export type SupplierPayment = {
  id: UUID;
  purchase: UUID;
  amount: string;
  method: string;
  method_display: string;
  paid_at: string;
  reference: string;
  actor_email: string | null;
  created_at: string;
};

export type PurchaseLine = {
  id: UUID;
  product: UUID;
  product_name: string;
  product_sku: string;
  variant: UUID | null;
  variant_name: string | null;
  quantity: string;
  received_quantity: string;
  pending_quantity: string;
  unit_cost: string;
  lot_code: string;
  expires_on: string | null;
  subtotal: string;
};

export type PurchaseOrder = {
  id: UUID;
  company: UUID;
  number: string;
  supplier: UUID;
  supplier_name: string;
  warehouse: UUID;
  warehouse_name: string;
  status: PurchaseStatus;
  status_display: string;
  expected_at: string | null;
  due_date: string | null;
  ordered_at: string | null;
  received_at: string | null;
  canceled_at: string | null;
  notes: string;
  lines: PurchaseLine[];
  total: string;
  paid_amount: string;
  balance_due: string;
  payment_status: PaymentStatus;
  payment_status_display: string;
  payments: SupplierPayment[];
  created_by_email: string | null;
  created_at: string;
  updated_at: string;
};

export type PurchaseListParams = {
  page?: number;
  status?: PurchaseStatus;
  payment_status?: PaymentStatus;
  supplier?: UUID;
  warehouse?: UUID;
};

export type PurchaseLineInput = {
  product: UUID;
  variant?: UUID | null;
  quantity: string;
  unit_cost?: string;
  lot_code?: string;
  expires_on?: string | null;
};

export type PurchaseInput = {
  supplier: UUID;
  warehouse: UUID;
  expected_at?: string | null;
  due_date?: string | null;
  notes?: string;
  lines: PurchaseLineInput[];
};

export type ReceiptLineInput = {
  line: UUID;
  quantity: string;
  lot_code?: string;
  expires_on?: string | null;
  serials?: string[];
};

export type PaymentInput = {
  amount: string;
  method: string;
  paid_at?: string;
  reference?: string;
};

export function createPurchasesApi(client: ApiClient) {
  return {
    list: (params: PurchaseListParams = {}) =>
      client.get<Paginated<PurchaseOrder>>('/api/v1/purchases/', { ...params }),
    get: (id: UUID) => client.get<PurchaseOrder>(`/api/v1/purchases/${id}/`),
    create: (payload: PurchaseInput) =>
      client.post<PurchaseOrder>('/api/v1/purchases/', payload),
    submit: (id: UUID) =>
      client.post<PurchaseOrder>(`/api/v1/purchases/${id}/submit/`, {}),
    receive: (id: UUID, payload: { lines?: ReceiptLineInput[]; note?: string }) =>
      client.post<PurchaseOrder>(`/api/v1/purchases/${id}/receive/`, payload),
    pay: (id: UUID, payload: PaymentInput) =>
      client.post<SupplierPayment>(`/api/v1/purchases/${id}/payments/`, payload),
    cancel: (id: UUID, reason: string) =>
      client.post<PurchaseOrder>(`/api/v1/purchases/${id}/cancel/`, { reason }),
    listSuppliers: () =>
      client.get<Paginated<SupplierOption>>('/api/v1/inventory/suppliers/', { page_size: 100 }),
  };
}
```

- [ ] **Step 2: Crear `web/src/api/transfers.ts`**

```ts
import type { ApiClient } from './client';
import type { Paginated, UUID } from './types';

export type TransferStatus =
  | 'draft' | 'requested' | 'approved' | 'dispatched' | 'received' | 'canceled';

export type TransferLine = {
  id: UUID;
  product: UUID;
  product_name: string;
  product_sku: string;
  variant: UUID | null;
  variant_name: string | null;
  quantity: string;
  received_quantity: string;
  unit_cost: string;
  serials: string[];
};

export type Transfer = {
  id: UUID;
  company: UUID;
  number: string;
  from_warehouse: UUID;
  from_warehouse_name: string;
  to_warehouse: UUID;
  to_warehouse_name: string;
  status: TransferStatus;
  status_display: string;
  requested_at: string | null;
  approved_at: string | null;
  dispatched_at: string | null;
  received_at: string | null;
  canceled_at: string | null;
  notes: string;
  lines: TransferLine[];
  created_by_email: string | null;
  created_at: string;
  updated_at: string;
};

export type TransferListParams = { page?: number; status?: TransferStatus; warehouse?: UUID };

export type TransferLineInput = {
  product: UUID;
  variant?: UUID | null;
  quantity: string;
  serials?: string[];
};

export type TransferInput = {
  from_warehouse: UUID;
  to_warehouse: UUID;
  notes?: string;
  lines: TransferLineInput[];
};

export type TransferReceiveLineInput = {
  line: UUID;
  received_quantity?: string;
  serials?: string[];
};

export function createTransfersApi(client: ApiClient) {
  const action = (id: UUID, name: string, body: unknown = {}) =>
    client.post<Transfer>(`/api/v1/inventory/transfers/${id}/${name}/`, body);
  return {
    list: (params: TransferListParams = {}) =>
      client.get<Paginated<Transfer>>('/api/v1/inventory/transfers/', { ...params }),
    get: (id: UUID) => client.get<Transfer>(`/api/v1/inventory/transfers/${id}/`),
    create: (payload: TransferInput) =>
      client.post<Transfer>('/api/v1/inventory/transfers/', payload),
    request: (id: UUID) => action(id, 'request'),
    approve: (id: UUID) => action(id, 'approve'),
    dispatch: (id: UUID) => action(id, 'dispatch'),
    receive: (id: UUID, payload: { lines?: TransferReceiveLineInput[]; reason?: string }) =>
      action(id, 'receive', payload),
    cancel: (id: UUID, reason: string) => action(id, 'cancel', { reason }),
  };
}
```

- [ ] **Step 3: Query keys y runtime**

En `web/src/api/queryKeys.ts` agrega los imports de tipos `PurchaseListParams`/`TransferListParams` y las claves:

```ts
  purchases: (companyId: UUID, params: PurchaseListParams) => list('purchases', companyId, params),
  transfers: (companyId: UUID, params: TransferListParams) => list('transfers', companyId, params),
  suppliers: (companyId: UUID) => ['suppliers', companyId] as const,
```

En `web/src/api/runtime.ts` agrega:

```ts
import { createPurchasesApi } from './purchases';
import { createTransfersApi } from './transfers';
```

```ts
export const purchasesApi = createPurchasesApi(apiClient);
export const transfersApi = createTransfersApi(apiClient);
```

- [ ] **Step 4: Verificar tipos**

Run: `cd web && npx tsc --noEmit -p tsconfig.app.json`

Expected: sin errores nuevos.

---

### Task 8: Pestaña Compras

**Files:**
- Create: `web/src/features/inventory/InventoryPurchasesTab.tsx`, `InventoryPurchasesTab.test.tsx`

**Interfaces:**
- Consume `purchasesApi`, `inventoryApi.listWarehouses/listProducts`, `queryKeys.purchases/suppliers/inventoryWarehouses/inventoryProducts`, `formatMoney`, `formatQuantity`, `formatDateLabel`.
- Produce: `<InventoryPurchasesTab />` con listado, filtros estado/pago, alta, pedir, recibir parcial, pagar y cancelar.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `web/src/features/inventory/InventoryPurchasesTab.test.tsx`:

```tsx
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { PurchaseOrder } from '../../api/purchases';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue, makeBootstrap } from '../../test/factories';
import { server } from '../../test/server';
import { InventoryPurchasesTab } from './InventoryPurchasesTab';

function renderTab() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider
      value={makeAuthValue({
        bootstrap: makeBootstrap({ permissions: ['inventory.read', 'purchases.read', 'purchases.write'] }),
      })}
    >
      <QueryClientProvider client={client}>
        <InventoryPurchasesTab />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

const line = {
  id: 'line-1', product: 'product-1', product_name: 'Shampoo', product_sku: 'SKU-1',
  variant: null, variant_name: null, quantity: '5.000', received_quantity: '2.000',
  pending_quantity: '3.000', unit_cost: '1000.0000', lot_code: '', expires_on: null,
  subtotal: '5000.0000',
};

const purchase: PurchaseOrder = {
  id: 'po-1', company: 'company-a', number: 'OC-100', supplier: 'sup-1',
  supplier_name: 'Distribuidora Sur', warehouse: 'wh-1', warehouse_name: 'Central',
  status: 'partially_received', status_display: 'Recibida parcialmente',
  expected_at: null, due_date: '2026-12-15', ordered_at: '2026-12-01T10:00:00Z',
  received_at: null, canceled_at: null, notes: '', lines: [line], total: '5000.0000',
  paid_amount: '2000.00', balance_due: '3000.00', payment_status: 'partial',
  payment_status_display: 'Abonada', payments: [], created_by_email: 'owner@agenda.app',
  created_at: '', updated_at: '',
};

function mockCatalogs() {
  server.use(
    http.get('http://api.test/api/v1/inventory/suppliers/', () =>
      HttpResponse.json({ count: 1, next: null, previous: null, results: [
        { id: 'sup-1', name: 'Distribuidora Sur', active: true },
      ] })),
    http.get('http://api.test/api/v1/inventory/warehouses/', () =>
      HttpResponse.json({ count: 1, next: null, previous: null, results: [
        { id: 'wh-1', name: 'Central', code: 'C', active: true, branch: null },
      ] })),
    http.get('http://api.test/api/v1/inventory/products/', () =>
      HttpResponse.json({ count: 1, next: null, previous: null, results: [
        { id: 'product-1', sku: 'SKU-1', name: 'Shampoo', track_batches: false,
          track_serials: false, active: true, kind: 'stock', cost: '1000' },
      ] })),
  );
}

describe('InventoryPurchasesTab', () => {
  test('lista compras con saldo y estado de pago', async () => {
    mockCatalogs();
    server.use(http.get('http://api.test/api/v1/purchases/', () =>
      HttpResponse.json({ count: 1, next: null, previous: null, results: [purchase] })));
    renderTab();
    expect(await screen.findByText('OC-100')).toBeInTheDocument();
    expect(screen.getByText('Distribuidora Sur')).toBeInTheDocument();
    expect(screen.getByText('Abonada')).toBeInTheDocument();
    expect(screen.getByText('$ 3.000')).toBeInTheDocument();
  });

  test('recibe lo pendiente de una línea', async () => {
    mockCatalogs();
    let payload: unknown = null;
    server.use(
      http.get('http://api.test/api/v1/purchases/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [purchase] })),
      http.post('http://api.test/api/v1/purchases/po-1/receive/', async ({ request }) => {
        payload = await request.json();
        return HttpResponse.json({ ...purchase, status: 'received', status_display: 'Recibida' });
      }),
    );
    renderTab();
    await userEvent.click(await screen.findByRole('button', { name: 'Recibir' }));
    expect(await screen.findByText('Recibir compra OC-100')).toBeInTheDocument();
    const input = screen.getByLabelText('Recibir SKU-1');
    await userEvent.clear(input);
    await userEvent.type(input, '3');
    await userEvent.click(screen.getByRole('button', { name: 'Registrar recepción' }));
    await waitFor(() => expect(payload).not.toBeNull());
    expect(payload).toMatchObject({ lines: [{ line: 'line-1', quantity: '3' }] });
  });

  test('registra un pago parcial', async () => {
    mockCatalogs();
    let payload: unknown = null;
    server.use(
      http.get('http://api.test/api/v1/purchases/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [purchase] })),
      http.post('http://api.test/api/v1/purchases/po-1/payments/', async ({ request }) => {
        payload = await request.json();
        return HttpResponse.json({ id: 'pay-1' }, { status: 201 });
      }),
    );
    renderTab();
    await userEvent.click(await screen.findByRole('button', { name: 'Pagar' }));
    const amount = screen.getByLabelText('Monto');
    await userEvent.clear(amount);
    await userEvent.type(amount, '3000');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar pago' }));
    await waitFor(() => expect(payload).toMatchObject({ amount: '3000' }));
  });
});
```

- [ ] **Step 2: Correr la prueba y ver que falla**

Run: `cd web && npx vitest run src/features/inventory/InventoryPurchasesTab.test.tsx`

Expected: FAIL (módulo `InventoryPurchasesTab` no existe).

- [ ] **Step 3: Implementar la pestaña**

Crea `web/src/features/inventory/InventoryPurchasesTab.tsx`:

```tsx
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { queryKeys } from '../../api/queryKeys';
import type {
  PaymentStatus, PurchaseOrder, PurchaseStatus, ReceiptLineInput,
} from '../../api/purchases';
import { inventoryApi, purchasesApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select, Textarea } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatDateLabel } from '../../lib/dates';
import { formatMoney, formatQuantity } from '../../lib/format';

const PAGE_SIZE = 10;
const STATUS_LABELS: Record<PurchaseStatus, string> = {
  draft: 'Borrador', ordered: 'Pedida', partially_received: 'Recibida parcialmente',
  received: 'Recibida', canceled: 'Cancelada',
};
const PAYMENT_LABELS: Record<PaymentStatus, string> = {
  pending: 'Pendiente', partial: 'Abonada', paid: 'Pagada',
};
const PAYMENT_CLASS: Record<PaymentStatus, string> = {
  pending: 'bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-300',
  partial: 'bg-sky-50 text-sky-700 dark:bg-sky-950 dark:text-sky-300',
  paid: 'bg-success-soft text-success',
};
const METHODS = [
  ['transfer', 'Transferencia'], ['cash', 'Efectivo'], ['card', 'Tarjeta'],
  ['check', 'Cheque'], ['other', 'Otro'],
] as const;

function StatusBadge({ order }: { order: PurchaseOrder }) {
  return (
    <span className={`inline-flex rounded-full px-2.5 py-1 text-[11px] font-semibold ${PAYMENT_CLASS[order.payment_status]}`}>
      {PAYMENT_LABELS[order.payment_status]}
    </span>
  );
}

export function InventoryPurchasesTab() {
  const { company, can } = useAuth();
  const companyId = company?.id ?? '';
  const canWrite = can('purchases.write');
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<PurchaseStatus | ''>('');
  const [paymentStatus, setPaymentStatus] = useState<PaymentStatus | ''>('');
  const [page, setPage] = useState(1);
  const [receiving, setReceiving] = useState<PurchaseOrder | null>(null);
  const [paying, setPaying] = useState<PurchaseOrder | null>(null);
  const [error, setError] = useState('');

  const params = {
    page,
    ...(status ? { status } : {}),
    ...(paymentStatus ? { payment_status: paymentStatus } : {}),
  };
  const ordersQuery = useQuery({
    queryKey: queryKeys.purchases(companyId, params),
    queryFn: () => purchasesApi.list(params),
    enabled: Boolean(company),
  });
  const suppliersQuery = useQuery({
    queryKey: queryKeys.suppliers(companyId),
    queryFn: () => purchasesApi.listSuppliers(),
    enabled: Boolean(company),
  });
  const warehousesQuery = useQuery({
    queryKey: queryKeys.inventoryWarehouses(companyId),
    queryFn: () => inventoryApi.listWarehouses(),
    enabled: Boolean(company),
  });
  const productsQuery = useQuery({
    queryKey: queryKeys.inventoryProducts(companyId, { kind: 'stock', active: true, page_size: 200 }),
    queryFn: () => inventoryApi.listProducts({ kind: 'stock', active: true, page_size: 200 }),
    enabled: Boolean(company),
  });

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['purchases', companyId] });
    queryClient.invalidateQueries({ queryKey: ['inventory-stock', companyId] });
  };
  const run = (action: () => Promise<unknown>) => {
    setError('');
    action().then(refresh).catch((cause: Error) => setError(cause.message));
  };
  const submitMutation = useMutation({
    mutationFn: (order: PurchaseOrder) => purchasesApi.submit(order.id),
    onSuccess: refresh,
    onError: (cause: Error) => setError(cause.message),
  });
  const cancelMutation = useMutation({
    mutationFn: (order: PurchaseOrder) => purchasesApi.cancel(order.id, 'Cancelada desde el panel'),
    onSuccess: refresh,
    onError: (cause: Error) => setError(cause.message),
  });

  const orders = ordersQuery.data?.results ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Estado" htmlFor="purchases-status">
            <Select
              id="purchases-status"
              value={status}
              onChange={(event) => {
                setStatus(event.target.value as PurchaseStatus | '');
                setPage(1);
              }}
            >
              <option value="">Todos</option>
              {Object.entries(STATUS_LABELS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </Select>
          </Field>
          <Field label="Pago" htmlFor="purchases-payment">
            <Select
              id="purchases-payment"
              value={paymentStatus}
              onChange={(event) => {
                setPaymentStatus(event.target.value as PaymentStatus | '');
                setPage(1);
              }}
            >
              <option value="">Todos</option>
              {Object.entries(PAYMENT_LABELS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </Select>
          </Field>
        </div>
        <Button type="button" onClick={() => setCreating(true)} disabled={!canWrite}>
          Nueva compra
        </Button>
      </div>

      {error ? <ErrorBanner message={error} /> : null}

      {ordersQuery.isLoading ? <Skeleton rows={4} /> : null}
      {!ordersQuery.isLoading && orders.length === 0 ? (
        <EmptyState title="Sin compras" description="Crea una orden de compra para recibir stock y registrar pagos." />
      ) : null}
      {orders.length > 0 ? (
        <div className="overflow-x-auto rounded-card border border-line">
          <table className="w-full text-left text-sm">
            <thead className="bg-surface text-[11px] uppercase tracking-[0.12em] text-muted">
              <tr>
                <th className="px-3 py-2">Número</th>
                <th className="px-3 py-2">Proveedor</th>
                <th className="px-3 py-2">Estado</th>
                <th className="px-3 py-2 text-right">Total</th>
                <th className="px-3 py-2 text-right">Pagado</th>
                <th className="px-3 py-2 text-right">Saldo</th>
                <th className="px-3 py-2">Pago</th>
                <th className="px-3 py-2">Vence</th>
                <th className="px-3 py-2">Acciones</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((order) => (
                <tr key={order.id} className="border-t border-line">
                  <td className="px-3 py-2 font-semibold text-ink">{order.number}</td>
                  <td className="px-3 py-2">{order.supplier_name}</td>
                  <td className="px-3 py-2">{order.status_display}</td>
                  <td className="px-3 py-2 text-right">{formatMoney(order.total)}</td>
                  <td className="px-3 py-2 text-right">{formatMoney(order.paid_amount)}</td>
                  <td className="px-3 py-2 text-right">{formatMoney(order.balance_due)}</td>
                  <td className="px-3 py-2"><StatusBadge order={order} /></td>
                  <td className="px-3 py-2">{order.due_date ? formatDateLabel(order.due_date) : '—'}</td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-1">
                      {canWrite && order.status === 'draft' ? (
                        <Button variant="secondary" type="button" onClick={() => submitMutation.mutate(order)}>
                          Pedir
                        </Button>
                      ) : null}
                      {canWrite && (order.status === 'ordered' || order.status === 'partially_received') ? (
                        <Button variant="secondary" type="button" onClick={() => setReceiving(order)}>
                          Recibir
                        </Button>
                      ) : null}
                      {canWrite && order.status !== 'canceled' ? (
                        <Button variant="secondary" type="button" onClick={() => setPaying(order)}>
                          Pagar
                        </Button>
                      ) : null}
                      {canWrite && order.status !== 'received' && order.status !== 'canceled' ? (
                        <Button variant="ghost" type="button" onClick={() => cancelMutation.mutate(order)}>
                          Cancelar
                        </Button>
                      ) : null}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <Pagination page={page} pageSize={PAGE_SIZE} count={ordersQuery.data?.count ?? 0} onPage={setPage} />

      <ReceiveDialog
        order={receiving}
        onClose={() => setReceiving(null)}
        onDone={() => { setReceiving(null); refresh(); }}
      />
      <PaymentDialog
        order={paying}
        onClose={() => setPaying(null)}
        onDone={() => { setPaying(null); refresh(); }}
      />
    </div>
  );
}
```

> `setCreating` y `CreatePurchaseDialog` se agregan en el paso 4; usa el mismo patrón de `Dialog` y los catálogos ya cargados (`suppliersQuery`, `warehousesQuery`, `productsQuery`).

- [ ] **Step 4: Implementar los diálogos**

En el mismo archivo agrega (antes de `InventoryPurchasesTab` está bien, después del componente):

```tsx
function ReceiveDialog({ order, onClose, onDone }: {
  order: PurchaseOrder | null; onClose: () => void; onDone: () => void;
}) {
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [error, setError] = useState('');
  const pending = order?.lines.filter((line) => Number(line.pending_quantity) > 0) ?? [];

  const change = (lineId: string, value: string) =>
    setQuantities((current) => ({ ...current, [lineId]: value }));

  const submit = () => {
    if (!order) return;
    const lines: ReceiptLineInput[] = pending
      .map((line) => ({
        line: line.id,
        quantity: quantities[line.id] ?? line.pending_quantity,
      }))
      .filter((line) => Number(line.quantity) > 0);
    if (lines.length === 0) {
      setError('Indica al menos una cantidad a recibir.');
      return;
    }
    purchasesApi.receive(order.id, { lines })
      .then(onDone)
      .catch((cause: Error) => setError(cause.message));
  };

  return (
    <Dialog
      open={Boolean(order)}
      onOpenChange={(value) => { if (!value) onClose(); }}
      title={order ? `Recibir compra ${order.number}` : 'Recibir compra'}
      footer={
        <div className="flex justify-end gap-2">
          <Button variant="ghost" type="button" onClick={onClose}>Cerrar</Button>
          <Button type="button" onClick={submit}>Registrar recepción</Button>
        </div>
      }
    >
      <div className="space-y-3">
        {error ? <ErrorBanner message={error} /> : null}
        {pending.length === 0 ? <p className="text-sm text-muted">No quedan cantidades pendientes.</p> : null}
        {pending.map((line) => (
          <Field key={line.id} label={`${line.product_name} · pendiente ${formatQuantity(line.pending_quantity)}`} htmlFor={`receive-${line.id}`}>
            <Input
              id={`receive-${line.id}`}
              aria-label={`Recibir ${line.product_sku}`}
              type="number"
              min="0.001"
              step="0.001"
              max={line.pending_quantity}
              value={quantities[line.id] ?? line.pending_quantity}
              onChange={(event) => change(line.id, event.target.value)}
            />
          </Field>
        ))}
      </div>
    </Dialog>
  );
}

function PaymentDialog({ order, onClose, onDone }: {
  order: PurchaseOrder | null; onClose: () => void; onDone: () => void;
}) {
  const [amount, setAmount] = useState('');
  const [method, setMethod] = useState('transfer');
  const [reference, setReference] = useState('');
  const [error, setError] = useState('');
  const open = Boolean(order);
  const effectiveAmount = amount || order?.balance_due || '';

  const submit = () => {
    if (!order) return;
    purchasesApi.pay(order.id, { amount: effectiveAmount, method, reference })
      .then(onDone)
      .catch((cause: Error) => setError(cause.message));
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(value) => { if (!value) onClose(); }}
      title={order ? `Registrar pago ${order.number}` : 'Registrar pago'}
      footer={
        <div className="flex justify-end gap-2">
          <Button variant="ghost" type="button" onClick={onClose}>Cerrar</Button>
          <Button type="button" onClick={submit}>Guardar pago</Button>
        </div>
      }
    >
      <div className="space-y-3">
        {error ? <ErrorBanner message={error} /> : null}
        <Field label={`Monto (saldo ${formatMoney(order?.balance_due)})`} htmlFor="payment-amount">
          <Input id="payment-amount" aria-label="Monto" type="number" step="0.01"
            value={effectiveAmount} onChange={(event) => setAmount(event.target.value)} />
        </Field>
        <Field label="Método" htmlFor="payment-method">
          <Select id="payment-method" aria-label="Método" value={method}
            onChange={(event) => setMethod(event.target.value)}>
            {METHODS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
        </Field>
        <Field label="Referencia" htmlFor="payment-reference">
          <Input id="payment-reference" aria-label="Referencia" value={reference}
            onChange={(event) => setReference(event.target.value)} />
        </Field>
      </div>
    </Dialog>
  );
}
```

- [ ] **Step 5: Crear el diálogo de alta**

Agrega `const [creating, setCreating] = useState(false);` al componente y, junto a los otros diálogos:

```tsx
      <CreatePurchaseDialog
        open={creating}
        onClose={() => setCreating(false)}
        onDone={() => { setCreating(false); refresh(); }}
        suppliers={suppliersQuery.data?.results ?? []}
        warehouses={warehousesQuery.data?.results ?? []}
        products={productsQuery.data?.results ?? []}
      />
```

y al final del archivo:

```tsx
type LineDraft = { product: string; quantity: string; unit_cost: string; lot_code: string; expires_on: string };

function CreatePurchaseDialog({ open, onClose, onDone, suppliers, warehouses, products }: {
  open: boolean;
  onClose: () => void;
  onDone: () => void;
  suppliers: { id: string; name: string }[];
  warehouses: { id: string; name: string }[];
  products: { id: string; name: string; sku: string; track_batches: boolean }[];
}) {
  const [supplier, setSupplier] = useState('');
  const [warehouse, setWarehouse] = useState('');
  const [dueDate, setDueDate] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<LineDraft[]>([{ product: '', quantity: '1', unit_cost: '0', lot_code: '', expires_on: '' }]);
  const [error, setError] = useState('');

  const update = (index: number, patch: Partial<LineDraft>) =>
    setLines((current) => current.map((line, position) => position === index ? { ...line, ...patch } : line));

  const submit = () => {
    const payload = {
      supplier, warehouse,
      ...(dueDate ? { due_date: dueDate } : {}),
      notes,
      lines: lines.filter((line) => line.product).map((line) => ({
        product: line.product,
        quantity: line.quantity,
        unit_cost: line.unit_cost,
        ...(line.lot_code ? { lot_code: line.lot_code } : {}),
        ...(line.expires_on ? { expires_on: line.expires_on } : {}),
      })),
    };
    if (!payload.supplier || !payload.warehouse || payload.lines.length === 0) {
      setError('Completa proveedor, bodega y al menos una línea.');
      return;
    }
    purchasesApi.create(payload).then(onDone).catch((cause: Error) => setError(cause.message));
  };

  return (
    <Dialog open={open} onOpenChange={(value) => { if (!value) onClose(); }}
      title="Nueva compra" wide
      footer={<div className="flex justify-end gap-2">
        <Button variant="ghost" type="button" onClick={onClose}>Cerrar</Button>
        <Button type="button" onClick={submit}>Crear compra</Button>
      </div>}>
      <div className="space-y-3">
        {error ? <ErrorBanner message={error} /> : null}
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Proveedor" htmlFor="purchase-supplier">
            <Select id="purchase-supplier" value={supplier}
              onChange={(event) => setSupplier(event.target.value)}>
              <option value="">Selecciona</option>
              {suppliers.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </Field>
          <Field label="Bodega" htmlFor="purchase-warehouse">
            <Select id="purchase-warehouse" value={warehouse}
              onChange={(event) => setWarehouse(event.target.value)}>
              <option value="">Selecciona</option>
              {warehouses.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </Field>
          <Field label="Vencimiento del pago" htmlFor="purchase-due">
            <Input id="purchase-due" type="date" value={dueDate}
              onChange={(event) => setDueDate(event.target.value)} />
          </Field>
          <Field label="Notas" htmlFor="purchase-notes">
            <Textarea id="purchase-notes" value={notes}
              onChange={(event) => setNotes(event.target.value)} />
          </Field>
        </div>
        {lines.map((line, index) => {
          const product = products.find((item) => item.id === line.product);
          return (
            <div key={index} className="grid gap-2 rounded-card border border-line p-3 sm:grid-cols-5">
              <Field label="Producto" htmlFor={`purchase-line-${index}`}>
                <Select id={`purchase-line-${index}`} value={line.product}
                  onChange={(event) => update(index, { product: event.target.value })}>
                  <option value="">Selecciona</option>
                  {products.map((item) => (
                    <option key={item.id} value={item.id}>{item.sku} · {item.name}</option>
                  ))}
                </Select>
              </Field>
              <Field label="Cantidad" htmlFor={`purchase-qty-${index}`}>
                <Input id={`purchase-qty-${index}`} type="number" step="0.001" value={line.quantity}
                  onChange={(event) => update(index, { quantity: event.target.value })} />
              </Field>
              <Field label="Costo unitario" htmlFor={`purchase-cost-${index}`}>
                <Input id={`purchase-cost-${index}`} type="number" step="0.01" value={line.unit_cost}
                  onChange={(event) => update(index, { unit_cost: event.target.value })} />
              </Field>
              {product?.track_batches ? (
                <>
                  <Field label="Lote" htmlFor={`purchase-lot-${index}`}>
                    <Input id={`purchase-lot-${index}`} value={line.lot_code}
                      onChange={(event) => update(index, { lot_code: event.target.value })} />
                  </Field>
                  <Field label="Vence" htmlFor={`purchase-exp-${index}`}>
                    <Input id={`purchase-exp-${index}`} type="date" value={line.expires_on}
                      onChange={(event) => update(index, { expires_on: event.target.value })} />
                  </Field>
                </>
              ) : <span />}
            </div>
          );
        })}
        <Button variant="secondary" type="button"
          onClick={() => setLines((current) => [...current, { product: '', quantity: '1', unit_cost: '0', lot_code: '', expires_on: '' }])}>
          Agregar línea
        </Button>
      </div>
    </Dialog>
  );
}
```

- [ ] **Step 6: Correr la prueba**

Run: `cd web && npx vitest run src/features/inventory/InventoryPurchasesTab.test.tsx`

Expected: PASS (3 pruebas).

---

### Task 9: Pestaña Traspasos

**Files:**
- Create: `web/src/features/inventory/InventoryTransfersTab.tsx`, `InventoryTransfersTab.test.tsx`

**Interfaces:**
- Consume `transfersApi`, `inventoryApi.listWarehouses/listProducts`; produce pestaña con etapas, alta, recepción con diferencia.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `web/src/features/inventory/InventoryTransfersTab.test.tsx`:

```tsx
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { Transfer } from '../../api/transfers';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue, makeBootstrap } from '../../test/factories';
import { server } from '../../test/server';
import { InventoryTransfersTab } from './InventoryTransfersTab';

function renderTab() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <AuthContext.Provider
      value={makeAuthValue({
        bootstrap: makeBootstrap({ permissions: ['inventory.read', 'inventory.write'] }),
      })}
    >
      <QueryClientProvider client={client}>
        <InventoryTransfersTab />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

const transfer: Transfer = {
  id: 'tr-1', company: 'company-a', number: 'TR-100', from_warehouse: 'wh-1',
  from_warehouse_name: 'Central', to_warehouse: 'wh-2', to_warehouse_name: 'Anexo',
  status: 'approved', status_display: 'Aprobada', requested_at: '2026-12-01T10:00:00Z',
  approved_at: '2026-12-01T11:00:00Z', dispatched_at: null, received_at: null,
  canceled_at: null, notes: '', created_by_email: 'owner@agenda.app', created_at: '', updated_at: '',
  lines: [{
    id: 'tl-1', product: 'product-1', product_name: 'Shampoo', product_sku: 'SKU-1',
    variant: null, variant_name: null, quantity: '4.000', received_quantity: '0.000',
    unit_cost: '0.0000', serials: [],
  }],
};

function mockCatalogs() {
  server.use(
    http.get('http://api.test/api/v1/inventory/warehouses/', () =>
      HttpResponse.json({ count: 2, next: null, previous: null, results: [
        { id: 'wh-1', name: 'Central', code: 'C', active: true, branch: null },
        { id: 'wh-2', name: 'Anexo', code: 'A', active: true, branch: null },
      ] })),
    http.get('http://api.test/api/v1/inventory/products/', () =>
      HttpResponse.json({ count: 1, next: null, previous: null, results: [
        { id: 'product-1', sku: 'SKU-1', name: 'Shampoo', track_batches: false,
          track_serials: false, active: true, kind: 'stock', cost: '1000' },
      ] })),
  );
}

describe('InventoryTransfersTab', () => {
  test('muestra la etapa y despacha una transferencia aprobada', async () => {
    mockCatalogs();
    let called = false;
    server.use(
      http.get('http://api.test/api/v1/inventory/transfers/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [transfer] })),
      http.post('http://api.test/api/v1/inventory/transfers/tr-1/dispatch/', () => {
        called = true;
        return HttpResponse.json({ ...transfer, status: 'dispatched', status_display: 'Despachada' });
      }),
    );
    renderTab();
    expect(await screen.findByText('TR-100')).toBeInTheDocument();
    expect(screen.getByText('Aprobada')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Despachar' }));
    await waitFor(() => expect(called).toBe(true));
  });

  test('recibe con diferencia y exige motivo', async () => {
    mockCatalogs();
    let payload: unknown = null;
    server.use(
      http.get('http://api.test/api/v1/inventory/transfers/', () =>
        HttpResponse.json({ count: 1, next: null, previous: null, results: [
          { ...transfer, status: 'dispatched', status_display: 'Despachada' },
        ] })),
      http.post('http://api.test/api/v1/inventory/transfers/tr-1/receive/', async ({ request }) => {
        payload = await request.json();
        return HttpResponse.json({ ...transfer, status: 'received', status_display: 'Recibida' });
      }),
    );
    renderTab();
    await userEvent.click(await screen.findByRole('button', { name: 'Recibir' }));
    const input = screen.getByLabelText('Recibir SKU-1');
    await userEvent.clear(input);
    await userEvent.type(input, '3');
    await userEvent.type(screen.getByLabelText('Motivo'), 'Faltó una caja');
    await userEvent.click(screen.getByRole('button', { name: 'Registrar recepción' }));
    await waitFor(() => expect(payload).toMatchObject({
      lines: [{ line: 'tl-1', received_quantity: '3' }],
      reason: 'Faltó una caja',
    }));
  });
});
```

- [ ] **Step 2: Correr la prueba y ver que falla**

Run: `cd web && npx vitest run src/features/inventory/InventoryTransfersTab.test.tsx`

Expected: FAIL (módulo no existe).

- [ ] **Step 3: Implementar la pestaña**

Crea `web/src/features/inventory/InventoryTransfersTab.tsx`:

```tsx
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { queryKeys } from '../../api/queryKeys';
import { inventoryApi, transfersApi } from '../../api/runtime';
import type {
  Transfer, TransferReceiveLineInput, TransferStatus,
} from '../../api/transfers';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select, Textarea } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatQuantity } from '../../lib/format';

const PAGE_SIZE = 10;
const STATUS_LABELS: Record<TransferStatus, string> = {
  draft: 'Borrador', requested: 'Solicitada', approved: 'Aprobada',
  dispatched: 'Despachada', received: 'Recibida', canceled: 'Cancelada',
};
const STATUS_CLASS: Record<TransferStatus, string> = {
  draft: 'bg-surface text-muted',
  requested: 'bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-300',
  approved: 'bg-sky-50 text-sky-700 dark:bg-sky-950 dark:text-sky-300',
  dispatched: 'bg-indigo-50 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300',
  received: 'bg-success-soft text-success',
  canceled: 'bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300',
};

export function InventoryTransfersTab() {
  const { company, can } = useAuth();
  const companyId = company?.id ?? '';
  const canWrite = can('inventory.write');
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<TransferStatus | ''>('');
  const [page, setPage] = useState(1);
  const [receiving, setReceiving] = useState<Transfer | null>(null);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');

  const params = { page, ...(status ? { status } : {}) };
  const transfersQuery = useQuery({
    queryKey: queryKeys.transfers(companyId, params),
    queryFn: () => transfersApi.list(params),
    enabled: Boolean(company),
  });
  const warehousesQuery = useQuery({
    queryKey: queryKeys.inventoryWarehouses(companyId),
    queryFn: () => inventoryApi.listWarehouses(),
    enabled: Boolean(company),
  });
  const productsQuery = useQuery({
    queryKey: queryKeys.inventoryProducts(companyId, { kind: 'stock', active: true, page_size: 200 }),
    queryFn: () => inventoryApi.listProducts({ kind: 'stock', active: true, page_size: 200 }),
    enabled: Boolean(company),
  });

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['transfers', companyId] });
    queryClient.invalidateQueries({ queryKey: ['inventory-stock', companyId] });
  };
  const action = (transfer: Transfer, name: 'request' | 'approve' | 'dispatch' | 'cancel') => {
    setError('');
    const call = name === 'cancel'
      ? transfersApi.cancel(transfer.id, 'Cancelada desde el panel')
      : transfersApi[name](transfer.id);
    call.then(refresh).catch((cause: Error) => setError(cause.message));
  };

  const transfers = transfersQuery.data?.results ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <Field label="Estado" htmlFor="transfers-status">
          <Select id="transfers-status" value={status}
            onChange={(event) => {
              setStatus(event.target.value as TransferStatus | '');
              setPage(1);
            }}>
            <option value="">Todas</option>
            {Object.entries(STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </Select>
        </Field>
        <Button type="button" onClick={() => setCreating(true)} disabled={!canWrite}>
          Nuevo traspaso
        </Button>
      </div>

      {error ? <ErrorBanner message={error} /> : null}
      {transfersQuery.isLoading ? <Skeleton rows={4} /> : null}
      {!transfersQuery.isLoading && transfers.length === 0 ? (
        <EmptyState title="Sin traspasos" description="Crea un traspaso y recórrelo por sus etapas." />
      ) : null}
      {transfers.length > 0 ? (
        <div className="space-y-3">
          {transfers.map((transfer) => (
            <article key={transfer.id} className="rounded-card border border-line bg-panel p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="font-semibold text-ink">{transfer.number}</p>
                  <p className="text-sm text-muted">
                    {transfer.from_warehouse_name} → {transfer.to_warehouse_name}
                  </p>
                </div>
                <span className={`inline-flex rounded-full px-2.5 py-1 text-[11px] font-semibold ${STATUS_CLASS[transfer.status]}`}>
                  {transfer.status_display}
                </span>
              </div>
              <ul className="mt-2 text-sm text-muted">
                {transfer.lines.map((line) => (
                  <li key={line.id}>
                    {line.product_sku} · {formatQuantity(line.quantity)} · recibido {formatQuantity(line.received_quantity)}
                  </li>
                ))}
              </ul>
              {canWrite ? (
                <div className="mt-3 flex flex-wrap gap-2">
                  {transfer.status === 'draft' ? (
                    <Button variant="secondary" type="button" onClick={() => action(transfer, 'request')}>Solicitar</Button>
                  ) : null}
                  {transfer.status === 'requested' ? (
                    <Button variant="secondary" type="button" onClick={() => action(transfer, 'approve')}>Aprobar</Button>
                  ) : null}
                  {transfer.status === 'approved' ? (
                    <Button variant="secondary" type="button" onClick={() => action(transfer, 'dispatch')}>Despachar</Button>
                  ) : null}
                  {transfer.status === 'dispatched' ? (
                    <Button variant="secondary" type="button" onClick={() => setReceiving(transfer)}>Recibir</Button>
                  ) : null}
                  {transfer.status !== 'received' && transfer.status !== 'canceled' ? (
                    <Button variant="ghost" type="button" onClick={() => action(transfer, 'cancel')}>Cancelar</Button>
                  ) : null}
                </div>
              ) : null}
            </article>
          ))}
        </div>
      ) : null}

      <Pagination page={page} pageSize={PAGE_SIZE} count={transfersQuery.data?.count ?? 0} onPage={setPage} />

      <TransferReceiveDialog transfer={receiving} onClose={() => setReceiving(null)}
        onDone={() => { setReceiving(null); refresh(); }} />
      <CreateTransferDialog open={creating} onClose={() => setCreating(false)}
        onDone={() => { setCreating(false); refresh(); }}
        warehouses={warehousesQuery.data?.results ?? []}
        products={productsQuery.data?.results ?? []} />
    </div>
  );
}
```

- [ ] **Step 4: Implementar diálogos**

Al final del archivo:

```tsx
function TransferReceiveDialog({ transfer, onClose, onDone }: {
  transfer: Transfer | null; onClose: () => void; onDone: () => void;
}) {
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');

  const submit = () => {
    if (!transfer) return;
    const lines: TransferReceiveLineInput[] = transfer.lines.map((line) => ({
      line: line.id,
      received_quantity: quantities[line.id] ?? line.quantity,
      ...(line.serials.length > 0 ? { serials: line.serials } : {}),
    }));
    transfersApi.receive(transfer.id, { lines, reason })
      .then(onDone)
      .catch((cause: Error) => setError(cause.message));
  };

  return (
    <Dialog open={Boolean(transfer)} onOpenChange={(value) => { if (!value) onClose(); }}
      title={transfer ? `Recibir traspaso ${transfer.number}` : 'Recibir traspaso'}
      footer={<div className="flex justify-end gap-2">
        <Button variant="ghost" type="button" onClick={onClose}>Cerrar</Button>
        <Button type="button" onClick={submit}>Registrar recepción</Button>
      </div>}>
      <div className="space-y-3">
        {error ? <ErrorBanner message={error} /> : null}
        {transfer?.lines.map((line) => (
          <Field key={line.id} label={`${line.product_name} · despachado ${formatQuantity(line.quantity)}`} htmlFor={`transfer-${line.id}`}>
            <Input id={`transfer-${line.id}`} aria-label={`Recibir ${line.product_sku}`}
              type="number" min="0" step="0.001" max={line.quantity}
              value={quantities[line.id] ?? line.quantity}
              onChange={(event) => setQuantities((current) => ({ ...current, [line.id]: event.target.value }))} />
          </Field>
        ))}
        <Field label="Motivo de la diferencia" htmlFor="transfer-reason">
          <Textarea id="transfer-reason" aria-label="Motivo" value={reason}
            onChange={(event) => setReason(event.target.value)} />
        </Field>
      </div>
    </Dialog>
  );
}

type LineDraft = { product: string; quantity: string; serials: string };

function CreateTransferDialog({ open, onClose, onDone, warehouses, products }: {
  open: boolean; onClose: () => void; onDone: () => void;
  warehouses: { id: string; name: string }[];
  products: { id: string; name: string; sku: string; track_serials: boolean }[];
}) {
  const [fromWarehouse, setFromWarehouse] = useState('');
  const [toWarehouse, setToWarehouse] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<LineDraft[]>([{ product: '', quantity: '1', serials: '' }]);
  const [error, setError] = useState('');

  const submit = () => {
    const payload = {
      from_warehouse: fromWarehouse,
      to_warehouse: toWarehouse,
      notes,
      lines: lines.filter((line) => line.product).map((line) => ({
        product: line.product,
        quantity: line.quantity,
        ...(line.serials.trim()
          ? { serials: line.serials.split(/[\n,]+/).map((value) => value.trim()).filter(Boolean) }
          : {}),
      })),
    };
    if (!payload.from_warehouse || !payload.to_warehouse || payload.lines.length === 0) {
      setError('Elige bodegas y al menos una línea.');
      return;
    }
    transfersApi.create(payload).then(onDone).catch((cause: Error) => setError(cause.message));
  };

  return (
    <Dialog open={open} onOpenChange={(value) => { if (!value) onClose(); }}
      title="Nuevo traspaso" wide
      footer={<div className="flex justify-end gap-2">
        <Button variant="ghost" type="button" onClick={onClose}>Cerrar</Button>
        <Button type="button" onClick={submit}>Crear traspaso</Button>
      </div>}>
      <div className="space-y-3">
        {error ? <ErrorBanner message={error} /> : null}
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Origen" htmlFor="transfer-from">
            <Select id="transfer-from" value={fromWarehouse}
              onChange={(event) => setFromWarehouse(event.target.value)}>
              <option value="">Selecciona</option>
              {warehouses.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </Field>
          <Field label="Destino" htmlFor="transfer-to">
            <Select id="transfer-to" value={toWarehouse}
              onChange={(event) => setToWarehouse(event.target.value)}>
              <option value="">Selecciona</option>
              {warehouses.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </Field>
        </div>
        {lines.map((line, index) => {
          const product = products.find((item) => item.id === line.product);
          return (
            <div key={index} className="grid gap-2 rounded-card border border-line p-3 sm:grid-cols-3">
              <Field label="Producto" htmlFor={`transfer-line-${index}`}>
                <Select id={`transfer-line-${index}`} value={line.product}
                  onChange={(event) => setLines((current) => current.map((item, position) =>
                    position === index ? { ...item, product: event.target.value } : item))}>
                  <option value="">Selecciona</option>
                  {products.map((item) => (
                    <option key={item.id} value={item.id}>{item.sku} · {item.name}</option>
                  ))}
                </Select>
              </Field>
              <Field label="Cantidad" htmlFor={`transfer-qty-${index}`}>
                <Input id={`transfer-qty-${index}`} type="number" step="0.001" value={line.quantity}
                  onChange={(event) => setLines((current) => current.map((item, position) =>
                    position === index ? { ...item, quantity: event.target.value } : item))} />
              </Field>
              {product?.track_serials ? (
                <Field label="Series (una por línea)" htmlFor={`transfer-serials-${index}`}>
                  <Textarea id={`transfer-serials-${index}`} value={line.serials}
                    onChange={(event) => setLines((current) => current.map((item, position) =>
                      position === index ? { ...item, serials: event.target.value } : item))} />
                </Field>
              ) : <span />}
            </div>
          );
        })}
        <Field label="Notas" htmlFor="transfer-notes">
          <Textarea id="transfer-notes" value={notes}
            onChange={(event) => setNotes(event.target.value)} />
        </Field>
        <Button variant="secondary" type="button"
          onClick={() => setLines((current) => [...current, { product: '', quantity: '1', serials: '' }])}>
          Agregar línea
        </Button>
      </div>
    </Dialog>
  );
}
```

- [ ] **Step 5: Correr la prueba**

Run: `cd web && npx vitest run src/features/inventory/InventoryTransfersTab.test.tsx`

Expected: PASS (2 pruebas).

---

### Task 10: Integración, build/lint y validación visual + checkpoint web

**Files:**
- Modify: `web/src/features/inventory/InventoryPage.tsx`, `InventoryPage.test.tsx`

**Interfaces:**
- Consume las dos pestañas nuevas. Produce la página con 7 pestañas.

- [ ] **Step 1: Actualizar la prueba de la página**

En `web/src/features/inventory/InventoryPage.test.tsx`, amplía el mock de permisos a `['inventory.read', 'purchases.read', 'purchases.write']`, mockea `purchases`/`transfers`/`supliers`/catálogos (mismo patrón MSW de las pruebas de pestañas) y agrega una prueba:

```tsx
  test('abre las pestañas Compras y Traspasos', async () => {
    renderPage();
    expect(screen.getByRole('tab', { name: 'Compras' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Traspasos' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('tab', { name: 'Compras' }));
    expect(await screen.findByText('Sin compras')).toBeInTheDocument();
  });
```

(usa los mismos handlers de catálogo que en `InventoryPurchasesTab.test.tsx`; `Sin compras` es el `EmptyState` de la pestaña).

- [ ] **Step 2: Correr la prueba y ver que falla**

Run: `cd web && npx vitest run src/features/inventory/InventoryPage.test.tsx`

Expected: FAIL (pestañas no existen).

- [ ] **Step 3: Integrar**

En `web/src/features/inventory/InventoryPage.tsx`:

- Importa las pestañas nuevas.
- Agrega a `TABS`: `{ value: 'purchases', label: 'Compras' }` y `{ value: 'transfers', label: 'Traspasos' }` (después de `stock`).
- Agrega los bloques de render:

```tsx
      {tab === 'purchases' ? (
        <section role="tabpanel" id="inventory-panel-purchases" aria-labelledby="inventory-tab-purchases">
          <InventoryPurchasesTab />
        </section>
      ) : null}
      {tab === 'transfers' ? (
        <section role="tabpanel" id="inventory-panel-transfers" aria-labelledby="inventory-tab-transfers">
          <InventoryTransfersTab />
        </section>
      ) : null}
```

- Actualiza la descripción del `PageHeader` para mencionar compras y traspasos.

- [ ] **Step 4: Verificación web**

Run: `cd web && npx vitest run src/features/inventory`
Run: `cd web && npm test -- --run --maxWorkers=4`
Run: `cd web && npm run build`
Run: `cd web && npm run lint`

Expected: todas las pruebas PASS, build OK, lint sin errores nuevos.

- [ ] **Step 5: Validación visual (claro y oscuro)**

1. Levanta backend y Vite si no están: `cd backend && python manage.py runserver 127.0.0.1:8000` y `cd web && npm run dev`.
2. En el navegador integrado, entra con la cuenta demo (`prueba-autoservicio`), abre Inventario → Compras y Traspasos, en tema claro y oscuro (`evaluate_script` cambiando la clase de tema si la app lo permite).
3. Verifica: alta de compra, recepción parcial, pago con saldo, flujo completo de traspaso y recepción con diferencia y motivo. Revisa consola/red sin errores 4xx/5xx inesperados.

- [ ] **Step 6: Checkpoint web**

Resume en español las pestañas nuevas y sus flujos, con capturas o descripción de la validación claro/oscuro. **Espera el OK de Carlos antes de la Fase 3.**

---

# Fase 3 — Flutter

### Task 11: Modelos y estado (compras/traspasos)

**Files:**
- Modify: `mobile/lib/data/models.dart`, `mobile/lib/state/app_state.dart`
- Test: `mobile/test/purchases_state_test.dart`, `mobile/test/transfers_state_test.dart` (nuevos), `mobile/test/models_test.dart` (ampliado)

**Interfaces:**
- Produce: `SupplierRecord`, `PurchaseLineRecord`, `SupplierPaymentRecord`, `PurchaseRecord`, `TransferLineRecord`, `TransferRecord`; en `AppState`: `suppliers`, `purchases`, `transfers`, `purchasingBusy`, `loadPurchasingData()`, `createPurchase(...)`, `submitPurchase(id)`, `receivePurchase(id, lines)`, `payPurchase(...)`, `cancelPurchase(id, reason)`, `createTransfer(...)`, `transferAction(...)`, `receiveTransfer(...)`, `cancelTransfer(...)`.

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `mobile/test/purchases_state_test.dart`:

```dart
import 'package:agenda_mobile/data/api_client.dart';
import 'package:agenda_mobile/data/local_store.dart';
import 'package:agenda_mobile/state/app_state.dart';
import 'package:flutter_test/flutter_test.dart';

class _RecordingApi extends ApiClient {
  _RecordingApi() : super(baseUrl: 'http://fake');

  final List<String> calls = [];
  final List<Object?> bodies = [];

  Map<String, dynamic> purchase({String status = 'partially_received'}) => {
        'id': 'po-1', 'number': 'OC-100', 'supplier_name': 'Distribuidora Sur',
        'warehouse_name': 'Central', 'status': status, 'status_display': 'Recibida parcialmente',
        'total': '5000.0000', 'paid_amount': '2000.00', 'balance_due': '3000.00',
        'payment_status': 'partial', 'payment_status_display': 'Abonada',
        'lines': [
          {'id': 'line-1', 'product_name': 'Shampoo', 'product_sku': 'SKU-1',
           'quantity': '5.000', 'received_quantity': '2.000', 'pending_quantity': '3.000',
           'unit_cost': '1000.0000'},
        ],
        'payments': <dynamic>[],
      };

  @override
  Future<List<Map<String, dynamic>>> getList(String path,
      {Map<String, String>? query}) async {
    calls.add('GET $path');
    if (path == '/api/v1/purchases/') return [purchase()];
    if (path == '/api/v1/inventory/suppliers/') {
      return [{'id': 'sup-1', 'name': 'Distribuidora Sur', 'active': true}];
    }
    return const [];
  }

  @override
  Future<Map<String, dynamic>> postMap(String path,
      {Object? body, bool authenticated = true}) async {
    calls.add('POST $path');
    bodies.add(body);
    return purchase(status: 'received');
  }
}

void main() {
  test('carga compras, proveedores y recibe lo pendiente', () async {
    final api = _RecordingApi();
    final state = AppState(api: api, store: await LocalStore.memory());
    await state.loadPurchasingData();
    expect(state.purchases.single.number, 'OC-100');
    expect(state.purchases.single.balanceDue, '3000.00');
    expect(state.suppliers.single.name, 'Distribuidora Sur');

    await state.receivePurchase('po-1', [
      {'line': 'line-1', 'quantity': '3'},
    ]);
    expect(api.calls, contains('POST /api/v1/purchases/po-1/receive/'));
    expect(api.bodies.first, {
      'lines': [{'line': 'line-1', 'quantity': '3'}],
    });
  });
}
```

Crea `mobile/test/transfers_state_test.dart`:

```dart
import 'package:agenda_mobile/data/api_client.dart';
import 'package:agenda_mobile/data/local_store.dart';
import 'package:agenda_mobile/state/app_state.dart';
import 'package:flutter_test/flutter_test.dart';

class _RecordingApi extends ApiClient {
  _RecordingApi() : super(baseUrl: 'http://fake');

  final List<String> calls = [];
  final List<Object?> bodies = [];

  Map<String, dynamic> transfer({String status = 'dispatched'}) => {
        'id': 'tr-1', 'number': 'TR-100', 'from_warehouse_name': 'Central',
        'to_warehouse_name': 'Anexo', 'status': status, 'status_display': 'Despachada',
        'lines': [
          {'id': 'tl-1', 'product_name': 'Shampoo', 'product_sku': 'SKU-1',
           'quantity': '4.000', 'received_quantity': '0.000', 'unit_cost': '0.0000',
           'serials': <dynamic>[]},
        ],
      };

  @override
  Future<List<Map<String, dynamic>>> getList(String path,
      {Map<String, String>? query}) async {
    calls.add('GET $path');
    if (path == '/api/v1/inventory/transfers/') return [transfer()];
    return const [];
  }

  @override
  Future<Map<String, dynamic>> postMap(String path,
      {Object? body, bool authenticated = true}) async {
    calls.add('POST $path');
    bodies.add(body);
    return transfer(status: 'received');
  }
}

void main() {
  test('recorre etapas y registra la diferencia con motivo', () async {
    final api = _RecordingApi();
    final state = AppState(api: api, store: await LocalStore.memory());
    await state.loadPurchasingData();
    expect(state.transfers.single.toWarehouseName, 'Anexo');

    await state.transferAction('tr-1', 'dispatch');
    expect(api.calls, contains('POST /api/v1/inventory/transfers/tr-1/dispatch/'));

    await state.receiveTransfer('tr-1', lines: [
      {'line': 'tl-1', 'received_quantity': '3'},
    ], reason: 'Faltó una caja');
    expect(api.bodies.last, {
      'lines': [{'line': 'tl-1', 'received_quantity': '3'}],
      'reason': 'Faltó una caja',
    });
  });
}
```

- [ ] **Step 2: Correrlas y ver que fallan**

Run: `cd mobile && flutter test test/purchases_state_test.dart test/transfers_state_test.dart`

Expected: FAIL (getters/acciones no existen).

- [ ] **Step 3: Modelos**

En `mobile/lib/data/models.dart` agrega:

```dart
class SupplierRecord {
  SupplierRecord(this.raw);
  final Map<String, dynamic> raw;
  String get id => '${raw['id']}';
  String get name => '${raw['name'] ?? ''}';
}

class PurchaseLineRecord {
  PurchaseLineRecord(this.raw);
  final Map<String, dynamic> raw;
  String get id => '${raw['id']}';
  String get productName => '${raw['product_name'] ?? ''}';
  String get productSku => '${raw['product_sku'] ?? ''}';
  String get quantity => '${raw['quantity'] ?? '0'}';
  String get receivedQuantity => '${raw['received_quantity'] ?? '0'}';
  String get pendingQuantity => '${raw['pending_quantity'] ?? '0'}';
  String get unitCost => '${raw['unit_cost'] ?? '0'}';
}

class SupplierPaymentRecord {
  SupplierPaymentRecord(this.raw);
  final Map<String, dynamic> raw;
  String get id => '${raw['id']}';
  String get amount => '${raw['amount'] ?? '0'}';
  String get methodDisplay => '${raw['method_display'] ?? ''}';
  String get paidAt => '${raw['paid_at'] ?? ''}';
  String get reference => '${raw['reference'] ?? ''}';
}

class PurchaseRecord {
  PurchaseRecord(this.raw);
  final Map<String, dynamic> raw;
  String get id => '${raw['id']}';
  String get number => '${raw['number'] ?? ''}';
  String get supplierName => '${raw['supplier_name'] ?? ''}';
  String get warehouseName => '${raw['warehouse_name'] ?? ''}';
  String get status => '${raw['status'] ?? ''}';
  String get statusDisplay => '${raw['status_display'] ?? ''}';
  String get total => '${raw['total'] ?? '0'}';
  String get paidAmount => '${raw['paid_amount'] ?? '0'}';
  String get balanceDue => '${raw['balance_due'] ?? '0'}';
  String get paymentStatus => '${raw['payment_status'] ?? ''}';
  String get paymentStatusDisplay => '${raw['payment_status_display'] ?? ''}';
  String get dueDate => raw['due_date'] == null ? '' : '${raw['due_date']}';
  List<PurchaseLineRecord> get lines =>
      ((raw['lines'] as List?) ?? const []).whereType<Map>().map(PurchaseLineRecord.new).toList();
  List<SupplierPaymentRecord> get payments =>
      ((raw['payments'] as List?) ?? const []).whereType<Map>().map(SupplierPaymentRecord.new).toList();
}

class TransferLineRecord {
  TransferLineRecord(this.raw);
  final Map<String, dynamic> raw;
  String get id => '${raw['id']}';
  String get productName => '${raw['product_name'] ?? ''}';
  String get productSku => '${raw['product_sku'] ?? ''}';
  String get quantity => '${raw['quantity'] ?? '0'}';
  String get receivedQuantity => '${raw['received_quantity'] ?? '0'}';
  List<String> get serials =>
      ((raw['serials'] as List?) ?? const []).map((value) => '$value').toList();
}

class TransferRecord {
  TransferRecord(this.raw);
  final Map<String, dynamic> raw;
  String get id => '${raw['id']}';
  String get number => '${raw['number'] ?? ''}';
  String get fromWarehouseName => '${raw['from_warehouse_name'] ?? ''}';
  String get toWarehouseName => '${raw['to_warehouse_name'] ?? ''}';
  String get status => '${raw['status'] ?? ''}';
  String get statusDisplay => '${raw['status_display'] ?? ''}';
  List<TransferLineRecord> get lines =>
      ((raw['lines'] as List?) ?? const []).whereType<Map>().map(TransferLineRecord.new).toList();
}
```

- [ ] **Step 4: Estado**

En `mobile/lib/state/app_state.dart` agrega los campos (junto a `notifications`):

```dart
  List<SupplierRecord> suppliers = [];
  List<PurchaseRecord> purchases = [];
  List<TransferRecord> transfers = [];
  bool purchasingBusy = false;
  String? purchasingError;
```

y los métodos (al final de la clase, antes del cierre):

```dart
  Future<void> loadPurchasingData() async {
    purchasingBusy = true;
    purchasingError = null;
    notifyListeners();
    try {
      final purchasesRows = await api.getList('/api/v1/purchases/', query: {'page_size': '100'});
      final transferRows =
          await api.getList('/api/v1/inventory/transfers/', query: {'page_size': '100'});
      final supplierRows =
          await api.getList('/api/v1/inventory/suppliers/', query: {'page_size': '100'});
      purchases = purchasesRows.map(PurchaseRecord.new).toList();
      transfers = transferRows.map(TransferRecord.new).toList();
      suppliers = supplierRows
          .map(SupplierRecord.new)
          .where((supplier) => '${supplier.raw['active'] ?? true}' != 'false')
          .toList();
    } catch (error) {
      purchasingError = '$error';
    } finally {
      purchasingBusy = false;
      notifyListeners();
    }
  }

  Future<void> createPurchase({
    required String supplierId,
    required String warehouseId,
    String? dueDate,
    String notes = '',
    required List<Map<String, dynamic>> lines,
  }) async {
    await api.postMap('/api/v1/purchases/', body: {
      'supplier': supplierId,
      'warehouse': warehouseId,
      if (dueDate != null && dueDate.isNotEmpty) 'due_date': dueDate,
      'notes': notes,
      'lines': lines,
    });
    await loadPurchasingData();
  }

  Future<void> submitPurchase(String id) async {
    await api.postMap('/api/v1/purchases/$id/submit/');
    await loadPurchasingData();
  }

  Future<void> receivePurchase(String id, List<Map<String, dynamic>> lines) async {
    await api.postMap('/api/v1/purchases/$id/receive/', body: {'lines': lines});
    await loadPurchasingData();
  }

  Future<void> payPurchase(
    String id, {
    required String amount,
    required String method,
    String reference = '',
  }) async {
    await api.postMap('/api/v1/purchases/$id/payments/', body: {
      'amount': amount,
      'method': method,
      'reference': reference,
    });
    await loadPurchasingData();
  }

  Future<void> cancelPurchase(String id, String reason) async {
    await api.postMap('/api/v1/purchases/$id/cancel/', body: {'reason': reason});
    await loadPurchasingData();
  }

  Future<void> createTransfer({
    required String fromWarehouseId,
    required String toWarehouseId,
    String notes = '',
    required List<Map<String, dynamic>> lines,
  }) async {
    await api.postMap('/api/v1/inventory/transfers/', body: {
      'from_warehouse': fromWarehouseId,
      'to_warehouse': toWarehouseId,
      'notes': notes,
      'lines': lines,
    });
    await loadPurchasingData();
  }

  Future<void> transferAction(String id, String action) async {
    await api.postMap('/api/v1/inventory/transfers/$id/$action/');
    await loadPurchasingData();
  }

  Future<void> receiveTransfer(
    String id, {
    List<Map<String, dynamic>> lines = const [],
    String reason = '',
  }) async {
    await api.postMap('/api/v1/inventory/transfers/$id/receive/', body: {
      if (lines.isNotEmpty) 'lines': lines,
      if (reason.isNotEmpty) 'reason': reason,
    });
    await loadPurchasingData();
  }

  Future<void> cancelTransfer(String id, String reason) async {
    await api.postMap('/api/v1/inventory/transfers/$id/cancel/', body: {'reason': reason});
    await loadPurchasingData();
  }
```

- [ ] **Step 5: Correr las pruebas**

Run: `cd mobile && flutter test test/purchases_state_test.dart test/transfers_state_test.dart test/models_test.dart`

Expected: PASS.

---

### Task 12: Pantalla Compras

**Files:**
- Create: `mobile/lib/screens/purchases_screen.dart`
- Modify: `mobile/lib/screens/inventory_screen.dart` (accesos)
- Test: `mobile/test/purchases_screen_test.dart` (nuevo)

**Interfaces:**
- Consume `AppState` (Task 11). Produce pantalla con lista, estados, acciones y hojas de recepción/pago.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `mobile/test/purchases_screen_test.dart`:

```dart
import 'package:agenda_mobile/core/theme.dart';
import 'package:agenda_mobile/data/api_client.dart';
import 'package:agenda_mobile/data/local_store.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/purchases_screen.dart';
import 'package:agenda_mobile/state/app_state.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

void main() {
  testWidgets('muestra compras con saldo y estado de pago', (tester) async {
    final state = AppState(api: ApiClient(baseUrl: 'http://fake'), store: await LocalStore.memory());
    state.purchases = [
      PurchaseRecord({
        'id': 'po-1', 'number': 'OC-100', 'supplier_name': 'Distribuidora Sur',
        'warehouse_name': 'Central', 'status': 'partially_received',
        'status_display': 'Recibida parcialmente', 'total': '5000',
        'paid_amount': '2000', 'balance_due': '3000', 'payment_status': 'partial',
        'payment_status_display': 'Abonada', 'lines': <dynamic>[], 'payments': <dynamic>[],
      }),
    ];
    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: state,
        child: MaterialApp(theme: buildAgendaTheme(), home: const PurchasesScreen()),
      ),
    );
    expect(find.text('Compras'), findsWidgets);
    expect(find.text('OC-100'), findsOneWidget);
    expect(find.textContaining('3.000'), findsWidgets);
  });
}
```

- [ ] **Step 2: Correrla y ver que falla**

Run: `cd mobile && flutter test test/purchases_screen_test.dart`

Expected: FAIL (pantalla no existe).

- [ ] **Step 3: Implementar la pantalla**

Crea `mobile/lib/screens/purchases_screen.dart`:

```dart
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../data/models.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';

class PurchasesScreen extends StatefulWidget {
  const PurchasesScreen({super.key});

  @override
  State<PurchasesScreen> createState() => _PurchasesScreenState();
}

class _PurchasesScreenState extends State<PurchasesScreen> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      context.read<AppState>().loadPurchasingData();
    });
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final canWrite = app.can('purchases.write');
    return Scaffold(
      floatingActionButton: canWrite
          ? FloatingActionButton.extended(
              onPressed: () => _openCreate(context),
              icon: const Icon(Icons.add_rounded),
              label: const Text('Nueva compra'),
            )
          : null,
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: () => context.read<AppState>().loadPurchasingData(),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 120),
            children: [
              const ScreenHeader(title: 'Compras', subtitle: 'Órdenes, recepciones y pagos'),
              if (app.purchasingError != null) ErrorNote(app.purchasingError!),
              if (app.purchasingBusy) const LinearProgressIndicator(),
              if (app.purchases.isEmpty && !app.purchasingBusy)
                const EmptyState(
                  icon: Icons.shopping_cart_outlined,
                  title: 'Sin compras',
                  message: 'Crea una orden para recibir stock.',
                ),
              for (final purchase in app.purchases) ...[
                const SizedBox(height: 10),
                _PurchaseCard(purchase: purchase, canWrite: canWrite),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _openCreate(BuildContext context) async {
    final created = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (_) => const PurchaseCreateSheet(),
    );
    if (created == true && mounted) {
      context.read<AppState>().loadPurchasingData();
    }
  }
}

class _PurchaseCard extends StatelessWidget {
  const _PurchaseCard({required this.purchase, required this.canWrite});

  final PurchaseRecord purchase;
  final bool canWrite;

  String get _tone => switch (purchase.status) {
        'received' => 'success',
        'canceled' => 'danger',
        'partially_received' || 'ordered' => 'warning',
        _ => 'neutral',
      };

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text('${purchase.number} · ${purchase.supplierName}',
                    style: const TextStyle(fontWeight: FontWeight.w700)),
              ),
              StatusPill(label: purchase.statusDisplay, tone: _tone),
            ],
          ),
          const SizedBox(height: 6),
          Text('Total ${purchase.total} · Pagado ${purchase.paidAmount} · Saldo ${purchase.balanceDue}',
              style: Theme.of(context).textTheme.bodySmall),
          Text('Pago: ${purchase.paymentStatusDisplay}${purchase.dueDate.isEmpty ? '' : ' · vence ${purchase.dueDate}'}',
              style: Theme.of(context).textTheme.bodySmall),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            children: [
              if (canWrite && purchase.status == 'draft')
                OutlinedButton(
                  onPressed: () => app.submitPurchase(purchase.id),
                  child: const Text('Pedir'),
                ),
              if (canWrite && (purchase.status == 'ordered' || purchase.status == 'partially_received'))
                OutlinedButton(
                  onPressed: () => showModalBottomSheet<bool>(
                    context: context,
                    isScrollControlled: true,
                    builder: (_) => PurchaseReceiveSheet(purchase: purchase),
                  ).then((done) {
                    if (done == true) app.loadPurchasingData();
                  }),
                  child: const Text('Recibir'),
                ),
              if (canWrite && purchase.status != 'canceled')
                OutlinedButton(
                  onPressed: () => showModalBottomSheet<bool>(
                    context: context,
                    isScrollControlled: true,
                    builder: (_) => PurchasePaymentSheet(purchase: purchase),
                  ).then((done) {
                    if (done == true) app.loadPurchasingData();
                  }),
                  child: const Text('Pagar'),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class PurchaseReceiveSheet extends StatefulWidget {
  const PurchaseReceiveSheet({super.key, required this.purchase});
  final PurchaseRecord purchase;

  @override
  State<PurchaseReceiveSheet> createState() => _PurchaseReceiveSheetState();
}

class _PurchaseReceiveSheetState extends State<PurchaseReceiveSheet> {
  late final Map<String, TextEditingController> _controllers = {
    for (final line in widget.purchase.lines) line.id: TextEditingController(text: line.pendingQuantity),
  };
  String? _error;
  bool _saving = false;

  @override
  void dispose() {
    for (final controller in _controllers.values) {
      controller.dispose();
    }
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() { _saving = true; _error = null; });
    final lines = widget.purchase.lines
        .map((line) => {'line': line.id, 'quantity': _controllers[line.id]!.text})
        .where((line) => (double.tryParse('${line['quantity']}') ?? 0) > 0)
        .toList();
    try {
      await context.read<AppState>().receivePurchase(widget.purchase.id, lines);
      if (mounted) Navigator.of(context).pop(true);
    } catch (error) {
      setState(() { _saving = false; _error = '$error'; });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(
        left: 20, right: 20, top: 16, bottom: MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Recibir ${widget.purchase.number}',
              style: Theme.of(context).textTheme.titleLarge),
          if (_error != null) ErrorNote(_error!),
          for (final line in widget.purchase.lines)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: TextField(
                controller: _controllers[line.id],
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: '${line.productSku} · pendiente ${line.pendingQuantity}',
                ),
              ),
            ),
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: _saving ? null : _submit,
              child: Text(_saving ? 'Guardando…' : 'Registrar recepción'),
            ),
          ),
        ],
      ),
    );
  }
}

class PurchasePaymentSheet extends StatefulWidget {
  const PurchasePaymentSheet({super.key, required this.purchase});
  final PurchaseRecord purchase;

  @override
  State<PurchasePaymentSheet> createState() => _PurchasePaymentSheetState();
}

class _PurchasePaymentSheetState extends State<PurchasePaymentSheet> {
  late final TextEditingController _amount =
      TextEditingController(text: widget.purchase.balanceDue);
  final _reference = TextEditingController();
  String _method = 'transfer';
  String? _error;
  bool _saving = false;

  @override
  void dispose() {
    _amount.dispose();
    _reference.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() { _saving = true; _error = null; });
    try {
      await context.read<AppState>().payPurchase(
        widget.purchase.id,
        amount: _amount.text,
        method: _method,
        reference: _reference.text,
      );
      if (mounted) Navigator.of(context).pop(true);
    } catch (error) {
      setState(() { _saving = false; _error = '$error'; });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(
        left: 20, right: 20, top: 16, bottom: MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Pagar ${widget.purchase.number}',
              style: Theme.of(context).textTheme.titleLarge),
          if (_error != null) ErrorNote(_error!),
          TextField(
            controller: _amount,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(labelText: 'Monto'),
          ),
          DropdownButtonFormField<String>(
            initialValue: _method,
            decoration: const InputDecoration(labelText: 'Método'),
            items: const [
              DropdownMenuItem(value: 'transfer', child: Text('Transferencia')),
              DropdownMenuItem(value: 'cash', child: Text('Efectivo')),
              DropdownMenuItem(value: 'card', child: Text('Tarjeta')),
              DropdownMenuItem(value: 'check', child: Text('Cheque')),
            ],
            onChanged: (value) => setState(() => _method = value ?? 'transfer'),
          ),
          TextField(
            controller: _reference,
            decoration: const InputDecoration(labelText: 'Referencia'),
          ),
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: _saving ? null : _submit,
              child: Text(_saving ? 'Guardando…' : 'Guardar pago'),
            ),
          ),
        ],
      ),
    );
  }
}

class PurchaseCreateSheet extends StatefulWidget {
  const PurchaseCreateSheet({super.key});

  @override
  State<PurchaseCreateSheet> createState() => _PurchaseCreateSheetState();
}

class _PurchaseCreateSheetState extends State<PurchaseCreateSheet> {
  String? _supplier;
  String? _warehouse;
  final _notes = TextEditingController();
  final List<Map<String, dynamic>> _lines = [
    {'product': null, 'quantity': '1', 'unit_cost': '0'},
  ];
  String? _error;
  bool _saving = false;

  @override
  void dispose() {
    _notes.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final app = context.read<AppState>();
    final lines = _lines
        .where((line) => line['product'] != null)
        .map((line) => {
              'product': line['product'],
              'quantity': line['quantity'],
              'unit_cost': line['unit_cost'],
            })
        .toList();
    if (_supplier == null || _warehouse == null || lines.isEmpty) {
      setState(() => _error = 'Elige proveedor, bodega y una línea.');
      return;
    }
    setState(() { _saving = true; _error = null; });
    try {
      await app.createPurchase(
        supplierId: _supplier!,
        warehouseId: _warehouse!,
        notes: _notes.text,
        lines: lines,
      );
      if (mounted) Navigator.of(context).pop(true);
    } catch (error) {
      setState(() { _saving = false; _error = '$error'; });
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    return Padding(
      padding: EdgeInsets.only(
        left: 20, right: 20, top: 16, bottom: MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      child: ListView(
        shrinkWrap: true,
        children: [
          Text('Nueva compra', style: Theme.of(context).textTheme.titleLarge),
          if (_error != null) ErrorNote(_error!),
          DropdownButtonFormField<String>(
            initialValue: _supplier,
            decoration: const InputDecoration(labelText: 'Proveedor'),
            items: [
              for (final supplier in app.suppliers)
                DropdownMenuItem(value: supplier.id, child: Text(supplier.name)),
            ],
            onChanged: (value) => setState(() => _supplier = value),
          ),
          DropdownButtonFormField<String>(
            initialValue: _warehouse,
            decoration: const InputDecoration(labelText: 'Bodega'),
            items: [
              for (final warehouse in app.warehouses)
                DropdownMenuItem(value: warehouse.id, child: Text(warehouse.name)),
            ],
            onChanged: (value) => setState(() => _warehouse = value),
          ),
          for (var index = 0; index < _lines.length; index++)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Row(
                children: [
                  Expanded(
                    child: DropdownButtonFormField<String>(
                      initialValue: _lines[index]['product'] as String?,
                      decoration: const InputDecoration(labelText: 'Producto'),
                      items: [
                        for (final product in app.products)
                          DropdownMenuItem(
                            value: product.id,
                            child: Text('${product.sku} · ${product.name}'),
                          ),
                      ],
                      onChanged: (value) => setState(() => _lines[index]['product'] = value),
                    ),
                  ),
                  const SizedBox(width: 8),
                  SizedBox(
                    width: 90,
                    child: TextFormField(
                      initialValue: '${_lines[index]['quantity']}',
                      decoration: const InputDecoration(labelText: 'Cant.'),
                      onChanged: (value) => _lines[index]['quantity'] = value,
                    ),
                  ),
                  const SizedBox(width: 8),
                  SizedBox(
                    width: 100,
                    child: TextFormField(
                      initialValue: '${_lines[index]['unit_cost']}',
                      decoration: const InputDecoration(labelText: 'Costo'),
                      onChanged: (value) => _lines[index]['unit_cost'] = value,
                    ),
                  ),
                ],
              ),
            ),
          TextButton(
            onPressed: () => setState(() => _lines.add(
                  {'product': null, 'quantity': '1', 'unit_cost': '0'},
                )),
            child: const Text('Agregar línea'),
          ),
          TextField(
            controller: _notes,
            decoration: const InputDecoration(labelText: 'Notas'),
          ),
          const SizedBox(height: 12),
          FilledButton(
            onPressed: _saving ? null : _submit,
            child: Text(_saving ? 'Guardando…' : 'Crear compra'),
          ),
        ],
      ),
    );
  }
}
```

Verifica los getters usados en `ProductRecord` (`sku`, `name`, `id`) y `WarehouseRecord` (`id`, `name`) en `models.dart`; ya existen.

- [ ] **Step 4: Acceso desde Inventario**

En `mobile/lib/screens/inventory_screen.dart`, dentro de `InventoryScreen` agrega un `Row` de accesos debajo de las métricas:

```dart
              if (app.can('purchases.read'))
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 10, 20, 0),
                  child: Row(
                    children: [
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: () => Navigator.of(context).push(
                            MaterialPageRoute(
                              builder: (_) => const PurchasesScreen(),
                            ),
                          ),
                          icon: const Icon(Icons.shopping_cart_outlined),
                          label: const Text('Compras'),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: () => Navigator.of(context).push(
                            MaterialPageRoute(
                              builder: (_) => const TransfersScreen(),
                            ),
                          ),
                          icon: const Icon(Icons.swap_horiz_rounded),
                          label: const Text('Traspasos'),
                        ),
                      ),
                    ],
                  ),
                ),
```

con los imports `import 'purchases_screen.dart';` y `import 'transfers_screen.dart';`.

- [ ] **Step 5: Correr la prueba**

Run: `cd mobile && flutter test test/purchases_screen_test.dart`

Expected: PASS.

---

### Task 13: Pantalla Traspasos

**Files:**
- Create: `mobile/lib/screens/transfers_screen.dart`
- Test: `mobile/test/transfers_screen_test.dart` (nuevo)

**Interfaces:**
- Consume `AppState` (Task 11). Produce lista con etapas, alta y recepción con diferencia.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `mobile/test/transfers_screen_test.dart`:

```dart
import 'package:agenda_mobile/core/theme.dart';
import 'package:agenda_mobile/data/api_client.dart';
import 'package:agenda_mobile/data/local_store.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/transfers_screen.dart';
import 'package:agenda_mobile/state/app_state.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

void main() {
  testWidgets('muestra el traspaso y su etapa', (tester) async {
    final state = AppState(api: ApiClient(baseUrl: 'http://fake'), store: await LocalStore.memory());
    state.transfers = [
      TransferRecord({
        'id': 'tr-1', 'number': 'TR-100', 'from_warehouse_name': 'Central',
        'to_warehouse_name': 'Anexo', 'status': 'dispatched',
        'status_display': 'Despachada', 'lines': <dynamic>[],
      }),
    ];
    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: state,
        child: MaterialApp(theme: buildAgendaTheme(), home: const TransfersScreen()),
      ),
    );
    expect(find.text('Traspasos'), findsWidgets);
    expect(find.text('TR-100'), findsOneWidget);
    expect(find.text('Despachada'), findsOneWidget);
  });
}
```

- [ ] **Step 2: Correrla y ver que falla**

Run: `cd mobile && flutter test test/transfers_screen_test.dart`

Expected: FAIL (pantalla no existe).

- [ ] **Step 3: Implementar la pantalla**

Crea `mobile/lib/screens/transfers_screen.dart`:

```dart
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../data/models.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';

class TransfersScreen extends StatefulWidget {
  const TransfersScreen({super.key});

  @override
  State<TransfersScreen> createState() => _TransfersScreenState();
}

class _TransfersScreenState extends State<TransfersScreen> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      context.read<AppState>().loadPurchasingData();
    });
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final canWrite = app.can('inventory.write');
    return Scaffold(
      floatingActionButton: canWrite
          ? FloatingActionButton.extended(
              onPressed: () async {
                final created = await showModalBottomSheet<bool>(
                  context: context,
                  isScrollControlled: true,
                  builder: (_) => const TransferCreateSheet(),
                );
                if (created == true && mounted) {
                  context.read<AppState>().loadPurchasingData();
                }
              },
              icon: const Icon(Icons.add_rounded),
              label: const Text('Nuevo traspaso'),
            )
          : null,
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: () => context.read<AppState>().loadPurchasingData(),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 120),
            children: [
              const ScreenHeader(title: 'Traspasos', subtitle: 'Solicitud, aprobación y recepción'),
              if (app.purchasingError != null) ErrorNote(app.purchasingError!),
              if (app.purchasingBusy) const LinearProgressIndicator(),
              if (app.transfers.isEmpty && !app.purchasingBusy)
                const EmptyState(
                  icon: Icons.swap_horiz_rounded,
                  title: 'Sin traspasos',
                  message: 'Crea un traspaso para mover stock entre bodegas.',
                ),
              for (final transfer in app.transfers) ...[
                const SizedBox(height: 10),
                _TransferCard(transfer: transfer, canWrite: canWrite),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _TransferCard extends StatelessWidget {
  const _TransferCard({required this.transfer, required this.canWrite});

  final TransferRecord transfer;
  final bool canWrite;

  String get _tone => switch (transfer.status) {
        'received' => 'success',
        'canceled' => 'danger',
        'dispatched' => 'warning',
        _ => 'neutral',
      };

  @override
  Widget build(BuildContext context) {
    final app = context.read<AppState>();
    return SurfaceCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text('${transfer.number} · ${transfer.fromWarehouseName} → ${transfer.toWarehouseName}',
                    style: const TextStyle(fontWeight: FontWeight.w700)),
              ),
              StatusPill(label: transfer.statusDisplay, tone: _tone),
            ],
          ),
          for (final line in transfer.lines)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text('${line.productSku} · ${line.quantity} · recibido ${line.receivedQuantity}',
                  style: Theme.of(context).textTheme.bodySmall),
            ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            children: [
              if (canWrite && transfer.status == 'draft')
                OutlinedButton(
                  onPressed: () => app.transferAction(transfer.id, 'request'),
                  child: const Text('Solicitar'),
                ),
              if (canWrite && transfer.status == 'requested')
                OutlinedButton(
                  onPressed: () => app.transferAction(transfer.id, 'approve'),
                  child: const Text('Aprobar'),
                ),
              if (canWrite && transfer.status == 'approved')
                OutlinedButton(
                  onPressed: () => app.transferAction(transfer.id, 'dispatch'),
                  child: const Text('Despachar'),
                ),
              if (canWrite && transfer.status == 'dispatched')
                OutlinedButton(
                  onPressed: () => showModalBottomSheet<bool>(
                    context: context,
                    isScrollControlled: true,
                    builder: (_) => TransferReceiveSheet(transfer: transfer),
                  ).then((done) {
                    if (done == true) app.loadPurchasingData();
                  }),
                  child: const Text('Recibir'),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class TransferReceiveSheet extends StatefulWidget {
  const TransferReceiveSheet({super.key, required this.transfer});
  final TransferRecord transfer;

  @override
  State<TransferReceiveSheet> createState() => _TransferReceiveSheetState();
}

class _TransferReceiveSheetState extends State<TransferReceiveSheet> {
  late final Map<String, TextEditingController> _controllers = {
    for (final line in widget.transfer.lines) line.id: TextEditingController(text: line.quantity),
  };
  final _reason = TextEditingController();
  String? _error;
  bool _saving = false;

  @override
  void dispose() {
    for (final controller in _controllers.values) {
      controller.dispose();
    }
    _reason.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() { _saving = true; _error = null; });
    final lines = widget.transfer.lines.map((line) {
      final serials = line.serials;
      return {
        'line': line.id,
        if (serials.isEmpty) 'received_quantity': _controllers[line.id]!.text,
      };
    }).toList();
    try {
      await context.read<AppState>().receiveTransfer(
        widget.transfer.id,
        lines: lines,
        reason: _reason.text,
      );
      if (mounted) Navigator.of(context).pop(true);
    } catch (error) {
      setState(() { _saving = false; _error = '$error'; });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(
        left: 20, right: 20, top: 16, bottom: MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Recibir ${widget.transfer.number}',
              style: Theme.of(context).textTheme.titleLarge),
          if (_error != null) ErrorNote(_error!),
          for (final line in widget.transfer.lines)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: TextField(
                controller: _controllers[line.id],
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: '${line.productSku} · despachado ${line.quantity}',
                ),
              ),
            ),
          TextField(
            controller: _reason,
            decoration: const InputDecoration(labelText: 'Motivo de la diferencia'),
          ),
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: _saving ? null : _submit,
              child: Text(_saving ? 'Guardando…' : 'Registrar recepción'),
            ),
          ),
        ],
      ),
    );
  }
}

class TransferCreateSheet extends StatefulWidget {
  const TransferCreateSheet({super.key});

  @override
  State<TransferCreateSheet> createState() => _TransferCreateSheetState();
}

class _TransferCreateSheetState extends State<TransferCreateSheet> {
  String? _from;
  String? _to;
  final _notes = TextEditingController();
  final List<Map<String, dynamic>> _lines = [
    {'product': null, 'quantity': '1'},
  ];
  String? _error;
  bool _saving = false;

  @override
  void dispose() {
    _notes.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final app = context.read<AppState>();
    final lines = _lines
        .where((line) => line['product'] != null)
        .map((line) => {'product': line['product'], 'quantity': line['quantity']})
        .toList();
    if (_from == null || _to == null || lines.isEmpty) {
      setState(() => _error = 'Elige bodegas y una línea.');
      return;
    }
    setState(() { _saving = true; _error = null; });
    try {
      await app.createTransfer(
        fromWarehouseId: _from!,
        toWarehouseId: _to!,
        notes: _notes.text,
        lines: lines,
      );
      if (mounted) Navigator.of(context).pop(true);
    } catch (error) {
      setState(() { _saving = false; _error = '$error'; });
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    return Padding(
      padding: EdgeInsets.only(
        left: 20, right: 20, top: 16, bottom: MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      child: ListView(
        shrinkWrap: true,
        children: [
          Text('Nuevo traspaso', style: Theme.of(context).textTheme.titleLarge),
          if (_error != null) ErrorNote(_error!),
          DropdownButtonFormField<String>(
            initialValue: _from,
            decoration: const InputDecoration(labelText: 'Origen'),
            items: [
              for (final warehouse in app.warehouses)
                DropdownMenuItem(value: warehouse.id, child: Text(warehouse.name)),
            ],
            onChanged: (value) => setState(() => _from = value),
          ),
          DropdownButtonFormField<String>(
            initialValue: _to,
            decoration: const InputDecoration(labelText: 'Destino'),
            items: [
              for (final warehouse in app.warehouses)
                DropdownMenuItem(value: warehouse.id, child: Text(warehouse.name)),
            ],
            onChanged: (value) => setState(() => _to = value),
          ),
          for (var index = 0; index < _lines.length; index++)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Row(
                children: [
                  Expanded(
                    child: DropdownButtonFormField<String>(
                      initialValue: _lines[index]['product'] as String?,
                      decoration: const InputDecoration(labelText: 'Producto'),
                      items: [
                        for (final product in app.products)
                          DropdownMenuItem(
                            value: product.id,
                            child: Text('${product.sku} · ${product.name}'),
                          ),
                      ],
                      onChanged: (value) => setState(() => _lines[index]['product'] = value),
                    ),
                  ),
                  const SizedBox(width: 8),
                  SizedBox(
                    width: 100,
                    child: TextFormField(
                      initialValue: '${_lines[index]['quantity']}',
                      decoration: const InputDecoration(labelText: 'Cant.'),
                      onChanged: (value) => _lines[index]['quantity'] = value,
                    ),
                  ),
                ],
              ),
            ),
          TextButton(
            onPressed: () => setState(() => _lines.add({'product': null, 'quantity': '1'})),
            child: const Text('Agregar línea'),
          ),
          TextField(
            controller: _notes,
            decoration: const InputDecoration(labelText: 'Notas'),
          ),
          const SizedBox(height: 12),
          FilledButton(
            onPressed: _saving ? null : _submit,
            child: Text(_saving ? 'Guardando…' : 'Crear traspaso'),
          ),
        ],
      ),
    );
  }
}
```

- [ ] **Step 4: Correr la prueba**

Run: `cd mobile && flutter test test/transfers_screen_test.dart`

Expected: PASS.

---

### Task 14: analyze, pruebas y validación visual + checkpoint Flutter

**Files:** sin cambios de producto.

- [ ] **Step 1: Suites**

Run: `cd mobile && flutter test`
Run: `cd mobile && flutter analyze`

Expected: todas PASS, analyze sin observaciones nuevas.

- [ ] **Step 2: Validación visual en Flutter web**

1. Levanta backend: `cd backend && python manage.py runserver 127.0.0.1:8000`.
2. Levanta la app: `cd mobile && flutter run -d web-server --web-port 5000`.
3. En el navegador integrado: login con la cuenta demo (servidor `http://127.0.0.1:8000`), Inventario → Compras y Traspasos.
4. Verifica creación, recepción parcial, pago con saldo, etapas del traspaso y recepción con diferencia (motivo obligatorio). Revisa el tema claro y oscuro si la app lo permite.

- [ ] **Step 3: Checkpoint Flutter**

Resumen en español: pantallas nuevas, pruebas, validación visual. **Espera el OK de Carlos antes de la Fase 4.**

---

# Fase 4 — Verificación integral

### Task 15: Lotes y series al recibir compras (web + Flutter) y series al crear traspasos (Flutter)

Aprobado por Carlos el 2026-12-03 («sumalo a la fase 4») tras el checkpoint de la
Fase 3. Alcance verificado en el código:

- El backend **ya** acepta trazabilidad en la recepción: `PurchaseReceiptLineInputSerializer`
  tiene `lot_code`, `expires_on`, `serials` y `receive_purchase_order()` los reenvía a
  `record_intake()`, que exige lote + vencimiento (`409 needs_batch`) y una serie por
  unidad (`409 needs_serials` / `ValidationError`).
- Falta solo la captura en las dos interfaces. El diálogo web `ReceiveDialog`
  (`InventoryPurchasesTab.tsx:240-255`) manda únicamente `{ line, quantity }`, igual que
  `PurchaseReceiveSheet` de Flutter (`purchases_screen.dart:221-226`). Corregir el
  enunciado del checkpoint: **ninguna** de las dos superficies permitía cargar series.
- `TransferCreateSheet` de Flutter (`transfers_screen.dart:312/326/328/437`) manda solo
  `{ product, quantity }`; para un producto con `track_serials`, `_normalize_transfer_lines()`
  lanza `NeedsSerials` → el traspaso no se puede crear desde la app. El panel web sí
  captura series al crear el traspaso (`InventoryTransfersTab.tsx:280-284`), así que ese
  es el patrón a replicar.
- `PurchaseLineSerializer` expone `product`, `lot_code`, `expires_on` pero no las banderas
  de trazabilidad, así que la UI de la recepción no sabe cuándo pedir lote o series sin
  depender de la lista de productos cargada. Se exponen en el payload (fuente única de
  verdad, sirve a web y a Flutter).

**Files:**
- Modify: `backend/apps/inventory/serializers.py` (`PurchaseLineSerializer:414-431`)
- Test: `backend/apps/inventory/tests/test_inventory_api.py` (`PurchaseOrderTests`)
- Modify: `web/src/api/purchases.ts` (tipo `PurchaseLine:21-35`)
- Modify: `web/src/features/inventory/InventoryPurchasesTab.tsx` (`ReceiveDialog:230-289`)
- Test: `web/src/features/inventory/InventoryPurchasesTab.test.tsx`
- Modify: `mobile/lib/data/models.dart` (`PurchaseLineRecord:443-453`)
- Modify: `mobile/lib/screens/purchases_screen.dart` (`PurchaseReceiveSheet:192-289`)
- Modify: `mobile/lib/screens/transfers_screen.dart` (`TransferCreateSheet`)
- Test: `mobile/test/purchase_receive_traceability_test.dart` (nuevo)

**Interfaces:**
- Produces: cada línea de compra del payload incluye `track_batches: bool` y
  `track_serials: bool`; `POST /api/v1/purchases/<id>/receive/` recibe en cada elemento de
  `lines` `lot_code`, `expires_on`, `serials` (ya soportados); `POST /api/v1/inventory/transfers/`
  acepta `serials: string[]` por línea (ya soportado).

- [ ] **Step 1: Prueba backend que falle (banderas de trazabilidad en la línea)**

En `PurchaseOrderTests` de `backend/apps/inventory/tests/test_inventory_api.py`. El mixin
`build_scenario()` no crea productos trazables, así que se crean en la prueba y se pasan por
`_create(lines=...)` (respeta el `setUp` y el helper heredado de la clase):

```python
def test_las_lineas_de_compra_exponen_trazabilidad(self):
    serialized = Product.objects.create(
        company=self.company, sku="SKU-3", name="Secador", track_serials=True,
    )
    batched = Product.objects.create(
        company=self.company, sku="SKU-4", name="Serum", track_batches=True,
    )
    response = self._create(lines=[
        {"product": str(serialized.id), "quantity": "2", "unit_cost": "1000"},
        {"product": str(batched.id), "quantity": "3", "unit_cost": "500",
         "lot_code": "LOTE-1", "expires_on": "2027-01-31"},
    ])
    self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    lines = {line["product_sku"]: line for line in response.data["lines"]}
    self.assertTrue(lines["SKU-3"]["track_serials"])
    self.assertFalse(lines["SKU-3"]["track_batches"])
    self.assertTrue(lines["SKU-4"]["track_batches"])
    self.assertFalse(lines["SKU-4"]["track_serials"])
    self.assertEqual(lines["SKU-4"]["lot_code"], "LOTE-1")
```

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.inventory.tests.test_inventory_api.PurchaseOrderTests -v 1`

Expected: FAIL con `KeyError: 'track_serials'`.

- [ ] **Step 2: Implementar en el serializer**

En `PurchaseLineSerializer`, dos campos de solo lectura y añadirlos a `fields`:

```python
track_batches = serializers.BooleanField(source="product.track_batches", read_only=True)
track_serials = serializers.BooleanField(source="product.track_serials", read_only=True)
```

Run la prueba otra vez. Expected: PASS.

- [ ] **Step 3: Prueba web que falle (recepción con lote y series)**

En `web/src/features/inventory/InventoryPurchasesTab.test.tsx`: añadir
`track_batches: false, track_serials: false` al fixture `line` existente (el tipo los va a
exigir), y dos pruebas nuevas que capturan el payload de `POST .../receive/`:

```tsx
test('pide lote y vencimiento al recibir un producto con lotes', async () => {
  mockCatalogs();
  let payload: { lines: Record<string, unknown>[] } | null = null;
  server.use(
    http.get('http://api.test/api/v1/purchases/', () => HttpResponse.json({
      count: 1, next: null, previous: null,
      results: [{ ...purchase, lines: [{ ...line, track_batches: true }] }],
    })),
    http.post('http://api.test/api/v1/purchases/po-1/receive/', async ({ request }) => {
      payload = (await request.json()) as { lines: Record<string, unknown>[] };
      return HttpResponse.json(purchase);
    }),
  );
  renderTab();
  await userEvent.click(await screen.findByRole('button', { name: 'Recibir' }));
  await userEvent.type(screen.getByLabelText('Lote SKU-1'), 'LOTE-7');
  await userEvent.type(screen.getByLabelText('Vence SKU-1'), '2027-01-31');
  await userEvent.click(screen.getByRole('button', { name: 'Registrar recepción' }));
  await waitFor(() => expect(payload).not.toBeNull());
  expect(payload?.lines[0]).toMatchObject({ line: 'line-1', quantity: '3.000',
    lot_code: 'LOTE-7', expires_on: '2027-01-31' });
});

test('exige una serie por unidad al recibir un producto con series', async () => {
  mockCatalogs();
  let payload: { lines: Record<string, unknown>[] } | null = null;
  server.use(
    http.get('http://api.test/api/v1/purchases/', () => HttpResponse.json({
      count: 1, next: null, previous: null,
      results: [{ ...purchase, lines: [{ ...line, track_serials: true }] }],
    })),
    http.post('http://api.test/api/v1/purchases/po-1/receive/', async ({ request }) => {
      payload = (await request.json()) as { lines: Record<string, unknown>[] };
      return HttpResponse.json(purchase);
    }),
  );
  renderTab();
  await userEvent.click(await screen.findByRole('button', { name: 'Recibir' }));
  await userEvent.type(screen.getByLabelText('Series SKU-1'), 'S-1{Enter}S-2{Enter}S-3');
  await userEvent.click(screen.getByRole('button', { name: 'Registrar recepción' }));
  await waitFor(() => expect(payload).not.toBeNull());
  expect(payload?.lines[0]).toMatchObject({ line: 'line-1', quantity: '3',
    serials: ['S-1', 'S-2', 'S-3'] });
});
```

Run: `cd web && npm test -- src/features/inventory/InventoryPurchasesTab.test.tsx --run`

Expected: FAIL — `getByLabelText('Lote SKU-1')` no existe.

- [ ] **Step 4: Implementar el `ReceiveDialog` web**

En `ReceiveDialog`, estado por línea para lote, vencimiento y series, y enviarlos solo
cuando la línea los requiere. Para las líneas seriadas la cantidad resulta del conteo de
series (así se cumple "una serie por unidad" sin contradecir el campo):

```tsx
const [lots, setLots] = useState<Record<string, { code: string; expires: string }>>({});
const [serials, setSerials] = useState<Record<string, string>>({});

const parseSerials = (value: string) =>
  value.split(/[\n,]+/).map((item) => item.trim()).filter(Boolean);

const submit = () => {
  if (!order) return;
  const lines: ReceiptLineInput[] = pending.flatMap((item) => {
    const lot = lots[item.id] ?? { code: item.lot_code, expires: item.expires_on ?? '' };
    const codes = item.track_serials ? parseSerials(serials[item.id] ?? '') : [];
    const quantity = item.track_serials ? String(codes.length)
      : (quantities[item.id] ?? item.pending_quantity);
    if (Number(quantity) <= 0) return [];
    if (item.track_serials && codes.length > Number(item.pending_quantity)) {
      setError('No recibas más series que la cantidad pendiente.');
      return [];
    }
    return [{
      line: item.id,
      quantity,
      ...(item.track_batches ? { lot_code: lot.code, ...(lot.expires ? { expires_on: lot.expires } : {}) } : {}),
      ...(codes.length ? { serials: codes } : {}),
    }];
  });
  if (lines.length === 0 && !error) { setError('Indica al menos una cantidad a recibir.'); return; }
  if (error) return;
  purchasesApi.receive(order.id, { lines }).then(onDone).catch((cause: Error) => setError(cause.message));
};
```

Y en el cuerpo, por cada línea pendiente, mantener el `Input` de cantidad actual solo si
`!item.track_serials` y añadir:

```tsx
{item.track_batches ? (
  <div className="grid gap-2 sm:grid-cols-2">
    <Field label="Lote" htmlFor={`receive-lot-${item.id}`}>
      <Input id={`receive-lot-${item.id}`} aria-label={`Lote ${item.product_sku}`}
        value={lots[item.id]?.code ?? item.lot_code}
        onChange={(event) => setLots((c) => ({ ...c, [item.id]: {
          code: event.target.value, expires: c[item.id]?.expires ?? item.expires_on ?? '' } }))} />
    </Field>
    <Field label="Vence" htmlFor={`receive-exp-${item.id}`}>
      <Input id={`receive-exp-${item.id}`} type="date" aria-label={`Vence ${item.product_sku}`}
        value={lots[item.id]?.expires ?? item.expires_on ?? ''}
        onChange={(event) => setLots((c) => ({ ...c, [item.id]: {
          code: c[item.id]?.code ?? item.lot_code, expires: event.target.value } }))} />
    </Field>
  </div>
) : null}
{item.track_serials ? (
  <Field label={`Series (${item.product_sku})`} htmlFor={`receive-serials-${item.id}`}>
    <Textarea id={`receive-serials-${item.id}`} aria-label={`Series ${item.product_sku}`}
      placeholder="Una serie por línea"
      value={serials[item.id] ?? ''}
      onChange={(event) => setSerials((c) => ({ ...c, [item.id]: event.target.value }))} />
  </Field>
) : null}
```

Run: `cd web && npm test -- src/features/inventory/InventoryPurchasesTab.test.tsx --run`

Expected: PASS.

- [ ] **Step 5: Prueba Flutter que falle (recepción con lote/series y traspaso con series)**

Nuevo `mobile/test/purchase_receive_traceability_test.dart`, siguiendo el patrón de
`purchase_sheet_layout_test.dart` (pump del `MaterialApp` + `AppState` con
`MockHttpClient`, inyectando la orden con `track_batches` / `track_serials` en las líneas):

```dart
testWidgets('la hoja de recepción pide lote, vencimiento y series', (tester) async {
  // purchase con dos líneas: una track_batches: true, otra track_serials: true
  await tester.pumpWidget(appWith(PurchaseReceiveSheet(purchase: purchase)));
  expect(find.byType(TextField), findsNWidgets(2)); // cantidad + series
  expect(find.text('Código de lote'), findsOneWidget);
  expect(find.text('Vence (AAAA-MM-DD)'), findsOneWidget);
  expect(find.text('Series (una por línea)'), findsOneWidget);
});
```

y en el test de `TransferCreateSheet` (`transfers_screen_test.dart`) seleccionar un producto
con `trackSerials: true` y verificar que aparece `Series (una por línea)` y que el payload
creado incluye `serials`.

Run: `cd mobile && flutter test test/purchase_receive_traceability_test.dart test/transfers_screen_test.dart`

Expected: FAIL (no existen los campos).

- [ ] **Step 6: Implementar modelo y hojas Flutter**

`PurchaseLineRecord` (models.dart) gana:

```dart
String get product => '${raw['product'] ?? ''}';
String get lotCode => '${raw['lot_code'] ?? ''}';
String get expiresOn => '${raw['expires_on'] ?? ''}';
bool get trackBatches => raw['track_batches'] == true;
bool get trackSerials => raw['track_serials'] == true;
```

`_PurchaseReceiveSheetState`: un `TextEditingController` por línea para cantidad (ya existe),
más `_lotCode`/`_expiresOn`/`_serials` por línea (`Map<String, TextEditingController>`),
inputs condicionales idénticos a `MovementSheet` (`inventory_screen.dart:925-965`) y
`_submit()` arma:

```dart
{'line': line.id, 'quantity': quantity,
 if (line.trackBatches) 'lot_code': lot, 'expires_on': expires,
 if (line.trackSerials) 'serials': serials}
```

con las validaciones locales «Ingresa lote y fecha de vencimiento.» y «Registra una serie
por unidad.» (mismo texto que `MovementSheet`).

`TransferCreateSheet`: `_lines` pasa a guardar también `'serials': ''`; si el producto
seleccionado tiene `trackSerials`, mostrar `TextField(maxLines: 3)` con
`Series (una por línea)` y enviar `serials` partido por `RegExp(r'[\n,]')`.

Run: `cd mobile && flutter test test/purchase_receive_traceability_test.dart test/transfers_screen_test.dart`

Expected: PASS.

- [ ] **Step 7: Checkpoint de la ampliación**

Resumen en español: qué campos pide ahora cada superficie, pruebas nuevas por lado. Luego
continuar con la Task 16 sin esperar OK (la ampliación ya está aprobada).

---

### Task 16: Suites completas y criterios de aceptación

**Files:** sin cambios de producto (solo correcciones si alguna suite falla).

- [ ] **Step 1: Backend completo**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps -v 1`
Run: `cd backend && python manage.py makemigrations --check --dry-run`

Expected: PASS; `No changes detected`.

- [ ] **Step 2: Web completo**

Run: `cd web && npm test -- --run --maxWorkers=4`
Run: `cd web && npm run build`
Run: `cd web && npm run lint`

Expected: PASS, build OK, lint sin errores.

- [ ] **Step 3: Flutter completo**

Run: `cd mobile && flutter test`
Run: `cd mobile && flutter analyze`

Expected: PASS, sin observaciones.

- [ ] **Step 4: Revisión de criterios §10**

Verifica y documenta:

- "Una compra se puede recibir en partes y su saldo por pagar es correcto." → `PartialPurchaseReceiptTests` + `SupplierPaymentTests` (backend) y flujo visual web/Flutter.
- "Un traspaso recorre sus etapas y cualquier diferencia queda registrada." → `TransferStageTests` + `TransferReceiptDifferenceTests` y flujo visual.
- Aislamiento y permisos: `test_inventory_api.py` (cross-tenant de compras/traspasos, `purchases.write`) siguen verdes; las acciones nuevas usan el mismo `TenantModelViewSet`.

- [ ] **Step 5: Cierre**

Resumen final en español: pruebas totales por superficie, capturas/descripción de la validación claro/oscuro, pendientes conocidos (por ejemplo, traspasos Flutter online-only). Sin commits ni push.
