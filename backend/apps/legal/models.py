import uuid

from django.conf import settings
from django.db import models


class LegalProfile(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    legal_name = models.CharField(max_length=180, default="AGENDA")
    tax_id = models.CharField(max_length=20, blank=True)
    address = models.CharField(max_length=240, blank=True)
    contact_email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Datos legales del responsable"
        verbose_name_plural = "Datos legales del responsable"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class LegalAcceptance(models.Model):
    class Kind(models.TextChoices):
        SELF_SIGNUP = "self_signup", "Alta autoservicio"
        SAAS_PROVISIONING = "saas_provisioning", "Alta desde consola SaaS"
        PUBLIC_BOOKING = "public_booking", "Reserva pública"
        APP_FIRST_LOGIN = "app_first_login", "Primer ingreso en app"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=32, choices=Kind.choices)
    company = models.ForeignKey(
        "tenancy.Company", on_delete=models.PROTECT, related_name="legal_acceptances",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="legal_acceptances",
    )
    booking = models.ForeignKey(
        "bookings.Booking", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="legal_acceptances",
    )
    terms_version = models.CharField(max_length=16)
    privacy_version = models.CharField(max_length=16)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=240, blank=True)
    accepted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-accepted_at"]
        indexes = [
            models.Index(fields=["company", "kind"]),
            models.Index(fields=["user", "kind"]),
        ]
