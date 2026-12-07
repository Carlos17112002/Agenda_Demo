import uuid
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.tenancy.models import Branch, TenantScopedModel

from .storage import asset_photo_upload_path, document_upload_path, private_storage


def _reference(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def default_purchase_number():
    return _reference("OC")


def default_transfer_number():
    return _reference("TR")


def default_stocktake_number():
    return _reference("CT")


class Category(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="subcategories",
    )
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["company", "active"])]
        constraints = [
            models.UniqueConstraint(fields=["company", "name"], name="unique_category_name_per_company"),
        ]

    def __str__(self):
        return self.name


class Product(TenantScopedModel):
    class Unit(models.TextChoices):
        UNIT = "unit", "Unidad"
        KG = "kg", "Kilogramo"
        G = "g", "Gramo"
        L = "l", "Litro"
        ML = "ml", "Mililitro"
        BOX = "box", "Caja"
        PACK = "pack", "Paquete"

    class Kind(models.TextChoices):
        STOCK = "stock", "Insumo con stock"
        ASSET = "asset", "Objeto"

    class AssetStatus(models.TextChoices):
        AVAILABLE = "available", "Disponible"
        ASSIGNED = "assigned", "Asignado"
        MAINTENANCE = "maintenance", "En mantenimiento"
        RETIRED = "retired", "Dado de baja"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sku = models.CharField(max_length=64)
    name = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    category = models.ForeignKey(
        Category, null=True, blank=True, on_delete=models.PROTECT, related_name="products",
    )
    unit = models.CharField(max_length=8, choices=Unit.choices, default=Unit.UNIT)
    cost = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))
    price = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    reorder_point = models.DecimalField(max_digits=14, decimal_places=3, default=Decimal("0"))
    brand = models.CharField(max_length=120, blank=True)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("19.00"))
    min_stock = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    max_stock = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    track_batches = models.BooleanField(default=False)
    track_serials = models.BooleanField(default=False)
    barcode = models.CharField(max_length=64, blank=True)
    active = models.BooleanField(default=True)
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.STOCK)
    status = models.CharField(
        max_length=12, choices=AssetStatus.choices, default=AssetStatus.AVAILABLE,
    )
    branch = models.ForeignKey(
        Branch, null=True, blank=True, on_delete=models.PROTECT,
        related_name="asset_products",
    )
    assigned_worker = models.ForeignKey(
        "workforce.WorkerProfile", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="assigned_assets",
    )
    serial_number = models.CharField(max_length=120, blank=True)
    internal_code = models.CharField(max_length=64, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    purchase_date = models.DateField(null=True, blank=True)
    supplier = models.ForeignKey(
        "inventory.Supplier", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="assets",
    )
    warranty_until = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    photo = models.FileField(
        upload_to=asset_photo_upload_path, storage=private_storage, blank=True,
        max_length=255,
    )
    photo_content_type = models.CharField(max_length=120, blank=True)
    photo_size = models.PositiveBigIntegerField(default=0)

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(fields=["company", "active"]),
            models.Index(fields=["company", "name"]),
            models.Index(fields=["company", "kind", "active"]),
            models.Index(fields=["company", "branch", "kind"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["company", "sku"], name="unique_product_sku_per_company"),
        ]

    def __str__(self):
        return f"{self.sku} · {self.name}"

    @property
    def stock_alert_threshold(self):
        return self.min_stock if self.min_stock is not None else self.reorder_point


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


class Document(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_id = models.UUIDField(null=True, blank=True)
    name = models.CharField(max_length=180)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, blank=True)
    size = models.PositiveBigIntegerField(default=0)
    file = models.FileField(
        upload_to=document_upload_path, storage=private_storage, max_length=255,
    )
    product = models.ForeignKey(
        Product, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="documents",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="uploaded_documents",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["company", "created_at"]),
            models.Index(fields=["company", "product"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "client_id"],
                condition=models.Q(client_id__isnull=False),
                name="unique_document_client_id_per_company",
            ),
        ]

    def __str__(self):
        return self.name


