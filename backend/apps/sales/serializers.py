from decimal import Decimal

from rest_framework import serializers

from apps.catalog.models import Service, SessionPackage
from apps.customers.models import Customer
from apps.inventory.models import (
    CustomerReturn,
    CustomerReturnLine,
    Product,
    ProductVariant,
    StockBatch,
    Warehouse,
)
from apps.tenancy.models import Branch
from apps.tenancy.serializers import request_tenant

from .models import (
    BookingCommission,
    CashSession,
    CommissionRate,
    CustomerPackage,
    Expense,
    PaymentRecord,
    Sale,
    SaleLine,
    Tip,
)


class RejectCompanyMixin:
    def to_internal_value(self, data):
        if "company" in data:
            raise serializers.ValidationError({"company": "La empresa se asigna desde el contexto autenticado."})
        return super().to_internal_value(data)


class PaymentSerializer(serializers.ModelSerializer):
    company = serializers.UUIDField(source="company_id", read_only=True)
    sale_number = serializers.CharField(source="sale.number", read_only=True)
    method_display = serializers.CharField(source="get_method_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    cash_session_number = serializers.CharField(
        source="cash_session.number", read_only=True, allow_null=True,
    )
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True, allow_null=True)

    class Meta:
        model = PaymentRecord
        fields = ["id", "company", "sale", "sale_number", "cash_session",
                  "cash_session_number", "method", "method_display", "amount", "reference",
                  "status", "status_display", "refunded_at", "created_by_email", "created_at"]
        read_only_fields = fields


class SaleLineSerializer(serializers.ModelSerializer):
    product_name = serializers.SerializerMethodField()
    service_name = serializers.SerializerMethodField()
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    variant = serializers.UUIDField(source="variant_id", read_only=True, allow_null=True)
    batch = serializers.UUIDField(source="batch_id", read_only=True, allow_null=True)
    variant_name = serializers.CharField(read_only=True)
    line_total = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)

    class Meta:
        model = SaleLine
        fields = ["id", "kind", "kind_display", "product", "product_name", "service",
                  "service_name", "package", "variant", "variant_name", "description", "sku",
                  "quantity", "unit_price", "unit_cost", "batch", "serials", "line_total"]
        read_only_fields = fields

    def get_product_name(self, obj):
        return obj.product.name if obj.product_id else None

    def get_service_name(self, obj):
        return obj.service.name if obj.service_id else None


class SaleSerializer(serializers.ModelSerializer):
    company = serializers.UUIDField(source="company_id", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    customer_name = serializers.SerializerMethodField()
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True, allow_null=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    subtotal = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    total = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    tax_breakdown = serializers.SerializerMethodField()
    paid_total = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    balance = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True, allow_null=True)
    lines = SaleLineSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    inventory_returns = serializers.SerializerMethodField()

    class Meta:
        model = Sale
        fields = ["id", "company", "number", "branch", "branch_name", "customer", "customer_name",
                  "warehouse", "warehouse_name", "status", "status_display", "subtotal", "discount",
                  "total", "tax_breakdown", "paid_total", "balance", "notes", "completed_at",
                  "canceled_at", "canceled_reason", "created_by_email", "lines", "payments",
                  "created_at", "updated_at", "inventory_returns"]
        read_only_fields = fields

    def get_customer_name(self, obj):
        return str(obj.customer) if obj.customer_id else None

    def get_tax_breakdown(self, obj):
        breakdown = obj.tax_breakdown
        return {"base": f"{breakdown['base']:.2f}", "tax": f"{breakdown['tax']:.2f}"}

    def get_inventory_returns(self, obj):
        return CustomerReturnSerializer(obj.inventory_returns.all(), many=True).data


class CustomerReturnLineSerializer(serializers.ModelSerializer):
    sale_line = serializers.UUIDField(source="sale_line_id", read_only=True)
    product_name = serializers.CharField(source="sale_line.product.name", read_only=True)
    batch_code = serializers.CharField(source="batch.lot_code", read_only=True, allow_null=True)

    class Meta:
        model = CustomerReturnLine
        fields = ["id", "sale_line", "product_name", "quantity", "batch", "batch_code", "serials"]
        read_only_fields = fields


class CustomerReturnSerializer(serializers.ModelSerializer):
    lines = CustomerReturnLineSerializer(many=True, read_only=True)
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True, allow_null=True)

    class Meta:
        model = CustomerReturn
        fields = ["id", "sale", "reason", "created_by_email", "created_at", "lines"]
        read_only_fields = fields


class SaleLineInputSerializer(RejectCompanyMixin, serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(), required=False, allow_null=True,
    )
    service = serializers.PrimaryKeyRelatedField(
        queryset=Service.objects.all(), required=False, allow_null=True,
    )
    package = serializers.PrimaryKeyRelatedField(
        queryset=SessionPackage.objects.all(), required=False, allow_null=True,
    )
    variant = serializers.PrimaryKeyRelatedField(
        queryset=ProductVariant.objects.all(), required=False, allow_null=True,
    )
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    unit_price = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0"),
        required=False, allow_null=True,
    )
    batch = serializers.PrimaryKeyRelatedField(
        queryset=StockBatch.objects.all(), required=False, allow_null=True,
    )
    serials = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, allow_empty=True,
    )

    def validate(self, attrs):
        items = [attrs.get(field) for field in ("product", "service", "package")]
        if sum(item is not None for item in items) != 1:
            raise serializers.ValidationError(
                "Cada línea debe indicar un producto, un servicio o un plan, solo uno."
            )
        return attrs


