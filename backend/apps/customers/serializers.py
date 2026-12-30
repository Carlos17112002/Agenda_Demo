from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from apps.tenancy.serializers import TenantOwnedSerializer

from .birthdays import next_birthday
from .models import Customer, CustomerMedicalRecord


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


class WinBackCustomerSerializer(serializers.ModelSerializer):
    display_name = serializers.CharField(source="__str__", read_only=True)
    last_booking_at = serializers.DateTimeField(read_only=True)
    last_service_name = serializers.CharField(read_only=True)

    class Meta:
        model = Customer
        fields = ["id", "first_name", "display_name", "phone", "last_booking_at",
                  "last_service_name", "win_back_contacted_at"]
        read_only_fields = fields


class BirthdayCustomerSerializer(serializers.ModelSerializer):
    """Day of the next birthday, without the year of birth or the age."""

    display_name = serializers.CharField(source="__str__", read_only=True)
    birthday = serializers.SerializerMethodField()
    greeted_at = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = ["id", "first_name", "display_name", "phone", "birthday", "greeted_at"]
        read_only_fields = fields

    def get_birthday(self, obj):
        return next_birthday(obj.birth_date, self.context["today"]).isoformat()

    def get_greeted_at(self, obj):
        # Greetings of previous years do not matter any more.
        greeted = obj.birthday_greeted_at
        recent = self.context["today"] - timedelta(days=180)
        return greeted if greeted and timezone.localdate(greeted) >= recent else None


class FrequentCustomerSerializer(serializers.ModelSerializer):
    display_name = serializers.CharField(source="__str__", read_only=True)
    visits = serializers.IntegerField(read_only=True)
    last_booking_at = serializers.DateTimeField(read_only=True)
    last_service_name = serializers.CharField(read_only=True)

    class Meta:
        model = Customer
        fields = ["id", "display_name", "phone", "visits", "last_booking_at", "last_service_name"]
        read_only_fields = fields


class CustomerMedicalRecordSerializer(serializers.ModelSerializer):
    consented = serializers.BooleanField(read_only=True)
    consent_given = serializers.BooleanField(write_only=True, required=True)

    class Meta:
        model = CustomerMedicalRecord
        fields = [
            "id", "allergies", "relevant_history", "notes", "consented",
            "consent_version", "consented_at", "consent_given", "updated_at",
        ]
        read_only_fields = ["id", "consented", "consent_version", "consented_at", "updated_at"]

    def validate(self, attrs):
        consent_given = attrs.get("consent_given", bool(self.instance and self.instance.consented))
        if not consent_given and not self.instance:
            raise serializers.ValidationError({
                "consent_given": "Registra el consentimiento del cliente antes de crear su ficha."
            })
        return attrs

    def create(self, validated_data):
        validated_data.pop("consent_given")
        return super().create(validated_data)

    def update(self, instance, validated_data):
        consent_given = validated_data.pop("consent_given", True)
        if not consent_given:
            instance.allergies = ""
            instance.relevant_history = ""
            instance.notes = ""
            instance.consent_version = ""
            instance.consented_at = None
            instance.consented_by = None
        else:
            for field, value in validated_data.items():
                setattr(instance, field, value)
        instance.save()
        return instance
