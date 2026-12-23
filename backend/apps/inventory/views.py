import csv
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from django.db.models import DecimalField, F, OuterRef, Q, Subquery, Sum, UUIDField, Value
from django.db.models.functions import Coalesce
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.mixins import ListModelMixin, RetrieveModelMixin
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from apps.audit.services import record_event
from apps.tenancy.api import BranchScopedMixin, TenantModelViewSet
from apps.tenancy.authentication import resolve_tenant
from apps.tenancy.models import Branch
from apps.tenancy.permissions import HasTenantContext, HasTenantPermission

from .exports import build_rotation_excel, build_rotation_pdf
from .files import COMPANY_STORAGE_LIMIT_BYTES, sanitize_filename, storage_usage
from .models import (
    Category,
    Document,
    InventoryMovement,
    Product,
    ProductVariant,
    PurchaseLine,
    PurchaseOrder,
    ServiceRecipeItem,
    StockBalance,
    StockBatch,
    StockSerial,
    Stocktake,
    Supplier,
    SupplierPayment,
    SupplierReturnLine,
    Transfer,
    TransferLine,
    Warehouse,
)
from .serializers import (
    AssetPhotoSerializer,
    CancelSerializer,
    CategorySerializer,
    DocumentSerializer,
    DocumentUploadSerializer,
    InventoryMovementSerializer,
    ManualMovementSerializer,
    ProductSerializer,
    ProductVariantSerializer,
    PurchaseOrderSerializer,
    PurchaseOrderWriteSerializer,
    PurchaseReceiveSerializer,
    ServiceRecipeItemSerializer,
    StockBalanceSerializer,
    StockBatchSerializer,
    StockSerialSerializer,
    StocktakeSerializer,
    StocktakeWriteSerializer,
    SupplierPaymentInputSerializer,
    SupplierPaymentSerializer,
    SupplierReturnInputSerializer,
    SupplierReturnSerializer,
    SupplierSerializer,
    TransferReceiveSerializer,
    TransferSerializer,
    TransferWriteSerializer,
    WarehouseSerializer,
)
from .services import (
    approve_transfer,
    cancel_purchase_order,
    cancel_stocktake,
    cancel_transfer,
    complete_stocktake,
    create_manual_movement,
    create_purchase_order,
    create_stocktake,
    create_transfer,
    dispatch_transfer,
    receive_purchase_order,
    receive_transfer,
    record_supplier_payment,
    request_transfer,
    return_purchase_order,
    submit_purchase_order,
    update_purchase_order,
)
from .storage import private_storage

INVENTORY_READ = {"list": "inventory.read", "retrieve": "inventory.read"}
INVENTORY_WRITE = {
    "create": "inventory.write", "update": "inventory.write",
    "partial_update": "inventory.write", "destroy": "inventory.write",
}
PURCHASE_READ = {"list": "purchases.read", "retrieve": "purchases.read"}
PURCHASE_WRITE = {
    "create": "purchases.write", "update": "purchases.write",
    "partial_update": "purchases.write", "destroy": "purchases.write",
}


def _active(view, queryset):
    active = view.request.query_params.get("active")
    if active in {"true", "false"}:
        return queryset.filter(active=active == "true")
    return queryset


def _reason(request):
    serializer = CancelSerializer(data=request.data or {})
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data.get("reason", "")


def _inventory_date(value, field):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValidationError({field: "Usa una fecha válida en formato AAAA-MM-DD."}) from error


def _safe_csv_text(value):
    text = str(value or "")
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


