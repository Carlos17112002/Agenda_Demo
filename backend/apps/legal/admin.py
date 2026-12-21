from django.contrib import admin

from .models import (
    LegalAcceptance,
    LegalProfile,
    ServiceConsentAcceptance,
    ServiceConsentTemplate,
)


@admin.register(LegalProfile)
class LegalProfileAdmin(admin.ModelAdmin):
    list_display = ["legal_name", "tax_id", "contact_email", "updated_at"]


@admin.register(LegalAcceptance)
class LegalAcceptanceAdmin(admin.ModelAdmin):
    list_display = ["kind", "company", "user", "terms_version", "accepted_at"]
    list_filter = ["kind", "terms_version"]
    search_fields = ["company__name", "user__email"]
    readonly_fields = [
        "id", "kind", "company", "user", "booking", "terms_version",
        "privacy_version", "ip_address", "user_agent", "accepted_at",
    ]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ServiceConsentTemplate)
class ServiceConsentTemplateAdmin(admin.ModelAdmin):
    list_display = ["name", "company", "service", "version", "active", "updated_at"]
    list_filter = ["company", "active"]
    search_fields = ["name", "service__name"]


@admin.register(ServiceConsentAcceptance)
class ServiceConsentAcceptanceAdmin(admin.ModelAdmin):
    list_display = ["template", "company", "booking", "customer", "version", "accepted_at"]
    list_filter = ["company", "version"]
    search_fields = ["booking__public_code", "customer__first_name", "customer__last_name"]
    readonly_fields = [
        "id", "company", "template", "booking", "customer", "version",
        "content_snapshot", "accepted_at", "ip_address", "user_agent",
    ]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
