import uuid
from decimal import Decimal
from pathlib import Path

from django.db import transaction
from django.db.models import Sum
from rest_framework import serializers

from apps.audit.services import record_event
from apps.tenancy.models import Branch, Company
from apps.tenancy.serializers import TenantOwnedSerializer, request_tenant
from apps.workforce.models import WorkerProfile
from apps.catalog.models import Service

from .files import (
    COMPANY_STORAGE_LIMIT_BYTES, sanitize_filename, storage_usage, validate_asset_photo,
    validate_document,
)
from .models import (
    Category, Document, InventoryMovement, Product, ProductVariant, PurchaseLine, PurchaseOrder,
    ServiceRecipeItem, StockBalance, StockBatch, StockSerial, Stocktake, StocktakeLine, Supplier,
    SupplierPayment, SupplierReturn, SupplierReturnLine, Transfer, TransferLine, Warehouse,
)


def _ensure_company(value, company, field):
    if value is not None and value.company_id != company.id:
        raise serializers.ValidationError({field: "El recurso debe pertenecer a la empresa activa."})
    return value


class RejectCompanyMixin:
    def to_internal_value(self, data):
        if "company" in data:
            raise serializers.ValidationError({"company": "La empresa se asigna desde el contexto autenticado."})
        return super().to_internal_value(data)


