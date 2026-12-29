import uuid

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.tenancy.models import Branch, TenantScopedModel


class Resource(TenantScopedModel):
    """Shared equipment or room of a branch; ``quantity`` units can be used at once."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="resources")
    name = models.CharField(max_length=120)
    # Zero means temporarily out of service: services that need it offer no slots.
    quantity = models.PositiveSmallIntegerField(default=1, validators=[MaxValueValidator(100)])
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["company", "active"])]
        constraints = [
            models.UniqueConstraint(fields=["branch", "name"], name="unique_resource_name_per_branch"),
        ]

    def __str__(self):
        return self.name


class Service(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    duration_minutes = models.PositiveSmallIntegerField(default=30, validators=[MinValueValidator(5), MaxValueValidator(480)])
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0,
                                validators=[MinValueValidator(0)])
    buffer_before_minutes = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(120)])
    buffer_after_minutes = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(120)])
    # Empty branch list means the service is available at every branch.
    branches = models.ManyToManyField(Branch, blank=True, related_name="services")
    # Each booking takes one unit of every active resource listed for its own branch.
    resources = models.ManyToManyField(Resource, blank=True, related_name="services")
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["company", "active"])]
        constraints = [
            models.UniqueConstraint(fields=["company", "name"], name="unique_service_name_per_company"),
        ]

    def __str__(self):
        return self.name


class SessionPackage(TenantScopedModel):
    """Prepaid bundle sold to customers: ``session_count`` bookings of the listed services."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    session_count = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(200)],
    )
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    # Empty means the sessions never expire.
    validity_days = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(1825)],
    )
    services = models.ManyToManyField(Service, related_name="session_packages")
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["company", "active"])]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "name"], name="unique_session_package_name_per_company",
            ),
            models.CheckConstraint(
                condition=models.Q(session_count__gte=1), name="session_package_has_sessions",
            ),
        ]

    def __str__(self):
        return self.name