class DocumentViewSet(BranchScopedMixin, ListModelMixin, RetrieveModelMixin, GenericViewSet):
    branch_scope_fields = ("product__branch_id",)
    serializer_class = DocumentSerializer
    parser_classes = [MultiPartParser, FormParser]
    permission_classes = [permissions.IsAuthenticated, HasTenantContext, HasTenantPermission]
    http_method_names = ["get", "post", "delete", "head", "options"]
    permission_map = {
        "list": "inventory.read", "retrieve": "inventory.read",
        "download": "inventory.read", "storage": "inventory.read",
        "create": "inventory.write", "destroy": "inventory.write",
    }

    def get_required_tenant_permission(self):
        return self.permission_map.get(self.action)

    def get_tenant(self):
        tenant = getattr(self.request, "tenant", None)
        if tenant is None:
            tenant = resolve_tenant(self.request, self.request.user)
        if tenant is None:
            raise PermissionDenied("Selecciona una empresa.")
        return tenant

    def get_queryset(self):
        return self.restrict_to_allowed_branches(self.queryset_for_tenant(self.get_tenant()))

    def queryset_for_tenant(self, tenant):
        queryset = (Document.objects.filter(company=tenant)
                    .select_related("product", "uploaded_by"))
        product = self.request.query_params.get("product")
        if product:
            queryset = queryset.filter(product_id=product)
        linked = self.request.query_params.get("linked")
        if linked == "true":
            queryset = queryset.filter(product__isnull=False)
        elif linked == "false":
            queryset = queryset.filter(product__isnull=True)
        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(original_name__icontains=search)
            )
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = DocumentUploadSerializer(
            data=request.data,
            context={
                **self.get_serializer_context(),
                "storage_limit_bytes": COMPANY_STORAGE_LIMIT_BYTES,
            },
        )
        serializer.is_valid(raise_exception=True)
        product = serializer.validated_data.get("product")
        if product is not None and product.branch_id in self.get_denied_branch_ids():
            raise PermissionDenied("No tienes permiso en la sucursal de este objeto.")
        document, created = serializer.save()
        status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response(
            DocumentSerializer(document, context=self.get_serializer_context()).data,
            status=status_code,
        )

    def destroy(self, request, *args, **kwargs):
        document = self.get_object()
        record_event(
            company=self.get_tenant(), actor=request.user,
            action="inventory.document.deleted", instance=document,
            metadata={"name": document.name},
        )
        document.file.delete(save=False)
        document.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        document = self.get_object()
        try:
            handle = document.file.open("rb")
        except FileNotFoundError:
            raise NotFound("El archivo ya no está disponible.")
        response = FileResponse(
            handle,
            as_attachment=True,
            filename=sanitize_filename(document.original_name),
            content_type=document.content_type or "application/octet-stream",
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        record_event(
            company=self.get_tenant(), actor=request.user,
            action="inventory.document.downloaded", instance=document,
            metadata={"name": document.name},
        )
        return response

    @action(detail=False, methods=["get"])
    def storage(self, request):
        return Response(storage_usage(self.get_tenant()))


class CategoryViewSet(TenantModelViewSet):
    serializer_class = CategorySerializer
    audit_name = "category"
    soft_delete = True
    permission_map = {**INVENTORY_READ, **INVENTORY_WRITE}
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at"]

    def queryset_for_tenant(self, tenant):
        return _active(self, Category.objects.filter(company=tenant).select_related("parent"))

    def destroy(self, request, *args, **kwargs):
        category = self.get_object()
        if category.subcategories.filter(active=True).exists():
            raise ValidationError({"detail": "Primero desactiva las subcategorías activas."})
        if category.products.filter(active=True).exists():
            raise ValidationError({"detail": "Reasigna o desactiva los productos antes de desactivar la categoría."})
        return super().destroy(request, *args, **kwargs)


class ProductViewSet(TenantModelViewSet):
    branch_scope_fields = ("branch_id",)
    serializer_class = ProductSerializer
    audit_name = "product"
    soft_delete = True
    permission_map = {
        **INVENTORY_READ, **INVENTORY_WRITE,
        "photo": "inventory.write", "variants": "inventory.write",
        "variant_detail": "inventory.write", "batches": "inventory.write",
        "serials": "inventory.write",
    }
    search_fields = ["sku", "name", "barcode", "description"]
    ordering_fields = ["name", "sku", "price", "cost", "created_at"]

    def get_required_tenant_permission(self):
        if self.action in {"photo", "variants", "batches", "serials"} and self.request.method == "GET":
            return "inventory.read"
        return super().get_required_tenant_permission()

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

    @action(detail=True, methods=["get"])
    def batches(self, request, pk=None):
        product = self.get_object()
        queryset = StockBatch.objects.filter(
            company=self.get_tenant(), product=product,
        ).select_related("warehouse", "variant").order_by("expires_on", "lot_code")
        queryset = self.restrict_to_allowed_branches(queryset, ("warehouse__branch_id",))
        warehouse_id = request.query_params.get("warehouse")
        if warehouse_id:
            queryset = queryset.filter(warehouse_id=warehouse_id)
        return Response(StockBatchSerializer(queryset, many=True).data)

    @action(detail=True, methods=["get"])
    def serials(self, request, pk=None):
        product = self.get_object()
        queryset = StockSerial.objects.filter(
            company=self.get_tenant(), product=product,
        ).select_related("warehouse", "variant", "batch", "sale_line__sale").order_by("serial")
        queryset = self.restrict_to_allowed_branches(queryset, ("warehouse__branch_id",))
        return Response(StockSerialSerializer(queryset, many=True).data)

    @action(
        detail=True, methods=["get", "post", "delete"], url_path="photo",
        parser_classes=[MultiPartParser, FormParser],
    )
    def photo(self, request, pk=None):
        product = self.get_object()

        if request.method == "GET":
            if not product.photo:
                raise NotFound("El objeto no tiene foto.")
            try:
                handle = product.photo.open("rb")
            except FileNotFoundError:
                raise NotFound("La foto ya no está disponible.")
            response = FileResponse(
                handle, as_attachment=False,
                filename=sanitize_filename(Path(product.photo.name).name),
                content_type=product.photo_content_type or "application/octet-stream",
            )
            response["X-Content-Type-Options"] = "nosniff"
            response["Cache-Control"] = "private, max-age=300"
            return response

        if product.kind != Product.Kind.ASSET:
            raise ValidationError({"detail": "Solo los objetos admiten foto."})

        if request.method == "DELETE":
            old_name = product.photo.name
            product.photo.delete(save=False)
            product.photo_content_type = ""
            product.photo_size = 0
            product.save(update_fields=[
                "photo", "photo_content_type", "photo_size", "updated_at",
            ])
            if old_name:
                private_storage.delete(old_name)
            record_event(
                company=self.get_tenant(), actor=request.user,
                action="inventory.asset.photo_removed", instance=product,
            )
            return Response(status=status.HTTP_204_NO_CONTENT)

        serializer = AssetPhotoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        upload = serializer.validated_data["photo"]
        usage = storage_usage(self.get_tenant())
        if usage["used_bytes"] + upload.size > COMPANY_STORAGE_LIMIT_BYTES:
            raise ValidationError(
                {"detail": "La empresa alcanzó el límite de 5 GB de almacenamiento."}
            )
        old_name = product.photo.name
        product.photo = upload
        product.photo_content_type = upload.content_type or "image/png"
        product.photo_size = upload.size
        product.save(update_fields=[
            "photo", "photo_content_type", "photo_size", "updated_at",
        ])
        if old_name:
            private_storage.delete(old_name)
        record_event(
            company=self.get_tenant(), actor=request.user,
            action="inventory.asset.photo_set", instance=product,
        )
        return Response(
            ProductSerializer(product, context=self.get_serializer_context()).data,
        )

    def queryset_for_tenant(self, tenant):
        queryset = (Product.objects.filter(company=tenant)
                    .select_related("category", "category__parent", "branch", "assigned_worker", "supplier")
                    .prefetch_related("variants"))
        category = self.request.query_params.get("category")
        if category:
            queryset = queryset.filter(category_id=category)
        kind = self.request.query_params.get("kind")
        if kind:
            if kind not in Product.Kind.values:
                from rest_framework.exceptions import ValidationError
                raise ValidationError({"kind": "Tipo de producto inválido."})
            queryset = queryset.filter(kind=kind)
        status_value = self.request.query_params.get("status")
        if status_value:
            if status_value not in Product.AssetStatus.values:
                from rest_framework.exceptions import ValidationError
                raise ValidationError({"status": "Estado de objeto inválido."})
            queryset = queryset.filter(status=status_value)
        branch = self.request.query_params.get("branch")
        if branch:
            queryset = queryset.filter(branch_id=branch)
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
            ).filter(stock_total__lte=F("alert_threshold"), alert_threshold__gt=0).order_by("name")
        return _active(self, queryset)


