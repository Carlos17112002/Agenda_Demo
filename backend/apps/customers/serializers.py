from rest_framework import serializers

from apps.tenancy.serializers import TenantOwnedSerializer
from apps.workforce.models import WorkerProfile
from .models import Customer


class CustomerSerializer(TenantOwnedSerializer):
    display_name = serializers.SerializerMethodField()
    tags = serializers.ListField(
        child=serializers.CharField(max_length=40, trim_whitespace=True, allow_blank=True),
        required=False,
        allow_empty=True,
        max_length=20,
    )
    preferred_worker_name = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = ["id", "company", "first_name", "last_name", "display_name", "email",
                  "phone", "document_id", "birth_date", "address", "tags",
                  "preferred_worker", "preferred_worker_name", "notes",
                  "active", "created_at", "updated_at"]
        read_only_fields = ["id", "display_name", "preferred_worker_name", "created_at", "updated_at"]

    def get_display_name(self, obj):
        return str(obj)

    def get_preferred_worker_name(self, obj):
        return str(obj.preferred_worker) if obj.preferred_worker_id else ""

    def validate_preferred_worker(self, worker):
        request = self.context.get("request")
        tenant = getattr(request, "tenant", None) if request else None
        if worker and (tenant is None or worker.company_id != tenant.id):
            raise serializers.ValidationError("El trabajador debe pertenecer a la empresa activa.")
        return worker

    def validate_birth_date(self, birth_date):
        from django.utils import timezone
        if birth_date and birth_date > timezone.localdate():
            raise serializers.ValidationError("La fecha de nacimiento no puede estar en el futuro.")
        return birth_date

    def validate_tags(self, tags):
        normalized = []
        seen = set()
        for tag in tags:
            value = tag.strip()
            if not value:
                continue
            key = value.casefold()
            if key not in seen:
                seen.add(key)
                normalized.append(value)
        return normalized