class Warehouse(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    branch = models.ForeignKey(
        Branch, null=True, blank=True, on_delete=models.PROTECT, related_name="warehouses",
    )
    name = models.CharField(max_length=160)
    code = models.CharField(max_length=32)
    address = models.CharField(max_length=240, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["company", "active"])]
        constraints = [
            models.UniqueConstraint(fields=["company", "code"], name="unique_warehouse_code_per_company"),
        ]

    def __str__(self):
        return f"{self.code} · {self.name}"


class ServiceRecipeItem(TenantScopedModel):
    """A quantity of stock consumed by one service at a branch and warehouse."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    service = models.ForeignKey("catalog.Service", on_delete=models.PROTECT, related_name="recipe_items")
    branch = models.ForeignKey(
        Branch, null=True, blank=True, on_delete=models.PROTECT, related_name="service_recipe_items",
    )
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="service_recipe_items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="service_recipe_items")
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT,
        related_name="service_recipe_items",
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=3)

    class Meta:
        ordering = ["product__name", "warehouse__name"]
        indexes = [models.Index(fields=["company", "service", "branch"])]
        constraints = [
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="service_recipe_quantity_positive"),
            models.UniqueConstraint(
                fields=["company", "service", "branch", "warehouse", "product"],
                condition=models.Q(branch__isnull=False, variant__isnull=True),
                name="unique_service_recipe_branch_product",
            ),
            models.UniqueConstraint(
                fields=["company", "service", "branch", "warehouse", "product", "variant"],
                condition=models.Q(branch__isnull=False, variant__isnull=False),
                name="unique_service_recipe_branch_variant",
            ),
            models.UniqueConstraint(
                fields=["company", "service", "warehouse", "product"],
                condition=models.Q(branch__isnull=True, variant__isnull=True),
                name="unique_service_recipe_global_product",
            ),
            models.UniqueConstraint(
                fields=["company", "service", "warehouse", "product", "variant"],
                condition=models.Q(branch__isnull=True, variant__isnull=False),
                name="unique_service_recipe_global_variant",
            ),
        ]

    def __str__(self):
        return f"{self.service} · {self.product} × {self.quantity}"


class Supplier(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=180)
    tax_identifier = models.CharField(max_length=32, blank=True)
    contact_name = models.CharField(max_length=160, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)
    address = models.CharField(max_length=240, blank=True)
    notes = models.TextField(blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["company", "active"])]

    def __str__(self):
        return self.name


class StockBalance(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="balances")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="balances")
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT, related_name="balances",
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=3, default=Decimal("0"))
    average_cost = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))

    class Meta:
        ordering = ["warehouse__name", "product__name"]
        indexes = [
            models.Index(fields=["company", "warehouse"]),
            models.Index(fields=["company", "product"]),
        ]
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

    def __str__(self):
        return f"{self.warehouse} / {self.product} = {self.quantity}"

    @property
    def value(self):
        return self.quantity * self.average_cost


class StockBatch(TenantScopedModel):
    """Warehouse-level lot with its own quantity and expiry date."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="batches")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="batches")
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT,
        related_name="batches",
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
                fields=["warehouse", "product", "lot_code"], condition=models.Q(variant__isnull=True),
                name="unique_batch_lot_no_variant",
            ),
            models.UniqueConstraint(
                fields=["warehouse", "product", "variant", "lot_code"],
                condition=models.Q(variant__isnull=False),
                name="unique_batch_lot_with_variant",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=0), name="batch_quantity_not_negative",
            ),
        ]

    def __str__(self):
        return f"{self.lot_code} · {self.product}"

    @property
    def expiry_status(self):
        if not self.expires_on:
            return "ok"
        today = timezone.localdate()
        if self.expires_on < today:
            return "expired"
        if self.expires_on <= today + timedelta(days=30):
            return "expiring"
        return "ok"


