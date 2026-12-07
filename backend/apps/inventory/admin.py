from django.contrib import admin

from apps.tenancy.admin import TenantScopedAdmin

from .models import (
    Category, CustomerReturn, CustomerReturnLine, Document, InventoryMovement, Product, PurchaseLine, PurchaseOrder, StockBalance,
    ServiceRecipeItem, ServiceRecipeSnapshot, StockBatch, StockSerial, Stocktake, StocktakeLine, Supplier, SupplierPayment,
    SupplierReturn, SupplierReturnLine, Transfer,
    TransferLine, Warehouse,
)


@admin.register(Category)
class CategoryAdmin(TenantScopedAdmin):
    list_display = ("name", "parent", "company", "active")
    list_filter = ("active", "company")
    search_fields = ("name",)


@admin.register(Product)
class ProductAdmin(TenantScopedAdmin):
    list_display = ("sku", "name", "kind", "category", "unit", "cost", "price", "reorder_point", "active", "company")
    list_filter = ("kind", "active", "company", "category", "unit")
    search_fields = ("sku", "name", "barcode", "serial_number", "internal_code")


@admin.register(Document)
class DocumentAdmin(TenantScopedAdmin):
    list_display = ("name", "original_name", "content_type", "size", "product", "company")
    list_filter = ("company", "content_type")
    search_fields = ("name", "original_name")
    readonly_fields = ("size", "created_at", "updated_at")


@admin.register(Warehouse)
class WarehouseAdmin(TenantScopedAdmin):
    list_display = ("name", "code", "branch", "active", "company")
    list_filter = ("active", "company", "branch")
    search_fields = ("name", "code", "address")


@admin.register(ServiceRecipeItem)
class ServiceRecipeItemAdmin(TenantScopedAdmin):
    list_display = ("service", "branch", "warehouse", "product", "variant", "quantity", "company")
    list_filter = ("company", "branch", "warehouse")
    search_fields = ("service__name", "product__name", "product__sku")


@admin.register(ServiceRecipeSnapshot)
class ServiceRecipeSnapshotAdmin(TenantScopedAdmin):
    list_display = ("booking", "product_name", "warehouse", "quantity", "consumed_at", "company")
    list_filter = ("company", "consumed_at", "warehouse")
    search_fields = ("product_name", "product_sku", "booking__public_code")
    readonly_fields = [field.name for field in ServiceRecipeSnapshot._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Supplier)
class SupplierAdmin(TenantScopedAdmin):
    list_display = ("name", "tax_identifier", "contact_name", "email", "active", "company")
    list_filter = ("active", "company")
    search_fields = ("name", "tax_identifier", "contact_name", "email")


@admin.register(StockBalance)
class StockBalanceAdmin(TenantScopedAdmin):
    list_display = ("warehouse", "product", "quantity", "average_cost", "company")
    list_filter = ("company", "warehouse")
    search_fields = ("product__sku", "product__name", "warehouse__name")
    readonly_fields = [field.name for field in StockBalance._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(StockBatch)
class StockBatchAdmin(TenantScopedAdmin):
    list_display = ("lot_code", "product", "warehouse", "expires_on", "quantity", "active", "company")
    list_filter = ("active", "warehouse", "company")
    search_fields = ("lot_code", "product__name", "product__sku")
    readonly_fields = [field.name for field in StockBatch._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(StockSerial)
class StockSerialAdmin(TenantScopedAdmin):
    list_display = ("serial", "product", "warehouse", "status", "company")
    list_filter = ("status", "warehouse", "company")
    search_fields = ("serial", "product__name", "product__sku")
    readonly_fields = [field.name for field in StockSerial._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(InventoryMovement)
class InventoryMovementAdmin(TenantScopedAdmin):
    list_display = ("created_at", "kind", "direction", "quantity", "product", "warehouse", "balance_after", "company")
    list_filter = ("kind", "direction", "company", "warehouse")
    search_fields = ("product__sku", "product__name", "reference_id", "note")
    date_hierarchy = "created_at"
    readonly_fields = [field.name for field in InventoryMovement._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class PurchaseLineInline(admin.TabularInline):
    model = PurchaseLine
    extra = 0
    readonly_fields = ("product", "quantity", "received_quantity", "unit_cost", "created_at", "updated_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(TenantScopedAdmin):
    list_display = ("number", "supplier", "warehouse", "status", "expected_at", "due_date", "received_at", "company")
    list_filter = ("status", "company", "warehouse", "supplier")
    search_fields = ("number", "supplier__name", "notes")
    readonly_fields = [field.name for field in PurchaseOrder._meta.fields]
    inlines = [PurchaseLineInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class TransferLineInline(admin.TabularInline):
    model = TransferLine
    extra = 0
    readonly_fields = ("product", "quantity", "received_quantity", "unit_cost", "created_at", "updated_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Transfer)
class TransferAdmin(TenantScopedAdmin):
    list_display = ("number", "from_warehouse", "to_warehouse", "status", "requested_at", "approved_at", "completed_at", "company")
    list_filter = ("status", "company", "from_warehouse", "to_warehouse")
    search_fields = ("number", "notes")
    readonly_fields = [field.name for field in Transfer._meta.fields]
    inlines = [TransferLineInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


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


class StocktakeLineInline(admin.TabularInline):
    model = StocktakeLine
    extra = 0
    readonly_fields = ("product", "counted_quantity", "expected_quantity", "difference", "created_at", "updated_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Stocktake)
class StocktakeAdmin(TenantScopedAdmin):
    list_display = ("number", "warehouse", "status", "completed_at", "company")
    list_filter = ("status", "company", "warehouse")
    search_fields = ("number", "notes")
    readonly_fields = [field.name for field in Stocktake._meta.fields]
    inlines = [StocktakeLineInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class CustomerReturnLineInline(admin.TabularInline):
    model = CustomerReturnLine
    extra = 0
    readonly_fields = [field.name for field in CustomerReturnLine._meta.fields]
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(CustomerReturn)
class CustomerReturnAdmin(TenantScopedAdmin):
    list_display = ("created_at", "sale", "reason", "created_by", "company")
    list_filter = ("company",)
    search_fields = ("sale__number", "reason")
    readonly_fields = [field.name for field in CustomerReturn._meta.fields]
    inlines = [CustomerReturnLineInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class SupplierReturnLineInline(admin.TabularInline):
    model = SupplierReturnLine
    extra = 0
    readonly_fields = [field.name for field in SupplierReturnLine._meta.fields]
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(SupplierReturn)
class SupplierReturnAdmin(TenantScopedAdmin):
    list_display = ("created_at", "purchase", "reason", "created_by", "company")
    list_filter = ("company",)
    search_fields = ("purchase__number", "reason")
    readonly_fields = [field.name for field in SupplierReturn._meta.fields]
    inlines = [SupplierReturnLineInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