class SaleWriteSerializer(RejectCompanyMixin, serializers.Serializer):
    branch = serializers.PrimaryKeyRelatedField(queryset=Branch.objects.all())
    customer = serializers.PrimaryKeyRelatedField(
        queryset=Customer.objects.all(), required=False, allow_null=True,
    )
    warehouse = serializers.PrimaryKeyRelatedField(
        queryset=Warehouse.objects.all(), required=False, allow_null=True,
    )
    discount = serializers.DecimalField(
        max_digits=18, decimal_places=2, min_value=Decimal("0"), required=False, default=Decimal("0"),
    )
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    lines = SaleLineInputSerializer(many=True, allow_empty=False)

    def validate(self, attrs):
        if self.instance is not None and "lines" in self.initial_data:
            raise serializers.ValidationError(
                {"lines": "Anula la venta y crea una nueva para cambiar las líneas."}
            )
        if (self.instance is not None and "branch" in attrs
                and attrs["branch"] != self.instance.branch):
            raise serializers.ValidationError(
                {"branch": "La sucursal de una venta no se puede cambiar."}
            )
        return attrs


class PaymentInputSerializer(RejectCompanyMixin, serializers.Serializer):
    method = serializers.ChoiceField(choices=PaymentRecord.Method.choices)
    amount = serializers.DecimalField(max_digits=18, decimal_places=2, min_value=Decimal("0.01"))
    reference = serializers.CharField(required=False, allow_blank=True, max_length=120)
    cash_session = serializers.PrimaryKeyRelatedField(
        queryset=CashSession.objects.all(), required=False, allow_null=True,
    )


class CompleteSaleSerializer(RejectCompanyMixin, serializers.Serializer):
    payments = PaymentInputSerializer(many=True, required=False, default=list)


class SaleReturnLineInputSerializer(RejectCompanyMixin, serializers.Serializer):
    sale_line = serializers.PrimaryKeyRelatedField(queryset=SaleLine.objects.all())
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    batch = serializers.PrimaryKeyRelatedField(
        queryset=StockBatch.objects.all(), required=False, allow_null=True,
    )
    serials = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, allow_empty=True,
    )


class SaleReturnInputSerializer(RejectCompanyMixin, serializers.Serializer):
    reason = serializers.CharField(max_length=240)
    lines = SaleReturnLineInputSerializer(many=True, allow_empty=False)


class BookingPaymentInputSerializer(RejectCompanyMixin, serializers.Serializer):
    method = serializers.ChoiceField(choices=PaymentRecord.Method.choices)
    amount = serializers.DecimalField(max_digits=18, decimal_places=2, min_value=Decimal("0.01"))
    reference = serializers.CharField(required=False, allow_blank=True, max_length=120)


class TipSerializer(serializers.ModelSerializer):
    worker_name = serializers.CharField(source="worker.__str__", read_only=True)
    method_display = serializers.CharField(source="get_method_display", read_only=True)
    delivered = serializers.SerializerMethodField()

    class Meta:
        model = Tip
        fields = ["id", "worker", "worker_name", "method", "method_display", "amount",
                  "received_at", "delivered"]
        read_only_fields = fields

    def get_delivered(self, obj):
        return obj.delivery_id is not None


class TipDeliveryInputSerializer(RejectCompanyMixin, serializers.Serializer):
    worker = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    date_from = serializers.DateField(required=False, allow_null=True)
    date_to = serializers.DateField(required=False, allow_null=True)


class TipInputSerializer(RejectCompanyMixin, serializers.Serializer):
    method = serializers.ChoiceField(choices=PaymentRecord.Method.choices)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=240)