class WarehouseViewSet(TenantModelViewSet):
    branch_scope_fields = ("branch_id",)
    serializer_class = WarehouseSerializer
    audit_name = "warehouse"
    soft_delete = True
    permission_map = {**INVENTORY_READ, **INVENTORY_WRITE}
    search_fields = ["name", "code", "address"]
    ordering_fields = ["name", "code", "created_at"]

    def queryset_for_tenant(self, tenant):
        queryset = Warehouse.objects.filter(company=tenant).select_related("branch")
        branch = self.request.query_params.get("branch")
        if branch:
            queryset = queryset.filter(branch_id=branch)
        return _active(self, queryset)


class ServiceRecipeItemViewSet(TenantModelViewSet):
    branch_scope_fields = ("branch_id", "warehouse__branch_id",)
    serializer_class = ServiceRecipeItemSerializer
    audit_name = "service_recipe_item"
    permission_map = {**INVENTORY_READ, **INVENTORY_WRITE}
    ordering_fields = ["service__name", "product__name", "created_at"]

    def queryset_for_tenant(self, tenant):
        queryset = ServiceRecipeItem.objects.filter(company=tenant).select_related(
            "service", "branch", "warehouse", "product", "variant",
        )
        service = self.request.query_params.get("service")
        branch = self.request.query_params.get("branch")
        warehouse = self.request.query_params.get("warehouse")
        if service:
            queryset = queryset.filter(service_id=service)
        if branch:
            queryset = queryset.filter(Q(branch_id=branch) | Q(branch__isnull=True))
        if warehouse:
            queryset = queryset.filter(warehouse_id=warehouse)
        return queryset


