import uuid

from django.db import models

from apps.tenancy.models import TenantScopedModel


class Customer(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    first_name = models.CharField(max_length=120)
    last_name = models.CharField(max_length=120, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)
    document_id = models.CharField(max_length=32, blank=True)
    birth_date = models.DateField(null=True, blank=True)
    address = models.CharField(max_length=240, blank=True)
    tags = models.JSONField(default=list, blank=True)
    preferred_worker = models.ForeignKey(
        "workforce.WorkerProfile", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="preferred_customers",
    )
    notes = models.TextField(blank=True)
    active = models.BooleanField(default=True)
    # Last time the team opened a "come back" message; avoids writing twice.
    win_back_contacted_at = models.DateTimeField(null=True, blank=True)
    # Last time the team opened a birthday greeting.
    birthday_greeted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        indexes = [
            models.Index(fields=["company", "active"]),
            models.Index(fields=["company", "last_name"]),
        ]

    def __str__(self):
        return f"{self.first_name} {self.last_name}".strip()


class CustomerMedicalRecord(TenantScopedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.OneToOneField(
        Customer, on_delete=models.CASCADE, related_name="medical_record",
    )
    allergies = models.TextField(blank=True)
    relevant_history = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    consent_version = models.CharField(max_length=16, blank=True)
    consented_at = models.DateTimeField(null=True, blank=True)
    consented_by = models.ForeignKey(
        "identity.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="medical_consents_recorded",
    )
    updated_by = models.ForeignKey(
        "identity.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="medical_records_updated",
    )

    class Meta:
        indexes = [models.Index(fields=["company", "updated_at"])]

    @property
    def consented(self):
        return self.consented_at is not None