class CategorySerializer(TenantOwnedSerializer):
    parent = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(), required=False, allow_null=True,
    )
    parent_name = serializers.CharField(source="parent.name", read_only=True, allow_null=True)

    class Meta:
        model = Category
        fields = ["id", "company", "name", "description", "parent", "parent_name", "active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        tenant = request_tenant(self.context["request"])
        name = attrs.get("name", getattr(self.instance, "name", None))
        if name:
            existing = Category.objects.filter(company=tenant, name=name)
            if self.instance is not None:
                existing = existing.exclude(pk=self.instance.pk)
            if existing.exists():
                raise serializers.ValidationError({"name": "Ya existe una categoría con este nombre."})
        parent = attrs.get("parent", getattr(self.instance, "parent", None))
        if parent:
            if parent.company_id != tenant.id:
                raise serializers.ValidationError({"parent": "La categoría padre debe pertenecer a la empresa activa."})
            if not parent.active:
                raise serializers.ValidationError({"parent": "La categoría padre está inactiva."})
            current = parent
            while current is not None:
                if current.pk == getattr(self.instance, "pk", None):
                    raise serializers.ValidationError({"parent": "La jerarquía no puede contener ciclos."})
                current = current.parent
        if self.instance and attrs.get("active") is False:
            if self.instance.subcategories.filter(active=True).exists():
                raise serializers.ValidationError({"active": "Primero desactiva las subcategorías activas."})
            if self.instance.products.filter(active=True).exists():
                raise serializers.ValidationError({"active": "Reasigna o desactiva los productos antes de desactivar la categoría."})
        return attrs


def _generate_asset_sku(company):
    for _ in range(20):
        sku = f"ACT-{uuid.uuid4().hex[:8].upper()}"
        if not Product.objects.filter(company=company, sku=sku).exists():
            return sku
    raise serializers.ValidationError({"sku": "No se pudo generar un SKU único."})


class ProductSerializer(TenantOwnedSerializer):
    category = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(), required=False, allow_null=True,
    )
    branch = serializers.PrimaryKeyRelatedField(
        queryset=Branch.objects.all(), required=False, allow_null=True,
    )
    assigned_worker = serializers.PrimaryKeyRelatedField(
        queryset=WorkerProfile.objects.all(), required=False, allow_null=True,
    )
    supplier = serializers.PrimaryKeyRelatedField(
        queryset=Supplier.objects.all(), required=False, allow_null=True,
    )
    sku = serializers.CharField(required=False, allow_blank=True, max_length=64)
    quantity = serializers.IntegerField(required=False, min_value=1)
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_path = serializers.SerializerMethodField()
    unit_display = serializers.CharField(source="get_unit_display", read_only=True)
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    assigned_worker_name = serializers.SerializerMethodField()
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    photo_url = serializers.SerializerMethodField()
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

    class Meta:
        model = Product
        fields = [
            "id", "company", "kind", "kind_display", "status", "status_display",
            "sku", "name", "description", "category", "category_name", "category_path", "unit",
            "unit_display", "cost", "price", "reorder_point", "brand", "tax_rate",
            "min_stock", "max_stock", "track_batches", "track_serials", "barcode",
            "branch", "branch_name", "assigned_worker", "assigned_worker_name",
            "serial_number", "internal_code", "quantity", "purchase_date",
            "supplier", "supplier_name", "warranty_until", "notes",
            "photo_url", "photo_content_type", "photo_size", "active",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "photo_content_type", "photo_size", "created_at", "updated_at",
        ]

    def get_assigned_worker_name(self, obj):
        return str(obj.assigned_worker) if obj.assigned_worker_id else ""

    def get_photo_url(self, obj):
        if not obj.photo:
            return ""
        return f"/api/v1/inventory/products/{obj.id}/photo/"

    def get_category_path(self, obj):
        if not obj.category_id:
            return ""
        if obj.category.parent_id:
            return f"{obj.category.parent.name} / {obj.category.name}"
        return obj.category.name

    def validate_category(self, category):
        category = _ensure_company(category, request_tenant(self.context["request"]), "category")
        if category and not category.active:
            raise serializers.ValidationError("La categoría está inactiva.")
        return category

    def validate_branch(self, branch):
        return _ensure_company(branch, request_tenant(self.context["request"]), "branch")

    def validate_assigned_worker(self, worker):
        return _ensure_company(worker, request_tenant(self.context["request"]), "assigned_worker")

    def validate_supplier(self, supplier):
        return _ensure_company(supplier, request_tenant(self.context["request"]), "supplier")

    def validate(self, attrs):
        tenant = request_tenant(self.context["request"])
        instance = self.instance
        kind = attrs.get("kind", getattr(instance, "kind", Product.Kind.STOCK))
        if instance is not None and "kind" in attrs and attrs["kind"] != instance.kind:
            raise serializers.ValidationError(
                {"kind": "El tipo de producto no se puede cambiar."}
            )
        if kind == Product.Kind.STOCK:
            attrs["status"] = Product.AssetStatus.AVAILABLE
            sku = (attrs.get("sku") or getattr(instance, "sku", "")).strip()
            if not sku:
                raise serializers.ValidationError(
                    {"sku": "El SKU es obligatorio para insumos con stock."}
                )
            attrs["sku"] = sku
        else:
            sku = (attrs.get("sku") or getattr(instance, "sku", "")).strip()
            attrs["sku"] = sku or _generate_asset_sku(tenant)

        existing = Product.objects.filter(company=tenant, sku=attrs["sku"])
        if instance is not None:
            existing = existing.exclude(pk=instance.pk)
        if existing.exists():
            raise serializers.ValidationError({"sku": "Ya existe un producto con este SKU."})
        min_stock = attrs.get("min_stock", getattr(instance, "min_stock", None))
        max_stock = attrs.get("max_stock", getattr(instance, "max_stock", None))
        if min_stock is not None and max_stock is not None and min_stock > max_stock:
            raise serializers.ValidationError(
                {"max_stock": "El máximo debe ser mayor o igual que el mínimo."}
            )
        return attrs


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