class SupplierViewSet(TenantModelViewSet):
    serializer_class = SupplierSerializer
    audit_name = "supplier"
    soft_delete = True
    permission_map = {**INVENTORY_READ, **INVENTORY_WRITE}
    search_fields = ["name", "tax_identifier", "contact_name", "email", "phone"]
    ordering_fields = ["name", "created_at"]

    def queryset_for_tenant(self, tenant):
        return _active(self, Supplier.objects.filter(company=tenant))


class StockBalanceViewSet(TenantModelViewSet):
    branch_scope_fields = ("warehouse__branch_id",)
    serializer_class = StockBalanceSerializer
    http_method_names = ["get", "head", "options"]
    permission_map = {
        **INVENTORY_READ, "valuation": "inventory.read", "rotation": "inventory.read", "create": "inventory.read",
        "update": "inventory.read", "partial_update": "inventory.read", "destroy": "inventory.read",
    }
    search_fields = ["product__name", "product__sku", "warehouse__name"]
    ordering_fields = ["quantity", "average_cost", "updated_at", "product__name", "warehouse__name"]

    def queryset_for_tenant(self, tenant):
        queryset = (StockBalance.objects.filter(company=tenant)
                    .select_related("warehouse", "product", "variant"))
        null_variant = Value("00000000-0000-0000-0000-000000000000", output_field=UUIDField())
        in_transit = Subquery(
            TransferLine.objects.filter(
                transfer__company=OuterRef("company"),
                transfer__status=Transfer.Status.DISPATCHED,
                transfer__from_warehouse=OuterRef("warehouse"),
                product=OuterRef("product"),
            ).annotate(
                variant_key=Coalesce("variant_id", null_variant),
            ).filter(
                variant_key=Coalesce(OuterRef("variant_id"), null_variant),
            ).values("transfer__from_warehouse")
            .annotate(total=Sum("quantity")).values("total"),
            output_field=DecimalField(max_digits=14, decimal_places=3),
        )
        queryset = queryset.annotate(in_transit=Coalesce(in_transit, Decimal("0")))
        warehouse = self.request.query_params.get("warehouse")
        if warehouse:
            queryset = queryset.filter(warehouse_id=warehouse)
        product = self.request.query_params.get("product")
        if product:
            queryset = queryset.filter(product_id=product)
        if self.request.query_params.get("below_reorder") in {"true", "1"}:
            queryset = queryset.filter(
                Q(product__min_stock__isnull=False, quantity__lte=F("product__min_stock"))
                | Q(
                    product__min_stock__isnull=True,
                    product__reorder_point__gt=0,
                    quantity__lte=F("product__reorder_point"),
                )
            )
        if self.request.query_params.get("positive") in {"true", "1"}:
            queryset = queryset.filter(quantity__gt=0)
        return queryset

    @action(detail=False, methods=["get"])
    def valuation(self, request):
        balances = self.filter_queryset(self.get_queryset())
        grouped = {}
        total_quantity = Decimal("0")
        total_value = Decimal("0")
        for balance in balances:
            total_quantity += balance.quantity
            total_value += balance.value
            row = grouped.setdefault(balance.warehouse_id, {
                "warehouse_id": str(balance.warehouse_id),
                "warehouse": balance.warehouse.name,
                "quantity": Decimal("0"),
                "value": Decimal("0"),
            })
            row["quantity"] += balance.quantity
            row["value"] += balance.value
        rows = [
            {**row, "quantity": f"{row['quantity']:.3f}", "value": f"{row['value']:.2f}"}
            for row in sorted(grouped.values(), key=lambda entry: entry["warehouse"])
        ]
        return Response({
            "warehouses": rows,
            "total_quantity": f"{total_quantity:.3f}",
            "total_value": f"{total_value:.2f}",
        })

    @action(detail=False, methods=["get"])
    def rotation(self, request):
        tenant = self.get_tenant()
        params = request.query_params
        today = timezone.localdate()
        date_to = _inventory_date(params.get("date_to"), "date_to") or today
        date_from = _inventory_date(params.get("date_from"), "date_from") or date_to - timedelta(days=29)
        if date_from > date_to:
            raise ValidationError({"date_to": "La fecha final no puede ser anterior a la inicial."})
        fmt = params.get("fmt") or ""
        if fmt not in {"", "csv", "excel", "pdf"}:
            raise ValidationError({"fmt": "Usa csv, excel o pdf para descargar el análisis."})
        days = (date_to - date_from).days + 1

        warehouse_id = params.get("warehouse")
        warehouse = None
        if warehouse_id:
            try:
                warehouse = Warehouse.objects.get(pk=UUID(warehouse_id), company=tenant)
            except (ValueError, Warehouse.DoesNotExist) as error:
                raise ValidationError({"warehouse": "La bodega no pertenece a la empresa activa."}) from error

        balance_query = StockBalance.objects.filter(company=tenant, product__kind=Product.Kind.STOCK)
        movement_query = InventoryMovement.objects.filter(
            company=tenant, product__kind=Product.Kind.STOCK,
            created_at__date__gte=date_from, created_at__date__lte=date_to,
        )
        balance_query = self.restrict_to_allowed_branches(balance_query)
        movement_query = self.restrict_to_allowed_branches(movement_query)
        if warehouse:
            balance_query = balance_query.filter(warehouse=warehouse)
            movement_query = movement_query.filter(warehouse=warehouse)

        rows_by_key = {}
        for balance in balance_query.select_related("warehouse", "product", "variant"):
            key = (balance.warehouse_id, balance.product_id, balance.variant_id)
            row = rows_by_key.setdefault(key, {
                "warehouse": str(balance.warehouse_id), "warehouse_name": balance.warehouse.name,
                "product": str(balance.product_id), "product_name": balance.product.name,
                "product_sku": balance.product.sku,
                "variant": str(balance.variant_id) if balance.variant_id else None,
                "variant_name": balance.variant.name if balance.variant_id else None,
                "unit": balance.product.unit,
                "current_quantity": Decimal("0"), "current_value": Decimal("0"),
                "net_quantity": Decimal("0"), "consumed_quantity": Decimal("0"),
            })
            row["current_quantity"] += balance.quantity
            row["current_value"] += balance.value

        grouped_movements = movement_query.values(
            "warehouse_id", "warehouse__name", "product_id", "product__name", "product__sku",
            "product__unit", "variant_id", "variant__name",
        ).annotate(
            inbound=Sum("quantity", filter=Q(direction=InventoryMovement.Direction.IN)),
            outbound=Sum("quantity", filter=Q(direction=InventoryMovement.Direction.OUT)),
            consumed=Sum("quantity", filter=Q(
                direction=InventoryMovement.Direction.OUT,
                kind__in=[
                    InventoryMovement.Kind.SALE, InventoryMovement.Kind.SERVICE_CONSUMPTION,
                    InventoryMovement.Kind.INTERNAL_CONSUMPTION,
                ],
            )),
        )
        for movement in grouped_movements:
            key = (movement["warehouse_id"], movement["product_id"], movement["variant_id"])
            row = rows_by_key.setdefault(key, {
                "warehouse": str(movement["warehouse_id"]), "warehouse_name": movement["warehouse__name"],
                "product": str(movement["product_id"]), "product_name": movement["product__name"],
                "product_sku": movement["product__sku"],
                "variant": str(movement["variant_id"]) if movement["variant_id"] else None,
                "variant_name": movement["variant__name"], "unit": movement["product__unit"],
                "current_quantity": Decimal("0"), "current_value": Decimal("0"),
                "net_quantity": Decimal("0"), "consumed_quantity": Decimal("0"),
            })
            row["net_quantity"] += (movement["inbound"] or Decimal("0")) - (movement["outbound"] or Decimal("0"))
            row["consumed_quantity"] += movement["consumed"] or Decimal("0")

        output = []
        totals_by_unit = {}
        for row in rows_by_key.values():
            closing = row["current_quantity"]
            opening = max(Decimal("0"), closing - row["net_quantity"])
            average = (opening + closing) / Decimal("2")
            consumed = row["consumed_quantity"]
            daily = consumed / Decimal(days)
            turnover = consumed / average if average > 0 else None
            days_cover = closing / daily if daily > 0 else None
            unit_total = totals_by_unit.setdefault(row["unit"], {
                "unit": row["unit"], "consumed": Decimal("0"), "average": Decimal("0"),
            })
            unit_total["consumed"] += consumed
            unit_total["average"] += average
            output.append({
                "warehouse": row["warehouse"], "warehouse_name": row["warehouse_name"],
                "product": row["product"], "product_name": row["product_name"],
                "product_sku": row["product_sku"], "variant": row["variant"],
                "variant_name": row["variant_name"], "unit": row["unit"],
                "opening_quantity": f"{opening:.3f}", "current_quantity": f"{closing:.3f}",
                "average_quantity": f"{average:.3f}", "consumed_quantity": f"{consumed:.3f}",
                "daily_average": f"{daily:.3f}",
                "turnover_ratio": f"{turnover:.3f}" if turnover is not None else None,
                "days_of_stock": f"{days_cover:.1f}" if days_cover is not None else None,
                "current_value": f"{row['current_value']:.2f}",
            })
        output.sort(key=lambda item: (
            item["unit"], -Decimal(item["consumed_quantity"]),
            item["product_name"], item["warehouse_name"],
        ))
        unit_summaries = [{
            "unit": item["unit"], "consumed_quantity": f"{item['consumed']:.3f}",
            "average_quantity": f"{item['average']:.3f}",
            "turnover_ratio": f"{item['consumed'] / item['average']:.3f}" if item["average"] else None,
        } for item in sorted(totals_by_unit.values(), key=lambda entry: entry["unit"])]
        data = {
            "date_from": date_from.isoformat(), "date_to": date_to.isoformat(), "days": days,
            "totals_by_unit": unit_summaries,
            "results": output,
        }

        if fmt in {"excel", "pdf"}:
            if fmt == "excel":
                content = build_rotation_excel(company=tenant, data=data)
                content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                extension = "xlsx"
            else:
                content = build_rotation_pdf(company=tenant, data=data)
                content_type = "application/pdf"
                extension = "pdf"
            response = HttpResponse(content, content_type=content_type)
            response["Content-Disposition"] = (
                f'attachment; filename="rotacion-inventario-{date_from}-{date_to}.{extension}"'
            )
            return response

        if fmt == "csv":
            response = HttpResponse(content_type="text/csv; charset=utf-8")
            response.write("\ufeff")
            response["Content-Disposition"] = f'attachment; filename="rotacion-inventario-{date_from}-{date_to}.csv"'
            writer = csv.writer(response)
            writer.writerow(["Bodega", "SKU", "Producto", "Variante", "Unidad", "Stock inicial",
                             "Stock actual", "Stock promedio", "Consumo del período", "Consumo diario",
                             "Rotación x", "Días de cobertura", "Valor actual"])
            writer.writerows([
                [_safe_csv_text(item["warehouse_name"]), _safe_csv_text(item["product_sku"]),
                 _safe_csv_text(item["product_name"]), _safe_csv_text(item["variant_name"] or ""),
                 _safe_csv_text(item["unit"]), item["opening_quantity"],
                 item["current_quantity"], item["average_quantity"], item["consumed_quantity"],
                 item["daily_average"], item["turnover_ratio"] or "", item["days_of_stock"] or "",
                 item["current_value"]]
                for item in output
            ])
            return response

        return Response(data)


