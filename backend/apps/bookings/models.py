import secrets
import uuid

from django.db import models
from django.db.models import F, Q

from apps.tenancy.models import Branch, TenantScopedModel

PUBLIC_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_public_code():
    return "".join(secrets.choice(PUBLIC_CODE_ALPHABET) for _ in range(10))


class BookingSeries(TenantScopedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Activa"
        CANCELED = "canceled", "Cancelada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="booking_series")
    customer = models.ForeignKey("customers.Customer", on_delete=models.PROTECT, related_name="booking_series")
    service = models.ForeignKey("catalog.Service", on_delete=models.PROTECT, related_name="booking_series")
    worker = models.ForeignKey("workforce.WorkerProfile", on_delete=models.PROTECT, related_name="booking_series")
    start_at = models.DateTimeField()
    interval_weeks = models.PositiveSmallIntegerField(default=1)
    occurrence_count = models.PositiveSmallIntegerField()
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    created_by = models.ForeignKey(
        "identity.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="booking_series_created",
    )

    class Meta:
        ordering = ["-start_at"]
        indexes = [models.Index(fields=["company", "branch", "start_at"])]
        constraints = [
            models.CheckConstraint(condition=Q(interval_weeks__gte=1, interval_weeks__lte=4),
                                   name="booking_series_interval_weeks_valid"),
            models.CheckConstraint(condition=Q(occurrence_count__gte=2, occurrence_count__lte=13),
                                   name="booking_series_occurrences_valid"),
        ]


class Booking(TenantScopedModel):
    """Appointment with immutable service snapshots and reserved buffer blocks."""

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Agendada"
        CONFIRMED = "confirmed", "Confirmada"
        COMPLETED = "completed", "Completada"
        CANCELED = "canceled", "Cancelada"
        NO_SHOW = "no_show", "No asistió"

    class Source(models.TextChoices):
        STAFF = "staff", "Equipo"
        PUBLIC = "public", "Portal público"

    ACTIVE_STATUSES = (Status.SCHEDULED, Status.CONFIRMED)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="bookings")
    customer = models.ForeignKey("customers.Customer", on_delete=models.PROTECT, related_name="bookings")
    service = models.ForeignKey("catalog.Service", on_delete=models.PROTECT, related_name="bookings")
    worker = models.ForeignKey("workforce.WorkerProfile", on_delete=models.PROTECT, related_name="bookings")
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    # Buffers reserve the worker's time without changing the customer-facing range.
    block_start = models.DateTimeField()
    block_end = models.DateTimeField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SCHEDULED)
    source = models.CharField(max_length=12, choices=Source.choices, default=Source.STAFF)
    notes = models.TextField(blank=True)
    public_code = models.CharField(max_length=16, unique=True, default=generate_public_code, editable=False)
    canceled_at = models.DateTimeField(null=True, blank=True)
    canceled_reason = models.CharField(max_length=240, blank=True)
    created_by = models.ForeignKey(
        "identity.User", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="bookings_created",
    )
    recurrence_series = models.ForeignKey(
        BookingSeries, null=True, blank=True, on_delete=models.PROTECT,
        related_name="occurrences",
    )
    recurrence_index = models.PositiveSmallIntegerField(null=True, blank=True)
    # Prepaid plan that covers this booking; it takes one session unless it is canceled.
    customer_package = models.ForeignKey(
        "sales.CustomerPackage", null=True, blank=True, on_delete=models.PROTECT,
        related_name="bookings",
    )

    service_name = models.CharField(max_length=160)
    duration_minutes = models.PositiveSmallIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    buffer_before_minutes = models.PositiveSmallIntegerField(default=0)
    buffer_after_minutes = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["start_at"]
        indexes = [
            models.Index(fields=["company", "branch", "start_at"]),
            models.Index(fields=["company", "worker", "start_at"]),
            models.Index(fields=["company", "customer", "start_at"]),
            models.Index(fields=["company", "status"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(end_at__gt=F("start_at")), name="booking_end_after_start"),
            models.CheckConstraint(condition=Q(block_start__lte=F("start_at")), name="booking_block_starts_before_service"),
            models.CheckConstraint(condition=Q(block_end__gte=F("end_at")), name="booking_block_ends_after_service"),
            models.CheckConstraint(
                condition=(Q(recurrence_series__isnull=True, recurrence_index__isnull=True)
                           | Q(recurrence_series__isnull=False, recurrence_index__gte=1)),
                name="booking_recurrence_fields_consistent",
            ),
        ]
        constraints += [models.UniqueConstraint(
            fields=["recurrence_series", "recurrence_index"],
            name="unique_booking_recurrence_index",
        )]

    def __str__(self):
        return f"{self.public_code} {self.service_name} {self.start_at:%Y-%m-%d %H:%M}"


class BookingSurvey(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    booking = models.OneToOneField(
        Booking, on_delete=models.CASCADE, related_name="survey",
    )
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    expires_at = models.DateTimeField()
    rating = models.PositiveSmallIntegerField(null=True, blank=True)
    comment = models.CharField(max_length=1000, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["company", "submitted_at"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(rating__isnull=True) | Q(rating__gte=1, rating__lte=5),
                name="booking_survey_rating_valid",
            ),
        ]
