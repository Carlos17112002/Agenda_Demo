from rest_framework import serializers

from apps.tenancy.models import Branch
from apps.tenancy.serializers import TenantOwnedSerializer, request_tenant
from .models import Resource, Service


class ResourceSerializer(TenantOwnedSerializer):
    branch_name = serializers.CharField(source="branch.name", read_only=True)

    class Meta:
        model = Resource
        fields = ["id", "company", "branch", "branch_name", "name", "quantity", "active",
                  "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]
        validators = []  # duplicates are reported on ``name`` below

    def validate_branch(self, branch):
        tenant = request_tenant(self.context["request"])
        if tenant is None or branch.company_id != tenant.id:
            raise serializers.ValidationError("La sucursal debe pertenecer a la empresa activa.")
        return branch

    def validate(self, attrs):
        attrs = super().validate(attrs)
        branch = attrs.get("branch", getattr(self.instance, "branch", None))
        name = attrs.get("name", getattr(self.instance, "name", ""))
        duplicates = Resource.objects.filter(branch=branch, name__iexact=name)
        if self.instance:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError(
                {"name": "Ya existe un recurso con ese nombre en la sucursal."}
            )
        return attrs


class ServiceSerializer(TenantOwnedSerializer):
    branches = serializers.PrimaryKeyRelatedField(queryset=Branch.objects.all(), many=True, required=False)
    resources = serializers.PrimaryKeyRelatedField(queryset=Resource.objects.all(), many=True, required=False)

    class Meta:
        model = Service
        fields = ["id", "company", "name", "description", "duration_minutes", "price",
                  "buffer_before_minutes", "buffer_after_minutes", "branches", "resources", "active",
                  "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_branches(self, branches):
        tenant = request_tenant(self.context["request"])
        if tenant is None:
            raise serializers.ValidationError("Selecciona una empresa.")
        if any(branch.company_id != tenant.id for branch in branches):
            raise serializers.ValidationError("Todas las sucursales deben pertenecer a la empresa activa.")
        return branches

    def validate_resources(self, resources):
        tenant = request_tenant(self.context["request"])
        if tenant is None or any(resource.company_id != tenant.id for resource in resources):
            raise serializers.ValidationError("Todos los recursos deben pertenecer a la empresa activa.")
        return resources