class StockBatchViewSet(TenantModelViewSet):
    branch_scope_fields = ("warehouse__branch_id",)
    serializer_class = StockBatchSerializer
    http_method_names = ["get", "head", "options"]
    permission_map = {
        "list": "inventory.read", "retrieve": "inventory.read",
        "create": "inventory.read", "update": "inventory.read",
        "partial_update": "inventory.read", "destroy": "inventory.read",
    }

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


class StockSerialViewSet(TenantModelViewSet):
    branch_scope_fields = ("warehouse__branch_id",)
    serializer_class = StockSerialSerializer
    http_method_names = ["get", "head", "options"]
    permission_map = {
        "list": "inventory.read", "retrieve": "inventory.read",
        "create": "inventory.read", "update": "inventory.read",
        "partial_update": "inventory.read", "destroy": "inventory.read",
    }

    def queryset_for_tenant(self, tenant):
        return StockSerial.objects.filter(company=tenant).select_related(
            "warehouse", "product", "variant", "batch", "sale_line__sale",
        )

    def filter_queryset(self, queryset):
        query = self.request.query_params
        if query.get("status"):
            queryset = queryset.filter(status=query["status"])
        if query.get("warehouse"):
            queryset = queryset.filter(warehouse_id=query["warehouse"])
        if query.get("product"):
            queryset = queryset.filter(product_id=query["product"])
        queryset = queryset.order_by("serial")
        if query.get("q"):
            queryset = queryset.filter(serial__icontains=query["q"])[:50]
        return queryset