class CashSessionSerializer(serializers.ModelSerializer):
    company = serializers.UUIDField(source="company_id", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    cash_sales_total = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    cash_expenses_total = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    expected_cash = serializers.DecimalField(max_digits=18, decimal_places=2, read_only=True)
    opened_by_email = serializers.EmailField(source="opened_by.email", read_only=True, allow_null=True)
    closed_by_email = serializers.EmailField(source="closed_by.email", read_only=True, allow_null=True)

    class Meta:
        model = CashSession
        fields = ["id", "company", "number", "branch", "branch_name", "status", "status_display",
                  "opening_amount", "cash_sales_total", "cash_expenses_total", "expected_cash",
                  "closing_amount", "expected_amount", "difference", "opened_at", "closed_at",
                  "notes", "closing_notes", "opened_by_email", "closed_by_email", "created_at"]
        read_only_fields = fields


class OpenCashSessionSerializer(RejectCompanyMixin, serializers.Serializer):
    branch = serializers.PrimaryKeyRelatedField(queryset=Branch.objects.all())
    opening_amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, min_value=Decimal("0"), required=False, default=Decimal("0"),
    )
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class CloseCashSessionSerializer(RejectCompanyMixin, serializers.Serializer):
    closing_amount = serializers.DecimalField(max_digits=18, decimal_places=2, min_value=Decimal("0"))
    closing_notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class ExpenseSerializer(serializers.ModelSerializer):
    company = serializers.UUIDField(source="company_id", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    cash_session_number = serializers.CharField(
        source="cash_session.number", read_only=True, allow_null=True,
    )
    method_display = serializers.CharField(source="get_method_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True, allow_null=True)

    class Meta:
        model = Expense
        fields = ["id", "company", "number", "branch", "branch_name", "cash_session",
                  "cash_session_number", "category", "description", "amount", "method",
                  "method_display", "reference", "incurred_at", "status", "status_display",
                  "canceled_at", "canceled_reason", "created_by_email", "created_at", "updated_at"]
        read_only_fields = fields


class ExpenseWriteSerializer(RejectCompanyMixin, serializers.Serializer):
    branch = serializers.PrimaryKeyRelatedField(queryset=Branch.objects.all())
    cash_session = serializers.PrimaryKeyRelatedField(
        queryset=CashSession.objects.all(), required=False, allow_null=True,
    )
    category = serializers.CharField(max_length=120)
    description = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    amount = serializers.DecimalField(max_digits=18, decimal_places=2, min_value=Decimal("0.01"))
    method = serializers.ChoiceField(choices=Expense.Method.choices)
    reference = serializers.CharField(required=False, allow_blank=True, max_length=120)
    incurred_at = serializers.DateTimeField(required=False, allow_null=True)


class CommissionRateSerializer(serializers.ModelSerializer):
    worker_name = serializers.CharField(source="worker.__str__", read_only=True)
    service_name = serializers.CharField(source="service.name", read_only=True)

    class Meta:
        model = CommissionRate
        fields = ["id", "worker", "worker_name", "service", "service_name", "percentage", "active"]
        read_only_fields = ["id", "worker_name", "service_name"]

    def validate(self, attrs):
        company = request_tenant(self.context["request"])
        worker = attrs.get("worker", getattr(self.instance, "worker", None))
        service = attrs.get("service", getattr(self.instance, "service", None))
        if worker.company_id != company.id or service.company_id != company.id:
            raise serializers.ValidationError({
                "detail": "El trabajador y el servicio deben pertenecer a la empresa activa.",
            })
        return attrs


class BookingCommissionSerializer(serializers.ModelSerializer):
    worker_name = serializers.CharField(source="worker.__str__", read_only=True)
    service_name = serializers.CharField(source="service.name", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    booking_code = serializers.CharField(source="booking.public_code", read_only=True)
    reversed_amount = serializers.SerializerMethodField()

    class Meta:
        model = BookingCommission
        fields = [
            "id", "booking", "booking_code", "worker", "worker_name", "service", "service_name",
            "branch", "branch_name", "percentage", "base_amount", "amount", "reversed_amount",
            "accrued_at",
        ]
        read_only_fields = fields

    def get_reversed_amount(self, obj):
        return sum(obj.reversals.values_list("amount", flat=True), Decimal("0"))


class CommissionReversalInputSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=240)
    amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0.01"), required=False,
    )


class CustomerPackageSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.__str__", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    service_names = serializers.SerializerMethodField()
    sessions_used = serializers.IntegerField(read_only=True)
    sessions_remaining = serializers.IntegerField(read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    expired = serializers.BooleanField(read_only=True)
    sale = serializers.UUIDField(source="sale_line.sale_id", read_only=True)
    sale_number = serializers.CharField(source="sale_line.sale.number", read_only=True)
    price = serializers.DecimalField(
        source="sale_line.line_total", max_digits=18, decimal_places=2, read_only=True,
    )

    class Meta:
        model = CustomerPackage
        fields = ["id", "customer", "customer_name", "package", "name", "branch", "branch_name",
                  "services", "service_names", "session_count", "sessions_used",
                  "sessions_remaining", "session_value", "price", "expires_on", "expired",
                  "status", "status_display", "sale", "sale_number", "created_at"]
        read_only_fields = fields

    def get_service_names(self, obj):
        return [service.name for service in obj.services.all()]


class PackageOptionSerializer(serializers.ModelSerializer):
    """What the agenda needs to offer a plan; leaves out prices and sales."""

    sessions_remaining = serializers.IntegerField(read_only=True)

    class Meta:
        model = CustomerPackage
        fields = ["id", "name", "session_count", "sessions_remaining", "expires_on"]
        read_only_fields = fields


class SellPackageSerializer(RejectCompanyMixin, serializers.Serializer):
    branch = serializers.PrimaryKeyRelatedField(queryset=Branch.objects.all())
    customer = serializers.PrimaryKeyRelatedField(queryset=Customer.objects.all())
    package = serializers.PrimaryKeyRelatedField(queryset=SessionPackage.objects.all())
    method = serializers.ChoiceField(choices=PaymentRecord.Method.choices)
    reference = serializers.CharField(required=False, allow_blank=True, max_length=120)