class StockSerial(TenantScopedModel):
    """Individual serialized unit tracked through its commercial life."""

    class Status(models.TextChoices):
        IN_STOCK = "in_stock", "En stock"
        IN_TRANSIT = "in_transit", "En tránsito"
        SOLD = "sold", "Vendida"
        RETURNED = "returned", "Devuelta"
        SCRAPPED = "scrapped", "Dada de baja"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="serials")
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT,
        related_name="serials",
    )
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="serials")
    batch = models.ForeignKey(
        StockBatch, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="serials",
    )
    serial = models.CharField(max_length=120)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.IN_STOCK)
    sale_line = models.ForeignKey(
        "sales.SaleLine", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="stock_serials",
    )

    class Meta:
        ordering = ["serial"]
        indexes = [models.Index(fields=["company", "product", "status"])]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "serial"], name="unique_serial_per_company",
            ),
        ]

    def __str__(self):
        return f"{self.serial} · {self.product}"


class InventoryMovement(TenantScopedModel):
    """Append-only stock ledger; corrections are new compensating movements."""

    class Kind(models.TextChoices):
        ENTRY = "entry", "Ingreso manual"
        EXIT = "exit", "Salida manual"
        PURCHASE_RECEIPT = "purchase_receipt", "Recepción de compra"
        TRANSFER_OUT = "transfer_out", "Salida por transferencia"
        TRANSFER_IN = "transfer_in", "Ingreso por transferencia"
        STOCKTAKE = "stocktake", "Ajuste por conteo"
        SALE = "sale", "Salida por venta"
        SALE_CANCEL = "sale_cancel", "Ingreso por anulación de venta"
        TRANSFER_LOSS = "transfer_loss", "Pérdida en traspaso"
        SERVICE_CONSUMPTION = "service_consumption", "Consumo por servicio"
        INTERNAL_CONSUMPTION = "internal_consumption", "Consumo interno"
        LOSS = "loss", "Merma / pérdida"
        EXPIRED = "expired", "Producto vencido"
        DAMAGED = "damaged", "Producto dañado"
        CUSTOMER_RETURN = "customer_return", "Devolución de cliente"
        SUPPLIER_RETURN = "supplier_return", "Devolución a proveedor"

    class Direction(models.TextChoices):
        IN = "in", "Entrada"
        OUT = "out", "Salida"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="movements")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="movements")
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT, related_name="movements",
    )
    kind = models.CharField(max_length=24, choices=Kind.choices)
    direction = models.CharField(max_length=4, choices=Direction.choices)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))
    batch = models.ForeignKey(
        StockBatch, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="movements",
    )
    serial = models.ForeignKey(
        StockSerial, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="movements",
    )
    balance_after = models.DecimalField(max_digits=14, decimal_places=3, default=Decimal("0"))
    reference_type = models.CharField(max_length=32, blank=True)
    reference_id = models.CharField(max_length=64, blank=True)
    note = models.CharField(max_length=240, blank=True)
    actor = models.ForeignKey(
        "identity.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="inventory_movements",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["company", "warehouse", "product", "variant", "created_at"]),
            models.Index(fields=["company", "created_at"]),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="movement_quantity_positive"),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} {self.quantity} {self.product}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError(
                "Los movimientos de inventario son inmutables; registra un movimiento de compensación."
            )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Los movimientos de inventario no se eliminan; registra un movimiento de compensación."
        )


