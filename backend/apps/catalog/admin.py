from django.contrib import admin

from apps.tenancy.admin import TenantScopedAdmin
from .models import Resource, Service, SessionPackage


@admin.register(Service)
class ServiceAdmin(TenantScopedAdmin):
    list_display = ("name", "company", "duration_minutes", "price", "active")
    list_filter = ("active", "company")
    search_fields = ("name", "description")
    readonly_fields = ("id", "created_at", "updated_at")
    filter_horizontal = ("branches", "resources")


@admin.register(Resource)
class ResourceAdmin(TenantScopedAdmin):
    list_display = ("name", "company", "branch", "quantity", "active")
    list_filter = ("active", "company", "branch")
    search_fields = ("name",)
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(SessionPackage)
class SessionPackageAdmin(TenantScopedAdmin):
    list_display = ("name", "company", "session_count", "price", "validity_days", "active")
    list_filter = ("active", "company")
    search_fields = ("name", "description")
    readonly_fields = ("id", "created_at", "updated_at")
    filter_horizontal = ("services",)
