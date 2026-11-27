from django.contrib import admin

from .models import LegalAcceptance, LegalProfile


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
