from apps.tenancy.api import TenantModelViewSet
from .models import Resource, Service, SessionPackage
from .serializers import ResourceSerializer, ServiceSerializer, SessionPackageSerializer


class ResourceViewSet(TenantModelViewSet):
    """Rooms and equipment of each branch that services can require."""

    branch_scope_fields = ("branch_id",)
    serializer_class = ResourceSerializer
    audit_name = "resource"
    soft_delete = True
    permission_map = {
        "list": "catalog.read", "retrieve": "catalog.read",
        "create": "catalog.write", "update": "catalog.write",
        "partial_update": "catalog.write", "destroy": "catalog.write",
    }
    search_fields = ["name"]
    ordering_fields = ["name", "quantity", "created_at"]

    def queryset_for_tenant(self, tenant):
        queryset = Resource.objects.filter(company=tenant).select_related("branch")
        active = self.request.query_params.get("active")
        if active in {"true", "false"}:
            queryset = queryset.filter(active=active == "true")
        branch = self.request.query_params.get("branch")
        if branch:
            queryset = queryset.filter(branch_id=branch)
        return queryset


class ServiceViewSet(TenantModelViewSet):
    serializer_class = ServiceSerializer
    audit_name = "service"
    soft_delete = True
    permission_map = {
        "list": "catalog.read", "retrieve": "catalog.read",
        "create": "catalog.write", "update": "catalog.write",
        "partial_update": "catalog.write", "destroy": "catalog.write",
    }
    search_fields = ["name", "description"]
    ordering_fields = ["name", "price", "duration_minutes", "created_at"]

    def queryset_for_tenant(self, tenant):
        queryset = Service.objects.filter(company=tenant).prefetch_related("branches", "resources")
        active = self.request.query_params.get("active")
        if active in {"true", "false"}:
            queryset = queryset.filter(active=active == "true")
        branch = self.request.query_params.get("branch")
        if branch:
            queryset = queryset.filter(branches__id=branch)
        return queryset.distinct()


class SessionPackageViewSet(TenantModelViewSet):
    """Plans of prepaid sessions on offer; editing one never changes those already sold."""

    serializer_class = SessionPackageSerializer
    audit_name = "session_package"
    soft_delete = True
    permission_map = {
        "list": "catalog.read", "retrieve": "catalog.read",
        "create": "catalog.write", "update": "catalog.write",
        "partial_update": "catalog.write", "destroy": "catalog.write",
    }
    search_fields = ["name", "description"]
    ordering_fields = ["name", "price", "session_count", "created_at"]

    def queryset_for_tenant(self, tenant):
        queryset = SessionPackage.objects.filter(company=tenant).prefetch_related("services")
        active = self.request.query_params.get("active")
        if active in {"true", "false"}:
            queryset = queryset.filter(active=active == "true")
        return queryset