class CustomerReturn(TenantScopedModel):
    """Inventory restock document tied to a completed sale."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sale = models.ForeignKey("sales.Sale", on_delete=models.PROTECT, related_name="inventory_returns")
    reason = models.CharField(max_length=240)
    created_by = models.ForeignKey(
        "identity.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="inventory_customer_returns",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["company", "sale", "created_at"])]


class CustomerReturnLine(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer_return = models.ForeignKey(CustomerReturn, on_delete=models.CASCADE, related_name="lines")
    sale_line = models.ForeignKey("sales.SaleLine", on_delete=models.PROTECT, related_name="inventory_return_lines")
    batch = models.ForeignKey(
        StockBatch, null=True, blank=True, on_delete=models.PROTECT,
        related_name="customer_return_lines",
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    serials = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [models.CheckConstraint(condition=models.Q(quantity__gt=0), name="customer_return_quantity_positive")]


class ServiceRecipeSnapshot(TenantScopedModel):
    """Immutable recipe copy captured when a booking is created."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    booking = models.ForeignKey(
        "bookings.Booking", on_delete=models.PROTECT, related_name="service_recipe_snapshots",
    )
    recipe_item_id = models.UUIDField()
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="recipe_snapshots")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="recipe_snapshots")
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT,
        related_name="recipe_snapshots",
    )
    product_name = models.CharField(max_length=180)
    product_sku = models.CharField(max_length=64)
    unit = models.CharField(max_length=8)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    consumed_at = models.DateTimeField(null=True, blank=True)
    movement_ids = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["company", "booking", "consumed_at"])]
        constraints = [
            models.UniqueConstraint(fields=["booking", "recipe_item_id"], name="unique_booking_recipe_snapshot"),
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="recipe_snapshot_quantity_positive"),
        ]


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
        CREDIT = "credit", "Crédito a favor"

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
        gross = sum((line.subtotal for line in self.lines.all()), Decimal("0"))
        returned = sum((item.subtotal for item in SupplierReturnLine.objects.filter(
            company=self.company, purchase_line__purchase=self,
        ).select_related("purchase_line")), Decimal("0"))
        return gross - returned

    @property
    def paid_amount(self):
        return sum((payment.amount for payment in self.payments.all()), Decimal("0"))

    @property
    def balance_due(self):
        return max(self.total - self.paid_amount, Decimal("0"))

    @property
    def supplier_credit(self):
        return max(self.paid_amount - self.total, Decimal("0"))

    @property
    def payment_status(self):
        if self.supplier_credit > 0:
            return self.PaymentStatus.CREDIT
        if self.balance_due <= 0:
            return self.PaymentStatus.PAID
        if self.paid_amount > 0:
            return self.PaymentStatus.PARTIAL
        return self.PaymentStatus.PENDING


class PurchaseLine(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    purchase = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="purchase_lines")
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT,
        related_name="purchase_lines",
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=4)
    lot_code = models.CharField(max_length=64, blank=True)
    expires_on = models.DateField(null=True, blank=True)
    received_quantity = models.DecimalField(max_digits=14, decimal_places=3, default=Decimal("0"))

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["purchase", "product"], condition=models.Q(variant__isnull=True),
                name="unique_product_without_variant_per_purchase",
            ),
            models.UniqueConstraint(
                fields=["purchase", "variant"], condition=models.Q(variant__isnull=False),
                name="unique_variant_per_purchase",
            ),
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="purchase_quantity_positive"),
            models.CheckConstraint(condition=models.Q(unit_cost__gte=0), name="purchase_cost_not_negative"),
            models.CheckConstraint(
                condition=models.Q(received_quantity__gte=0),
                name="purchase_received_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(received_quantity__lte=models.F("quantity")),
                name="purchase_received_within_quantity",
            ),
        ]

    def __str__(self):
        return f"{self.product} x {self.quantity}"

    @property
    def subtotal(self):
        return self.quantity * self.unit_cost

    @property
    def pending_quantity(self):
        return self.quantity - self.received_quantity

    @property
    def returned_quantity(self):
        return sum((item.quantity for item in self.supplier_return_lines.all()), Decimal("0"))

    @property
    def returnable_quantity(self):
        return max(self.received_quantity - self.returned_quantity, Decimal("0"))