class InventoryMovementViewSet(TenantModelViewSet):
    branch_scope_fields = ("warehouse__branch_id",)
    serializer_class = InventoryMovementSerializer
    http_method_names = ["get", "post", "head", "options"]
    permission_map = {
        "list": "inventory.read", "retrieve": "inventory.read", "create": "inventory.write",
        "update": "inventory.write", "partial_update": "inventory.write", "destroy": "inventory.write",
    }
    search_fields = ["product__name", "product__sku", "note", "reference_id"]
    ordering_fields = ["created_at", "quantity", "balance_after"]

    def get_serializer_class(self):
        if self.action == "create":
            return ManualMovementSerializer
        return InventoryMovementSerializer

    def queryset_for_tenant(self, tenant):
        queryset = InventoryMovement.objects.filter(company=tenant).select_related(
            "warehouse", "product", "actor",
        )
        params = self.request.query_params
        if params.get("warehouse"):
            queryset = queryset.filter(warehouse_id=params["warehouse"])
        if params.get("product"):
            queryset = queryset.filter(product_id=params["product"])
        if params.get("kind") in InventoryMovement.Kind.values:
            queryset = queryset.filter(kind=params["kind"])
        if params.get("direction") in InventoryMovement.Direction.values:
            queryset = queryset.filter(direction=params["direction"])
        if params.get("reference_type"):
            queryset = queryset.filter(reference_type=params["reference_type"])
        if params.get("reference_id"):
            queryset = queryset.filter(reference_id=params["reference_id"])
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = ManualMovementSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        movement = create_manual_movement(
            company=self.get_tenant(), actor=request.user, **serializer.validated_data,
        )
        return Response(InventoryMovementSerializer(movement).data, status=status.HTTP_201_CREATED)


