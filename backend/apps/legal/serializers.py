from rest_framework import serializers

from .models import LegalProfile


class SaasLegalProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = LegalProfile
        fields = ["legal_name", "tax_id", "address", "contact_email", "phone", "updated_at"]
        read_only_fields = ["updated_at"]

    def validate_legal_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Indica la razón social del responsable.")
        return value