class SupplierReturn(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    purchase = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="supplier_returns")
    reason = models.CharField(max_length=240)
    created_by = models.ForeignKey(
        "identity.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="inventory_supplier_returns",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["company", "purchase", "created_at"])]


class SupplierReturnLine(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    supplier_return = models.ForeignKey(SupplierReturn, on_delete=models.CASCADE, related_name="lines")
    purchase_line = models.ForeignKey(PurchaseLine, on_delete=models.PROTECT, related_name="supplier_return_lines")
    batch = models.ForeignKey(
        StockBatch, null=True, blank=True, on_delete=models.PROTECT,
        related_name="supplier_return_lines",
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    serials = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [models.CheckConstraint(condition=models.Q(quantity__gt=0), name="supplier_return_quantity_positive")]

    @property
    def subtotal(self):
        return self.quantity * self.purchase_line.unit_cost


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


class Transfer(TenantScopedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Borrador"
        REQUESTED = "requested", "Solicitada"
        APPROVED = "approved", "Aprobada"
        DISPATCHED = "dispatched", "Despachada"
        RECEIVED = "received", "Recibida"
        CANCELED = "canceled", "Cancelada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    number = models.CharField(max_length=32, default=default_transfer_number)
    from_warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, related_name="transfers_out",
    )
    to_warehouse = models.ForeignKey(
        Warehouse, on_delete=models.PROTECT, related_name="transfers_in",
    )
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.DRAFT)
    requested_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    canceled_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        "identity.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="transfers",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["company", "status", "created_at"])]
        constraints = [
            models.UniqueConstraint(fields=["company", "number"], name="unique_transfer_number_per_company"),
            models.CheckConstraint(
                condition=~models.Q(from_warehouse=models.F("to_warehouse")),
                name="transfer_warehouses_differ",
            ),
        ]

    def __str__(self):
        return f"{self.number} · {self.from_warehouse} → {self.to_warehouse}"


class TransferLine(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transfer = models.ForeignKey(Transfer, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="transfer_lines")
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT,
        related_name="transfer_lines",
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))
    serials = models.JSONField(default=list, blank=True)
    received_quantity = models.DecimalField(max_digits=14, decimal_places=3, default=Decimal("0"))

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["transfer", "product"], condition=models.Q(variant__isnull=True),
                name="unique_product_without_variant_per_transfer",
            ),
            models.UniqueConstraint(
                fields=["transfer", "variant"], condition=models.Q(variant__isnull=False),
                name="unique_variant_per_transfer",
            ),
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="transfer_quantity_positive"),
            models.CheckConstraint(
                condition=models.Q(received_quantity__gte=0),
                name="transfer_received_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(received_quantity__lte=models.F("quantity")),
                name="transfer_received_within_quantity",
            ),
        ]

    def __str__(self):
        return f"{self.product} x {self.quantity}"


class Stocktake(TenantScopedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Borrador"
        COMPLETED = "completed", "Conciliado"
        CANCELED = "canceled", "Cancelado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    number = models.CharField(max_length=32, default=default_stocktake_number)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="stocktakes")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    completed_at = models.DateTimeField(null=True, blank=True)
    canceled_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        "identity.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="stocktakes",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["company", "status", "created_at"])]
        constraints = [
            models.UniqueConstraint(fields=["company", "number"], name="unique_stocktake_number_per_company"),
        ]

    def __str__(self):
        return f"{self.number} · {self.warehouse}"


class StocktakeLine(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    stocktake = models.ForeignKey(Stocktake, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="stocktake_lines")
    variant = models.ForeignKey(
        ProductVariant, null=True, blank=True, on_delete=models.PROTECT,
        related_name="stocktake_lines",
    )
    counted_quantity = models.DecimalField(max_digits=14, decimal_places=3)
    expected_quantity = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    difference = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    batch = models.ForeignKey(
        StockBatch, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="stocktake_lines",
    )
    serials = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["stocktake", "product"],
                condition=models.Q(variant__isnull=True, batch__isnull=True),
                name="unique_product_without_variant_per_stocktake",
            ),
            models.UniqueConstraint(
                fields=["stocktake", "product", "batch"],
                condition=models.Q(variant__isnull=True, batch__isnull=False),
                name="unique_product_batch_per_stocktake",
            ),
            models.UniqueConstraint(
                fields=["stocktake", "variant"], condition=models.Q(variant__isnull=False, batch__isnull=True),
                name="unique_variant_per_stocktake",
            ),
            models.UniqueConstraint(
                fields=["stocktake", "variant", "batch"],
                condition=models.Q(variant__isnull=False, batch__isnull=False),
                name="unique_variant_batch_per_stocktake",
            ),
            models.CheckConstraint(condition=models.Q(counted_quantity__gte=0), name="stocktake_count_not_negative"),
        ]

    def __str__(self):
        return f"{self.product} contado {self.counted_quantity}"