class WarehouseSerializer(TenantOwnedSerializer):
    branch = serializers.PrimaryKeyRelatedField(
        queryset=Branch.objects.all(), required=False, allow_null=True,
    )
    branch_name = serializers.CharField(source="branch.name", read_only=True)

    class Meta:
        model = Warehouse
        fields = ["id", "company", "branch", "branch_name", "name", "code", "address", "active",
                  "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_branch(self, branch):
        return _ensure_company(branch, request_tenant(self.context["request"]), "branch")

    def validate(self, attrs):
        tenant = request_tenant(self.context["request"])
        code = attrs.get("code", getattr(self.instance, "code", None))
        if code:
            existing = Warehouse.objects.filter(company=tenant, code=code)
            if self.instance is not None:
                existing = existing.exclude(pk=self.instance.pk)
            if existing.exists():
                raise serializers.ValidationError({"code": "Ya existe una bodega con este código."})
        return attrs


class ServiceRecipeItemSerializer(TenantOwnedSerializer):
    service = serializers.PrimaryKeyRelatedField(queryset=Service.objects.all())
    branch = serializers.PrimaryKeyRelatedField(
        queryset=Branch.objects.all(), required=False, allow_null=True,
    )
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.all())
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    variant = serializers.PrimaryKeyRelatedField(
        queryset=ProductVariant.objects.all(), required=False, allow_null=True,
    )
    service_name = serializers.CharField(source="service.name", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True, allow_null=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    unit = serializers.CharField(source="product.unit", read_only=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True, allow_null=True)

    class Meta:
        model = ServiceRecipeItem
        fields = [
            "id", "company", "service", "service_name", "branch", "branch_name",
            "warehouse", "warehouse_name", "product", "product_name", "product_sku",
            "unit", "variant", "variant_name", "quantity", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        tenant = request_tenant(self.context["request"])
        service = attrs.get("service", getattr(self.instance, "service", None))
        branch = attrs.get("branch", getattr(self.instance, "branch", None))
        warehouse = attrs.get("warehouse", getattr(self.instance, "warehouse", None))
        product = attrs.get("product", getattr(self.instance, "product", None))
        variant = attrs.get("variant", getattr(self.instance, "variant", None))
        quantity = attrs.get("quantity", getattr(self.instance, "quantity", None))

        for field, value in (("service", service), ("branch", branch),
                             ("warehouse", warehouse), ("product", product), ("variant", variant)):
            if value is not None and value.company_id != tenant.id:
                raise serializers.ValidationError({field: "El recurso debe pertenecer a la empresa activa."})
        if branch is None and warehouse and warehouse.branch_id is not None:
            raise serializers.ValidationError({"branch": "Indica la sucursal asociada a esta bodega."})
        if warehouse and not warehouse.active:
            raise serializers.ValidationError({"warehouse": "La bodega debe estar activa."})
        if warehouse and branch and warehouse.branch_id not in (None, branch.id):
            raise serializers.ValidationError({"warehouse": "La bodega debe corresponder a la sucursal elegida."})
        if service and branch:
            assigned_branches = service.branches.all()
            if assigned_branches.exists() and not assigned_branches.filter(pk=branch.pk).exists():
                raise serializers.ValidationError({"branch": "El servicio no está disponible en esta sucursal."})
        elif service and branch is None and service.branches.exists():
            raise serializers.ValidationError({"branch": "Selecciona una sucursal para este servicio."})
        if product and (product.kind != Product.Kind.STOCK or not product.active):
            raise serializers.ValidationError({"product": "Selecciona un insumo activo con control de stock."})
        if product and product.track_serials:
            raise serializers.ValidationError({"product": "Los productos serializados requieren asignar una serie manualmente y no pueden consumirse automáticamente."})
        if variant and product and variant.product_id != product.id:
            raise serializers.ValidationError({"variant": "La variante no pertenece al producto elegido."})
        if variant and not variant.active:
            raise serializers.ValidationError({"variant": "La variante está inactiva."})
        if quantity is not None and quantity <= 0:
            raise serializers.ValidationError({"quantity": "La cantidad debe ser mayor que cero."})
        if service and warehouse and product:
            duplicate = ServiceRecipeItem.objects.filter(
                company=tenant, service=service, branch=branch,
                warehouse=warehouse, product=product, variant=variant,
            )
            if self.instance:
                duplicate = duplicate.exclude(pk=self.instance.pk)
            if duplicate.exists():
                raise serializers.ValidationError("Este insumo ya está configurado para el servicio, sucursal y bodega.")
        return attrs


class SupplierSerializer(TenantOwnedSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "company", "name", "tax_identifier", "contact_name", "email", "phone",
                  "address", "notes", "active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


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
    in_transit = serializers.SerializerMethodField()
    min_stock = serializers.SerializerMethodField()
    max_stock = serializers.SerializerMethodField()
    low_stock = serializers.SerializerMethodField()

    class Meta:
        model = StockBalance
        fields = ["id", "company", "warehouse", "warehouse_name", "product", "product_name",
                  "product_sku", "variant", "variant_name", "quantity", "average_cost", "value",
                  "reserved", "available", "in_transit", "min_stock", "max_stock", "low_stock",
                  "updated_at"]
        read_only_fields = fields

    def get_reserved(self, obj):
        return "0.000"

    def get_available(self, obj):
        return f"{obj.quantity:.3f}"

    def get_in_transit(self, obj):
        return f"{getattr(obj, 'in_transit', Decimal('0')) or Decimal('0'):.3f}"

    def get_min_stock(self, obj):
        return f"{obj.product.stock_alert_threshold:.3f}"

    def get_max_stock(self, obj):
        return f"{obj.product.max_stock:.3f}" if obj.product.max_stock is not None else None

    def get_low_stock(self, obj):
        threshold = obj.product.stock_alert_threshold
        return bool(threshold) and obj.quantity <= threshold


class StockBatchSerializer(serializers.ModelSerializer):
    warehouse = serializers.UUIDField(source="warehouse_id", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    product = serializers.UUIDField(source="product_id", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    variant = serializers.UUIDField(source="variant_id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True, allow_null=True)
    expiry_status = serializers.CharField(read_only=True)

    class Meta:
        model = StockBatch
        fields = ["id", "warehouse", "warehouse_name", "product", "product_name", "product_sku",
                  "variant", "variant_name", "lot_code", "expires_on", "quantity", "unit_cost",
                  "active", "expiry_status", "created_at", "updated_at"]
        read_only_fields = fields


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


class InventoryMovementSerializer(serializers.ModelSerializer):
    company = serializers.UUIDField(source="company_id", read_only=True)
    warehouse = serializers.UUIDField(source="warehouse_id", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    product = serializers.UUIDField(source="product_id", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    variant = serializers.UUIDField(source="variant_id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True, allow_null=True)
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    direction_display = serializers.CharField(source="get_direction_display", read_only=True)
    actor_email = serializers.EmailField(source="actor.email", read_only=True, allow_null=True)
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    unit_cost = serializers.DecimalField(max_digits=14, decimal_places=4, read_only=True)
    balance_after = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    batch = serializers.UUIDField(source="batch_id", read_only=True, allow_null=True)
    batch_lot_code = serializers.CharField(source="batch.lot_code", read_only=True, allow_null=True)
    serial = serializers.UUIDField(source="serial_id", read_only=True, allow_null=True)
    serial_number = serializers.CharField(source="serial.serial", read_only=True, allow_null=True)

    class Meta:
        model = InventoryMovement
        fields = ["id", "company", "warehouse", "warehouse_name", "product", "product_name",
                  "product_sku", "variant", "variant_name", "kind", "kind_display",
                  "direction", "direction_display", "quantity", "unit_cost", "balance_after",
                  "batch", "batch_lot_code", "serial", "serial_number",
                  "reference_type", "reference_id", "note", "actor_email", "created_at"]
        read_only_fields = fields


class ManualMovementSerializer(RejectCompanyMixin, serializers.Serializer):
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.all())
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    variant = serializers.PrimaryKeyRelatedField(
        queryset=ProductVariant.objects.all(), required=False, allow_null=True,
    )
    kind = serializers.ChoiceField(choices=[
        InventoryMovement.Kind.ENTRY, InventoryMovement.Kind.EXIT,
        InventoryMovement.Kind.INTERNAL_CONSUMPTION, InventoryMovement.Kind.LOSS,
        InventoryMovement.Kind.EXPIRED, InventoryMovement.Kind.DAMAGED,
    ])
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    unit_cost = serializers.DecimalField(
        max_digits=14, decimal_places=4, min_value=Decimal("0"), required=False, allow_null=True,
    )
    note = serializers.CharField(required=False, allow_blank=True, max_length=240)
    lot_code = serializers.CharField(required=False, allow_blank=True, max_length=64)
    expires_on = serializers.DateField(required=False, allow_null=True)
    serials = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, allow_empty=True,
    )

    def validate(self, attrs):
        company = request_tenant(self.context["request"])
        _ensure_company(attrs["warehouse"], company, "warehouse")
        _ensure_company(attrs["product"], company, "product")
        variant = attrs.get("variant")
        if variant is not None:
            _ensure_company(variant, company, "variant")
            if variant.product_id != attrs["product"].id:
                raise serializers.ValidationError(
                    {"variant": "La variante no pertenece al producto."},
                )
        if attrs["kind"] in {
            InventoryMovement.Kind.INTERNAL_CONSUMPTION, InventoryMovement.Kind.LOSS,
            InventoryMovement.Kind.EXPIRED, InventoryMovement.Kind.DAMAGED,
        } and not attrs.get("note", "").strip():
            raise serializers.ValidationError({"note": "Indica el motivo del consumo o ajuste."})
        return attrs


class PurchaseLineSerializer(serializers.ModelSerializer):
    product = serializers.UUIDField(source="product_id", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    variant = serializers.UUIDField(source="variant_id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True, allow_null=True)
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    received_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    pending_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    returned_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    returnable_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    return_batches = serializers.SerializerMethodField()
    return_serials = serializers.SerializerMethodField()
    unit_cost = serializers.DecimalField(max_digits=14, decimal_places=4, read_only=True)
    subtotal = serializers.DecimalField(max_digits=18, decimal_places=4, read_only=True)
    track_batches = serializers.BooleanField(source="product.track_batches", read_only=True)
    track_serials = serializers.BooleanField(source="product.track_serials", read_only=True)

    class Meta:
        model = PurchaseLine
        fields = ["id", "product", "product_name", "product_sku", "variant", "variant_name",
                  "quantity", "received_quantity", "pending_quantity", "returned_quantity",
                  "returnable_quantity", "return_batches", "return_serials", "unit_cost", "lot_code",
                  "expires_on", "subtotal", "track_batches", "track_serials"]
        read_only_fields = fields

    def get_return_batches(self, obj):
        if not obj.product.track_batches:
            return []
        received = InventoryMovement.objects.filter(
            company=obj.company, kind=InventoryMovement.Kind.PURCHASE_RECEIPT,
            reference_type="purchase_order", reference_id=str(obj.purchase_id),
            product=obj.product, variant=obj.variant, batch__isnull=False,
        ).values("batch_id", "batch__lot_code").annotate(quantity=Sum("quantity"))
        result = []
        for item in received:
            returned = SupplierReturnLine.objects.filter(
                company=obj.company, purchase_line=obj, batch_id=item["batch_id"],
            ).aggregate(quantity=Sum("quantity"))["quantity"] or Decimal("0")
            on_hand = StockBatch.objects.filter(pk=item["batch_id"]).values_list("quantity", flat=True).first() or Decimal("0")
            available = min(item["quantity"] - returned, on_hand)
            if available > 0:
                result.append({"id": str(item["batch_id"]), "lot_code": item["batch__lot_code"],
                               "returnable_quantity": str(available)})
        return result

    def get_return_serials(self, obj):
        if not obj.product.track_serials:
            return []
        return list(StockSerial.objects.filter(
            company=obj.company, product=obj.product, variant=obj.variant,
            warehouse=obj.purchase.warehouse, status=StockSerial.Status.IN_STOCK,
            movements__kind=InventoryMovement.Kind.PURCHASE_RECEIPT,
            movements__reference_type="purchase_order",
            movements__reference_id=str(obj.purchase_id),
        ).values_list("serial", flat=True).distinct())


class SupplierPaymentSerializer(serializers.ModelSerializer):
    purchase = serializers.UUIDField(source="purchase_id", read_only=True)
    method_display = serializers.CharField(source="get_method_display", read_only=True)
    actor_email = serializers.EmailField(source="actor.email", read_only=True, allow_null=True)

    class Meta:
        model = SupplierPayment
        fields = ["id", "purchase", "amount", "method", "method_display", "paid_at",
                  "reference", "actor_email", "created_at"]
        read_only_fields = fields


class SupplierReturnLineSerializer(serializers.ModelSerializer):
    purchase_line = serializers.UUIDField(source="purchase_line_id", read_only=True)
    product_name = serializers.CharField(source="purchase_line.product.name", read_only=True)
    batch_code = serializers.CharField(source="batch.lot_code", read_only=True, allow_null=True)

    class Meta:
        model = SupplierReturnLine
        fields = ["id", "purchase_line", "product_name", "quantity", "batch", "batch_code", "serials"]
        read_only_fields = fields


class SupplierReturnSerializer(serializers.ModelSerializer):
    lines = SupplierReturnLineSerializer(many=True, read_only=True)
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True, allow_null=True)

    class Meta:
        model = SupplierReturn
        fields = ["id", "purchase", "reason", "created_by_email", "created_at", "lines"]
        read_only_fields = fields


class PurchaseOrderSerializer(serializers.ModelSerializer):
    company = serializers.UUIDField(source="company_id", read_only=True)
    supplier = serializers.UUIDField(source="supplier_id", read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    warehouse = serializers.UUIDField(source="warehouse_id", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    lines = PurchaseLineSerializer(many=True, read_only=True)
    total = serializers.DecimalField(max_digits=18, decimal_places=4, read_only=True)
    paid_amount = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    balance_due = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    supplier_credit = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    payment_status = serializers.CharField(read_only=True)
    payment_status_display = serializers.SerializerMethodField()
    payments = SupplierPaymentSerializer(many=True, read_only=True)
    supplier_returns = SupplierReturnSerializer(many=True, read_only=True)
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True, allow_null=True)

    class Meta:
        model = PurchaseOrder
        fields = ["id", "company", "number", "supplier", "supplier_name", "warehouse",
                  "warehouse_name", "status", "status_display", "expected_at", "due_date",
                  "ordered_at", "received_at", "canceled_at", "notes", "lines", "total",
                  "paid_amount", "balance_due", "supplier_credit", "payment_status", "payment_status_display",
                  "payments", "supplier_returns", "created_by_email", "created_at", "updated_at"]
        read_only_fields = fields

    def get_payment_status_display(self, obj):
        return PurchaseOrder.PaymentStatus(obj.payment_status).label


class PurchaseLineInputSerializer(RejectCompanyMixin, serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    variant = serializers.PrimaryKeyRelatedField(
        queryset=ProductVariant.objects.all(), required=False, allow_null=True,
    )
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    unit_cost = serializers.DecimalField(
        max_digits=14, decimal_places=4, min_value=Decimal("0"), required=False, default=Decimal("0"),
    )
    lot_code = serializers.CharField(required=False, allow_blank=True, max_length=64)
    expires_on = serializers.DateField(required=False, allow_null=True)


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


class SupplierReturnLineInputSerializer(RejectCompanyMixin, serializers.Serializer):
    purchase_line = serializers.PrimaryKeyRelatedField(queryset=PurchaseLine.objects.all())
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    batch = serializers.PrimaryKeyRelatedField(
        queryset=StockBatch.objects.all(), required=False, allow_null=True,
    )
    serials = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, allow_empty=True,
    )


class SupplierReturnInputSerializer(RejectCompanyMixin, serializers.Serializer):
    reason = serializers.CharField(max_length=240)
    lines = SupplierReturnLineInputSerializer(many=True, allow_empty=False)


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


class PurchaseOrderWriteSerializer(RejectCompanyMixin, serializers.Serializer):
    supplier = serializers.PrimaryKeyRelatedField(queryset=Supplier.objects.all())
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.all())
    expected_at = serializers.DateTimeField(required=False, allow_null=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    lines = PurchaseLineInputSerializer(many=True)

    def validate(self, attrs):
        if self.instance is not None and "lines" in self.initial_data:
            raise serializers.ValidationError(
                {"lines": "Cancela la orden y crea una nueva para cambiar las líneas."}
            )
        return attrs


class TransferLineSerializer(serializers.ModelSerializer):
    product = serializers.UUIDField(source="product_id", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    variant = serializers.UUIDField(source="variant_id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True, allow_null=True)
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    received_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    unit_cost = serializers.DecimalField(max_digits=14, decimal_places=4, read_only=True)

    class Meta:
        model = TransferLine
        fields = ["id", "product", "product_name", "product_sku", "variant", "variant_name",
                  "quantity", "received_quantity", "unit_cost", "serials"]
        read_only_fields = fields


class TransferSerializer(serializers.ModelSerializer):
    company = serializers.UUIDField(source="company_id", read_only=True)
    from_warehouse = serializers.UUIDField(source="from_warehouse_id", read_only=True)
    from_warehouse_name = serializers.CharField(source="from_warehouse.name", read_only=True)
    to_warehouse = serializers.UUIDField(source="to_warehouse_id", read_only=True)
    to_warehouse_name = serializers.CharField(source="to_warehouse.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    requested_at = serializers.DateTimeField(read_only=True)
    approved_at = serializers.DateTimeField(read_only=True)
    received_at = serializers.DateTimeField(source="completed_at", read_only=True)
    lines = TransferLineSerializer(many=True, read_only=True)
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True, allow_null=True)

    class Meta:
        model = Transfer
        fields = ["id", "company", "number", "from_warehouse", "from_warehouse_name",
                  "to_warehouse", "to_warehouse_name", "status", "status_display",
                  "requested_at", "approved_at", "dispatched_at", "received_at", "canceled_at",
                  "notes", "lines", "created_by_email",
                  "created_at", "updated_at"]
        read_only_fields = fields


class TransferLineInputSerializer(RejectCompanyMixin, serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    variant = serializers.PrimaryKeyRelatedField(
        queryset=ProductVariant.objects.all(), required=False, allow_null=True,
    )
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    serials = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, allow_empty=True,
    )


class TransferWriteSerializer(RejectCompanyMixin, serializers.Serializer):
    from_warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.all())
    to_warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.all())
    lines = TransferLineInputSerializer(many=True)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)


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


class StocktakeLineSerializer(serializers.ModelSerializer):
    product = serializers.UUIDField(source="product_id", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    variant = serializers.UUIDField(source="variant_id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True, allow_null=True)
    counted_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    expected_quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, read_only=True, allow_null=True,
    )
    difference = serializers.DecimalField(
        max_digits=14, decimal_places=3, read_only=True, allow_null=True,
    )
    batch = serializers.UUIDField(source="batch_id", read_only=True, allow_null=True)
    batch_lot_code = serializers.CharField(source="batch.lot_code", read_only=True, allow_null=True)

    class Meta:
        model = StocktakeLine
        fields = ["id", "product", "product_name", "product_sku", "variant", "variant_name",
                  "counted_quantity", "expected_quantity", "difference",
                  "batch", "batch_lot_code", "serials"]
        read_only_fields = fields


class StocktakeSerializer(serializers.ModelSerializer):
    company = serializers.UUIDField(source="company_id", read_only=True)
    warehouse = serializers.UUIDField(source="warehouse_id", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    lines = StocktakeLineSerializer(many=True, read_only=True)
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True, allow_null=True)

    class Meta:
        model = Stocktake
        fields = ["id", "company", "number", "warehouse", "warehouse_name", "status",
                  "status_display", "completed_at", "canceled_at", "notes", "lines",
                  "created_by_email", "created_at", "updated_at"]
        read_only_fields = fields


class StocktakeLineInputSerializer(RejectCompanyMixin, serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    variant = serializers.PrimaryKeyRelatedField(
        queryset=ProductVariant.objects.all(), required=False, allow_null=True,
    )
    batch = serializers.PrimaryKeyRelatedField(
        queryset=StockBatch.objects.all(), required=False, allow_null=True,
    )
    counted_quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, min_value=Decimal("0"), required=False,
    )
    serials = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, allow_empty=True,
    )

    def validate(self, attrs):
        if not attrs.get("serials") and "counted_quantity" not in attrs:
            raise serializers.ValidationError({"counted_quantity": "Indica la cantidad contada."})
        return attrs


class StocktakeWriteSerializer(RejectCompanyMixin, serializers.Serializer):
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.all())
    lines = StocktakeLineInputSerializer(many=True)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=240)


class DocumentSerializer(serializers.ModelSerializer):
    company = serializers.UUIDField(source="company_id", read_only=True)
    product = serializers.UUIDField(source="product_id", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    uploaded_by_email = serializers.EmailField(
        source="uploaded_by.email", read_only=True, allow_null=True,
    )
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id", "company", "client_id", "name", "original_name", "content_type",
            "size", "product", "product_name", "product_sku", "uploaded_by_email",
            "download_url", "created_at", "updated_at",
        ]
        read_only_fields = fields

    def get_download_url(self, obj):
        return f"/api/v1/inventory/documents/{obj.id}/download/"


class DocumentUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    name = serializers.CharField(required=False, allow_blank=True, max_length=180)
    product = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(), required=False, allow_null=True,
    )
    client_id = serializers.UUIDField(required=False, allow_null=True)

    def validate_file(self, upload):
        self.original_name = validate_document(upload)
        return upload

    def validate_product(self, product):
        if product is None:
            return product
        company = request_tenant(self.context["request"])
        if product.company_id != company.id:
            raise serializers.ValidationError("El producto debe pertenecer a la empresa activa.")
        if not product.active:
            raise serializers.ValidationError("El producto está inactivo.")
        return product

    def create(self, validated_data):
        request = self.context["request"]
        company = request_tenant(request)
        upload = validated_data["file"]
        original_name = getattr(self, "original_name", sanitize_filename(upload.name))
        product = validated_data.get("product")
        client_id = validated_data.get("client_id")
        limit_bytes = self.context.get("storage_limit_bytes", COMPANY_STORAGE_LIMIT_BYTES)

        with transaction.atomic():
            Company.objects.select_for_update().get(pk=company.pk)
            if client_id is not None:
                existing = Document.objects.filter(
                    company=company, client_id=client_id,
                ).first()
                if existing is not None:
                    return existing, False
            usage = storage_usage(company)
            if usage["used_bytes"] + upload.size > limit_bytes:
                raise serializers.ValidationError(
                    {"detail": "La empresa alcanzó el límite de 5 GB de almacenamiento."}
                )
            document = Document.objects.create(
                company=company,
                client_id=client_id,
                name=(validated_data.get("name") or Path(original_name).stem)[:180],
                original_name=original_name,
                content_type=(upload.content_type or "application/octet-stream")[:120],
                size=upload.size,
                file=upload,
                product=product,
                uploaded_by=request.user if request.user.is_authenticated else None,
            )
        record_event(
            company=company, actor=request.user, action="inventory.document.created",
            instance=document, metadata={"name": document.name,
                                        "product_id": str(product.id) if product else None},
        )
        return document, True


class AssetPhotoSerializer(serializers.Serializer):
    photo = serializers.ImageField()

    def validate_photo(self, photo):
        validate_asset_photo(photo)
        return photo
