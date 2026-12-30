import uuid
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.db import models
from django.db.models import Count, F, Q
from django.utils import timezone

from apps.tenancy.models import Branch, TenantScopedModel


def _reference(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def default_sale_number():
    return _reference("VTA")


def default_cash_session_number():
    return _reference("CJ")


def default_expense_number():
    return _reference("GTO")


class CashSession(TenantScopedModel):
    """Shift-level cash drawer reconciled on close."""

    class Status(models.TextChoices):
        OPEN = "open", "Abierta"
        CLOSED = "closed", "Cerrada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    number = models.CharField(max_length=32, default=default_cash_session_number)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="cash_sessions")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.OPEN)
    opening_amount = models.DecimalField(max_digits=18, decimal_places=2, default=Decimal("0"))
    closing_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    expected_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    difference = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    opened_at = models.DateTimeField(default=timezone.now)
    closed_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    closing_notes = models.TextField(blank=True)
    opened_by = models.ForeignKey(
        "identity.User", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="cash_sessions_opened",
    )
    closed_by = models.ForeignKey(
        "identity.User", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="cash_sessions_closed",
    )

    class Meta:
        ordering = ["-opened_at"]
        indexes = [
            models.Index(fields=["company", "branch", "status", "opened_at"]),
            models.Index(fields=["company", "opened_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["company", "number"], name="unique_cash_session_number_per_company"),
            models.UniqueConstraint(
                fields=["company", "branch"], condition=Q(status="open"),
                name="unique_open_cash_session_per_branch",
            ),
            models.CheckConstraint(condition=Q(opening_amount__gte=0), name="cash_opening_not_negative"),
            models.CheckConstraint(
                condition=Q(closing_amount__isnull=True) | Q(closing_amount__gte=0),
                name="cash_closing_not_negative",
            ),
        ]

    def __str__(self):
        return f"{self.number} · {self.branch}"

    @property
    def cash_sales_total(self):
        # Summed in Python so that lists can use their prefetched payments.
        return sum((payment.amount for payment in self.payments.all()
                    if payment.method == PaymentRecord.Method.CASH
                    and payment.status == PaymentRecord.Status.COMPLETED), Decimal("0"))

    @property
    def cash_expenses_total(self):
        return sum((expense.amount for expense in self.expenses.all()
                    if expense.method == Expense.Method.CASH
                    and expense.status == Expense.Status.ACTIVE), Decimal("0"))

    @property
    def expected_cash(self):
        if self.status == self.Status.CLOSED and self.expected_amount is not None:
            return self.expected_amount
        return self.opening_amount + self.cash_sales_total - self.cash_expenses_total


class Sale(TenantScopedModel):
    """Commercial document; completing it charges payments and consumes stock."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Borrador"
        COMPLETED = "completed", "Completada"
        CANCELED = "canceled", "Anulada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    number = models.CharField(max_length=32, default=default_sale_number)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="sales")
    customer = models.ForeignKey(
        "customers.Customer", null=True, blank=True,
        on_delete=models.PROTECT, related_name="sales",
    )
    # Set when the sale charges a booking: it stays as a draft while only a deposit is paid.
    booking = models.ForeignKey(
        "bookings.Booking", null=True, blank=True,
        on_delete=models.PROTECT, related_name="sales",
    )
    warehouse = models.ForeignKey(
        "inventory.Warehouse", null=True, blank=True,
        on_delete=models.PROTECT, related_name="sales",
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    discount = models.DecimalField(max_digits=18, decimal_places=2, default=Decimal("0"))
    notes = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    canceled_at = models.DateTimeField(null=True, blank=True)
    canceled_reason = models.CharField(max_length=240, blank=True)
    created_by = models.ForeignKey(
        "identity.User", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="sales_created",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["company", "status", "created_at"]),
            models.Index(fields=["company", "branch", "completed_at"]),
            models.Index(fields=["company", "customer", "created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["company", "number"], name="unique_sale_number_per_company"),
            models.CheckConstraint(condition=Q(discount__gte=0), name="sale_discount_not_negative"),
            models.UniqueConstraint(
                fields=["booking"],
                condition=Q(booking__isnull=False) & ~Q(status="canceled"),
                name="unique_active_sale_per_booking",
            ),
        ]

    def __str__(self):
        return f"{self.number} · {self.branch}"

    @property
    def subtotal(self):
        return sum((line.line_total for line in self.lines.all()), Decimal("0"))

    @property
    def total(self):
        return self.subtotal - self.discount

    @property
    def paid_total(self):
        return sum(
            (payment.amount for payment in self.payments.all()
             if payment.status == PaymentRecord.Status.COMPLETED),
            Decimal("0"),
        )

    @property
    def balance(self):
        return self.total - self.paid_total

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


class CommissionRate(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    worker = models.ForeignKey(
        "workforce.WorkerProfile", on_delete=models.PROTECT, related_name="commission_rates",
    )
    service = models.ForeignKey(
        "catalog.Service", on_delete=models.PROTECT, related_name="commission_rates",
    )
    percentage = models.DecimalField(max_digits=5, decimal_places=2)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["company", "worker", "service"],
                name="unique_worker_service_commission_rate",
            ),
            models.CheckConstraint(
                condition=Q(percentage__gte=0, percentage__lte=100),
                name="commission_percentage_valid",
            ),
        ]


class BookingCommission(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    booking = models.OneToOneField(
        "bookings.Booking", on_delete=models.PROTECT, related_name="commission",
    )
    worker = models.ForeignKey(
        "workforce.WorkerProfile", on_delete=models.PROTECT, related_name="booking_commissions",
    )
    service = models.ForeignKey(
        "catalog.Service", on_delete=models.PROTECT, related_name="booking_commissions",
    )
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="booking_commissions")
    percentage = models.DecimalField(max_digits=5, decimal_places=2)
    base_amount = models.DecimalField(max_digits=14, decimal_places=2)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    accrued_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [
            models.Index(fields=["company", "branch", "accrued_at"]),
            models.Index(fields=["company", "worker", "accrued_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(percentage__gte=0, percentage__lte=100),
                name="booking_commission_percentage_valid",
            ),
            models.CheckConstraint(condition=Q(amount__gte=0), name="booking_commission_amount_nonnegative"),
        ]


class CommissionReversal(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    commission = models.ForeignKey(
        BookingCommission, on_delete=models.PROTECT, related_name="reversals",
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    reason = models.CharField(max_length=240)
    actor = models.ForeignKey(
        "identity.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="commission_reversals",
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["company", "created_at"])]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="commission_reversal_amount_positive"),
        ]


class SaleLine(TenantScopedModel):
    class Kind(models.TextChoices):
        PRODUCT = "product", "Producto"
        SERVICE = "service", "Servicio"
        PACKAGE = "package", "Plan de sesiones"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="lines")
    kind = models.CharField(max_length=8, choices=Kind.choices)
    product = models.ForeignKey(
        "inventory.Product", null=True, blank=True,
        on_delete=models.PROTECT, related_name="sale_lines",
    )
    variant = models.ForeignKey(
        "inventory.ProductVariant", null=True, blank=True,
        on_delete=models.PROTECT, related_name="sale_lines",
    )
    variant_name = models.CharField(max_length=160, blank=True)
    service = models.ForeignKey(
        "catalog.Service", null=True, blank=True,
        on_delete=models.PROTECT, related_name="sale_lines",
    )
    package = models.ForeignKey(
        "catalog.SessionPackage", null=True, blank=True,
        on_delete=models.PROTECT, related_name="sale_lines",
    )
    description = models.CharField(max_length=180)
    sku = models.CharField(max_length=64, blank=True)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    # Weighted-average cost captured on completion, used by margin reports.
    unit_cost = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))
    # Serial numbers traced to this line; empty for products without traceability.
    serials = models.JSONField(default=list, blank=True)
    # Explicit batch sold, when the operator picks one instead of FEFO.
    batch = models.ForeignKey(
        "inventory.StockBatch", null=True, blank=True,
        on_delete=models.PROTECT, related_name="sale_lines",
    )

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["company", "sale"])]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(kind="product", product__isnull=False, service__isnull=True,
                      package__isnull=True)
                    | Q(kind="service", product__isnull=True, service__isnull=False,
                        package__isnull=True)
                    | Q(kind="package", product__isnull=True, service__isnull=True,
                        package__isnull=False)
                ),
                name="sale_line_exactly_one_item",
            ),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="sale_line_quantity_positive"),
            models.CheckConstraint(condition=Q(unit_price__gte=0), name="sale_line_price_not_negative"),
            models.CheckConstraint(condition=Q(unit_cost__gte=0), name="sale_line_cost_not_negative"),
            models.UniqueConstraint(
                fields=["sale", "product"],
                condition=Q(product__isnull=False, variant__isnull=True),
                name="unique_product_without_variant_per_sale",
            ),
            models.UniqueConstraint(
                fields=["sale", "variant"], condition=Q(variant__isnull=False),
                name="unique_variant_per_sale",
            ),
            models.UniqueConstraint(
                fields=["sale", "service"], condition=Q(service__isnull=False),
                name="unique_service_per_sale",
            ),
            models.UniqueConstraint(
                fields=["sale", "package"], condition=Q(package__isnull=False),
                name="unique_package_per_sale",
            ),
        ]

    def __str__(self):
        return f"{self.description} x {self.quantity}"

    @property
    def line_total(self):
        return (self.quantity * self.unit_price).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP,
        )


class PaymentRecord(TenantScopedModel):
    class Method(models.TextChoices):
        CASH = "cash", "Efectivo"
        CARD = "card", "Tarjeta"
        TRANSFER = "transfer", "Transferencia"
        OTHER = "other", "Otro"

    class Status(models.TextChoices):
        COMPLETED = "completed", "Confirmado"
        REFUNDED = "refunded", "Reembolsado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sale = models.ForeignKey(Sale, on_delete=models.PROTECT, related_name="payments")
    cash_session = models.ForeignKey(
        CashSession, null=True, blank=True,
        on_delete=models.PROTECT, related_name="payments",
    )
    method = models.CharField(max_length=12, choices=Method.choices)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    reference = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.COMPLETED)
    refunded_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        "identity.User", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="payments_created",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["company", "sale"]),
            models.Index(fields=["company", "cash_session"]),
            models.Index(fields=["company", "method", "created_at"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="payment_amount_positive"),
        ]

    def __str__(self):
        return f"{self.get_method_display()} {self.amount} · {self.sale.number}"


class TipDelivery(TenantScopedModel):
    """Tips received by the business that were handed over to a worker."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    worker = models.ForeignKey(
        "workforce.WorkerProfile", on_delete=models.PROTECT, related_name="tip_deliveries",
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    delivered_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(
        "identity.User", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="tip_deliveries_created",
    )

    class Meta:
        ordering = ["-delivered_at"]
        indexes = [models.Index(fields=["company", "delivered_at"])]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="tip_delivery_amount_positive"),
        ]

    def __str__(self):
        return f"{self.amount} · {self.worker}"


class Tip(TenantScopedModel):
    """Money a customer leaves for the worker; it is neither a sale nor drawer cash."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Activa"
        CANCELED = "canceled", "Anulada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    booking = models.ForeignKey("bookings.Booking", on_delete=models.PROTECT, related_name="tips")
    # Copied from the booking, so a later change does not move the tip to someone else.
    worker = models.ForeignKey(
        "workforce.WorkerProfile", on_delete=models.PROTECT, related_name="tips",
    )
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="tips")
    method = models.CharField(max_length=12, choices=PaymentRecord.Method.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    received_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    canceled_at = models.DateTimeField(null=True, blank=True)
    # Cash is handed over on the spot, so it never belongs to a delivery.
    delivery = models.ForeignKey(
        TipDelivery, null=True, blank=True, on_delete=models.PROTECT, related_name="tips",
    )
    created_by = models.ForeignKey(
        "identity.User", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="tips_created",
    )

    class Meta:
        ordering = ["received_at"]
        indexes = [
            models.Index(fields=["company", "status", "received_at"]),
            models.Index(fields=["company", "booking"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="tip_amount_positive"),
        ]

    def __str__(self):
        return f"{self.amount} · {self.worker}"


class Expense(TenantScopedModel):
    class Method(models.TextChoices):
        CASH = "cash", "Efectivo"
        CARD = "card", "Tarjeta"
        TRANSFER = "transfer", "Transferencia"
        OTHER = "other", "Otro"

    class Status(models.TextChoices):
        ACTIVE = "active", "Activo"
        CANCELED = "canceled", "Anulado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    number = models.CharField(max_length=32, default=default_expense_number)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="expenses")
    cash_session = models.ForeignKey(
        CashSession, null=True, blank=True,
        on_delete=models.PROTECT, related_name="expenses",
    )
    category = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    method = models.CharField(max_length=12, choices=Method.choices)
    reference = models.CharField(max_length=120, blank=True)
    incurred_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    canceled_at = models.DateTimeField(null=True, blank=True)
    canceled_reason = models.CharField(max_length=240, blank=True)
    created_by = models.ForeignKey(
        "identity.User", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="expenses_created",
    )

    class Meta:
        ordering = ["-incurred_at"]
        indexes = [
            models.Index(fields=["company", "branch", "incurred_at"]),
            models.Index(fields=["company", "status", "incurred_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["company", "number"], name="unique_expense_number_per_company"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="expense_amount_positive"),
        ]

    def __str__(self):
        return f"{self.number} · {self.category} {self.amount}"


class CustomerPackageQuerySet(models.QuerySet):
    def with_usage(self):
        """Annotate ``used_count``: every linked booking counts unless it was canceled."""
        return self.annotate(used_count=Count(
            "bookings", filter=~Q(bookings__status="canceled"), distinct=True,
        ))

    def usable(self, *, customer, service, on_date):
        """Packages with free sessions for that service and day, the first to expire on top."""
        return (self.with_usage()
                .filter(customer=customer, status=CustomerPackage.Status.ACTIVE,
                        used_count__lt=F("session_count"),
                        pk__in=CustomerPackage.services.through.objects.filter(
                            service=service).values("customerpackage_id"))
                .filter(Q(expires_on__isnull=True) | Q(expires_on__gte=on_date))
                .order_by(F("expires_on").asc(nulls_last=True), "created_at"))


class CustomerPackage(TenantScopedModel):
    """Session plan bought by a customer, with its terms frozen at the time of the sale.

    The balance is never stored: it derives from the bookings linked to the package, so
    canceling a booking gives its session back without further bookkeeping.
    """

    class Status(models.TextChoices):
        ACTIVE = "active", "Activo"
        CANCELED = "canceled", "Anulado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.PROTECT, related_name="session_packages",
    )
    package = models.ForeignKey(
        "catalog.SessionPackage", on_delete=models.PROTECT, related_name="purchases",
    )
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="session_packages")
    sale_line = models.OneToOneField(
        SaleLine, on_delete=models.PROTECT, related_name="customer_package",
    )
    name = models.CharField(max_length=160)
    services = models.ManyToManyField("catalog.Service", related_name="customer_packages")
    session_count = models.PositiveSmallIntegerField()
    # What the customer paid for each session, after the sale discount; base of commissions.
    session_value = models.DecimalField(max_digits=14, decimal_places=2)
    # Last local day on which a session can take place; empty never expires.
    expires_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)

    objects = CustomerPackageQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["company", "customer", "status"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(session_count__gte=1), name="customer_package_has_sessions",
            ),
            models.CheckConstraint(
                condition=Q(session_value__gte=0), name="customer_package_value_not_negative",
            ),
        ]

    def __str__(self):
        return f"{self.name} · {self.customer}"

    @property
    def sessions_used(self):
        if hasattr(self, "used_count"):
            return self.used_count
        return self.bookings.exclude(status="canceled").count()

    @property
    def sessions_remaining(self):
        return max(self.session_count - self.sessions_used, 0)

    @property
    def expired(self):
        if self.expires_on is None:
            return False
        return timezone.localdate(timezone=ZoneInfo(self.branch.timezone)) > self.expires_on