class PurchaseOrderViewSet(TenantModelViewSet):
    branch_scope_fields = ("warehouse__branch_id",)
    serializer_class = PurchaseOrderSerializer
    audit_name = "purchase_order"
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_map = {
        **PURCHASE_READ, **PURCHASE_WRITE,
        "submit": "purchases.write", "receive": "purchases.write",
        "payments": "purchases.write", "cancel": "purchases.write",
        "returns": "purchases.write",
    }
    search_fields = ["number", "supplier__name", "notes"]
    ordering_fields = ["created_at", "expected_at", "ordered_at", "status", "number"]

    def get_serializer_class(self):
        if self.action in {"create", "partial_update"}:
            return PurchaseOrderWriteSerializer
        return PurchaseOrderSerializer

    def queryset_for_tenant(self, tenant):
        queryset = (PurchaseOrder.objects.filter(company=tenant)
                    .select_related("supplier", "warehouse", "created_by")
                    .prefetch_related(
                        "lines__product", "lines__supplier_return_lines", "payments",
                        "supplier_returns__lines__purchase_line__product",
                        "supplier_returns__lines__batch",
                    ))
        params = self.request.query_params
        if params.get("status") in PurchaseOrder.Status.values:
            queryset = queryset.filter(status=params["status"])
        if params.get("supplier"):
            queryset = queryset.filter(supplier_id=params["supplier"])
        if params.get("warehouse"):
            queryset = queryset.filter(warehouse_id=params["warehouse"])
        if params.get("branch"):
            try:
                branch_id = UUID(params["branch"])
            except (TypeError, ValueError) as error:
                raise ValidationError({"branch": "Selecciona una sucursal válida."}) from error
            if not Branch.objects.filter(pk=branch_id, company=tenant).exists():
                raise ValidationError({"branch": "La sucursal no pertenece a la empresa activa."})
            queryset = queryset.filter(warehouse__branch_id=branch_id)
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
            returned_total = Coalesce(Subquery(
                SupplierReturnLine.objects.filter(supplier_return__purchase=OuterRef("pk"))
                .values("supplier_return__purchase")
                .annotate(total=Sum(F("quantity") * F("purchase_line__unit_cost")))
                .values("total"),
                output_field=DecimalField(max_digits=18, decimal_places=4),
            ), Decimal("0"))
            queryset = queryset.annotate(
                paid_total=paid_total, lines_total=lines_total, returned_total=returned_total,
            ).annotate(net_total=F("lines_total") - F("returned_total"))
            if payment_status == PurchaseOrder.PaymentStatus.PAID:
                queryset = queryset.filter(paid_total=F("net_total"))
            elif payment_status == PurchaseOrder.PaymentStatus.PARTIAL:
                queryset = queryset.filter(paid_total__gt=0, paid_total__lt=F("net_total"))
            elif payment_status == PurchaseOrder.PaymentStatus.CREDIT:
                queryset = queryset.filter(paid_total__gt=F("net_total"))
            else:
                queryset = queryset.filter(paid_total__lte=0, net_total__gt=0)
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = create_purchase_order(
            company=self.get_tenant(), actor=request.user, **serializer.validated_data,
        )
        return Response(
            PurchaseOrderSerializer(order, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        order = update_purchase_order(
            order=instance, actor=request.user, **serializer.validated_data,
        )
        return Response(PurchaseOrderSerializer(order, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        order = submit_purchase_order(order=self.get_object(), actor=request.user)
        return Response(PurchaseOrderSerializer(order, context=self.get_serializer_context()).data)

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

    @action(detail=True, methods=["post"])
    def returns(self, request, pk=None):
        serializer = SupplierReturnInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = return_purchase_order(
            order=self.get_object(), actor=request.user, **serializer.validated_data,
        )
        document = SupplierReturnSerializer(document).data
        order = self.get_object()
        data = PurchaseOrderSerializer(order, context=self.get_serializer_context()).data
        data["latest_return"] = document
        return Response(data, status=status.HTTP_201_CREATED)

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

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        order = cancel_purchase_order(
            order=self.get_object(), actor=request.user, reason=_reason(request),
        )
        return Response(PurchaseOrderSerializer(order, context=self.get_serializer_context()).data)


class TransferViewSet(TenantModelViewSet):
    branch_scope_fields = ("from_warehouse__branch_id", "to_warehouse__branch_id",)
    serializer_class = TransferSerializer
    audit_name = "transfer"
    http_method_names = ["get", "post", "head", "options"]
    permission_map = {
        **INVENTORY_READ, "create": "inventory.write",
        "request": "inventory.write", "approve": "inventory.write",
        "ship": "inventory.write", "receive": "inventory.write",
        "cancel": "inventory.write",
        "update": "inventory.write", "partial_update": "inventory.write", "destroy": "inventory.write",
    }
    search_fields = ["number", "notes"]
    ordering_fields = ["created_at", "dispatched_at", "completed_at", "status", "number"]

    def get_serializer_class(self):
        if self.action == "create":
            return TransferWriteSerializer
        return TransferSerializer

    def queryset_for_tenant(self, tenant):
        queryset = (Transfer.objects.filter(company=tenant)
                    .select_related("from_warehouse", "to_warehouse", "created_by")
                    .prefetch_related("lines__product"))
        params = self.request.query_params
        if params.get("status") in Transfer.Status.values:
            queryset = queryset.filter(status=params["status"])
        if params.get("warehouse"):
            warehouse = params["warehouse"]
            queryset = queryset.filter(
                Q(from_warehouse_id=warehouse) | Q(to_warehouse_id=warehouse)
            )
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        transfer = create_transfer(
            company=self.get_tenant(), actor=request.user, **serializer.validated_data,
        )
        return Response(
            TransferSerializer(transfer, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def request(self, request, pk=None):
        transfer = request_transfer(transfer=self.get_object(), actor=request.user)
        return Response(TransferSerializer(transfer, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        transfer = approve_transfer(transfer=self.get_object(), actor=request.user)
        return Response(TransferSerializer(transfer, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"], url_path="dispatch")
    def ship(self, request, pk=None):
        transfer = dispatch_transfer(transfer=self.get_object(), actor=request.user)
        return Response(TransferSerializer(transfer, context=self.get_serializer_context()).data)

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

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        transfer = cancel_transfer(
            transfer=self.get_object(), actor=request.user, reason=_reason(request),
        )
        return Response(TransferSerializer(transfer, context=self.get_serializer_context()).data)


class StocktakeViewSet(TenantModelViewSet):
    branch_scope_fields = ("warehouse__branch_id",)
    serializer_class = StocktakeSerializer
    audit_name = "stocktake"
    http_method_names = ["get", "post", "head", "options"]
    permission_map = {
        **INVENTORY_READ, "create": "inventory.write", "complete": "inventory.write",
        "cancel": "inventory.write", "update": "inventory.write",
        "partial_update": "inventory.write", "destroy": "inventory.write",
    }
    search_fields = ["number", "notes"]
    ordering_fields = ["created_at", "completed_at", "status", "number"]

    def get_serializer_class(self):
        if self.action == "create":
            return StocktakeWriteSerializer
        return StocktakeSerializer

    def queryset_for_tenant(self, tenant):
        queryset = (Stocktake.objects.filter(company=tenant)
                    .select_related("warehouse", "created_by")
                    .prefetch_related("lines__product"))
        params = self.request.query_params
        if params.get("status") in Stocktake.Status.values:
            queryset = queryset.filter(status=params["status"])
        if params.get("warehouse"):
            queryset = queryset.filter(warehouse_id=params["warehouse"])
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        stocktake = create_stocktake(
            company=self.get_tenant(), actor=request.user, **serializer.validated_data,
        )
        return Response(
            StocktakeSerializer(stocktake, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        stocktake = complete_stocktake(stocktake=self.get_object(), actor=request.user)
        return Response(StocktakeSerializer(stocktake, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        stocktake = cancel_stocktake(
            stocktake=self.get_object(), actor=request.user, reason=_reason(request),
        )
        return Response(StocktakeSerializer(stocktake, context=self.get_serializer_context()).data)
