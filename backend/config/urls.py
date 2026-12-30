import os

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.static import serve
from django.http import JsonResponse
from django.db import DatabaseError, connection
from rest_framework.routers import DefaultRouter
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from apps.identity.member_views import MembershipViewSet
from apps.identity.views import (
    LoginView, LogoutView, MeView, PasswordChangeView, PasswordResetConfirmView,
    PasswordResetRequestView, SessionRefreshView,
)

from apps.bookings.public import (
    PublicAvailabilityView, PublicBookingCancelView, PublicBookingConfirmView, PublicBookingConsentView,
    PublicBookingCreateView, PublicBookingDetailView, PublicBookingReceiptView,
    PublicBookingRescheduleView, PublicBookingSurveyView,
    PublicCompanyView,
)
from apps.bookings.public_page import PublicBookingPageView
from apps.billing.views import (
    BillingAddonViewSet, BillingPaymentMethodViewSet, BillingReconcileView,
    BillingSnapshotView, FakeAddonCheckoutView, FakeCheckoutView, InvoicePDFView,
    MercadoPagoWebhookView,
    PublicPlanViewSet, SaasCompanyViewSet, SaasInvoiceViewSet, SaasPaymentViewSet,
    SaasPlanViewSet, SaasSubscriptionViewSet, SaasSummaryView, SubscriptionInvoiceViewSet,
    SubscriptionPaymentViewSet, SubscriptionViewSet,
)
from apps.bookings.views import BookingViewSet
from apps.catalog.views import ResourceViewSet, ServiceViewSet, SessionPackageViewSet
from apps.customers.views import CustomerViewSet
from apps.notifications.views import SendBookingRemindersView
from apps.legal.views import (
    LegalAcceptView, PublicLegalView, SaasLegalView,
    ServiceConsentAcceptanceViewSet, ServiceConsentTemplateViewSet,
)
from apps.inventory.views import (
    CategoryViewSet, DocumentViewSet, InventoryMovementViewSet, ProductViewSet,
    PurchaseOrderViewSet, ServiceRecipeItemViewSet, StockBalanceViewSet, StockBatchViewSet, StockSerialViewSet,
    StocktakeViewSet, SupplierViewSet, TransferViewSet, WarehouseViewSet,
)
from apps.reports.views import (
    CashSummaryView, ReportExportView, SalesSummaryView, TipDeliveryUndoView,
    TipDeliveryView, TipsSummaryView,
)
from apps.mobile.views import (
    MobileBootstrapView, MobileDeviceDetailView, MobileDeviceView,
    MobileNotificationReadAllView, MobileNotificationReadView,
    MobileNotificationView, MobileOperationView, MobileSyncView,
)
from apps.sales.views import (
    CustomerPackageViewSet,
    BookingCommissionViewSet, CashSessionViewSet, CommissionRateViewSet,
    ExpenseViewSet, PaymentRecordViewSet, SaleViewSet,
)
from apps.tenancy.views import (
    BranchViewSet, CompanyBrandingView, CompanyLogoView, CompanyRegistrationView,
    MyCompaniesView, PermissionGrantViewSet, ResendVerificationView,
    TenantContextViewSet, VerifyEmailView,
)
from apps.tenancy.import_views import TenantDataImportView
from apps.workforce.views import (
    BlockedSlotViewSet, BranchClosureViewSet, BreakViewSet, TimeOffViewSet,
    WorkerProfileViewSet, WorkingHoursViewSet,
)

router = DefaultRouter()
router.register("tenant-contexts", TenantContextViewSet, basename="tenant-context")
router.register("companies/mine", MyCompaniesView, basename="my-companies")
router.register("branches", BranchViewSet, basename="branch")
router.register("members", MembershipViewSet, basename="member")
router.register("permission-grants", PermissionGrantViewSet, basename="permission-grant")
router.register("service-consent-templates", ServiceConsentTemplateViewSet, basename="service-consent-template")
router.register("service-consent-acceptances", ServiceConsentAcceptanceViewSet, basename="service-consent-acceptance")
router.register("customers", CustomerViewSet, basename="customer")
router.register("services", ServiceViewSet, basename="service")
router.register("resources", ResourceViewSet, basename="resource")
router.register("session-packages", SessionPackageViewSet, basename="session-package")
router.register("workers", WorkerProfileViewSet, basename="worker")
router.register("working-hours", WorkingHoursViewSet, basename="working-hours")
router.register("time-off", TimeOffViewSet, basename="time-off")
router.register("breaks", BreakViewSet, basename="break")
router.register("blocked-slots", BlockedSlotViewSet, basename="blocked-slot")
router.register("branch-closures", BranchClosureViewSet, basename="branch-closure")
router.register("bookings", BookingViewSet, basename="booking")
router.register("purchases", PurchaseOrderViewSet, basename="purchase-order")
router.register("sales", SaleViewSet, basename="sale")
router.register("customer-packages", CustomerPackageViewSet, basename="customer-package")
router.register("cash-sessions", CashSessionViewSet, basename="cash-session")
router.register("expenses", ExpenseViewSet, basename="expense")
router.register("payments", PaymentRecordViewSet, basename="payment")
router.register("commission-rates", CommissionRateViewSet, basename="commission-rate")
router.register("commissions", BookingCommissionViewSet, basename="booking-commission")
router.register("plans", PublicPlanViewSet, basename="public-plan")
router.register("subscription", SubscriptionViewSet, basename="subscription")
router.register("subscription/payments", SubscriptionPaymentViewSet, basename="subscription-payment")
router.register("subscription/invoices", SubscriptionInvoiceViewSet, basename="subscription-invoice")
router.register("billing/payment-method", BillingPaymentMethodViewSet,
                basename="billing-payment-method")
router.register("billing/add-ons", BillingAddonViewSet, basename="billing-add-on")

saas_router = DefaultRouter()
saas_router.register("plans", SaasPlanViewSet, basename="saas-plan")
saas_router.register("subscriptions", SaasSubscriptionViewSet, basename="saas-subscription")
saas_router.register("payments", SaasPaymentViewSet, basename="saas-payment")
saas_router.register("invoices", SaasInvoiceViewSet, basename="saas-invoice")
saas_router.register("companies", SaasCompanyViewSet, basename="saas-company")

inventory_router = DefaultRouter()
inventory_router.register("categories", CategoryViewSet, basename="inventory-category")
inventory_router.register("products", ProductViewSet, basename="inventory-product")
inventory_router.register("warehouses", WarehouseViewSet, basename="inventory-warehouse")
inventory_router.register("service-recipes", ServiceRecipeItemViewSet, basename="inventory-service-recipe")
inventory_router.register("suppliers", SupplierViewSet, basename="inventory-supplier")
inventory_router.register("stock", StockBalanceViewSet, basename="inventory-stock")
inventory_router.register("movements", InventoryMovementViewSet, basename="inventory-movement")
inventory_router.register("transfers", TransferViewSet, basename="inventory-transfer")
inventory_router.register("stocktakes", StocktakeViewSet, basename="inventory-stocktake")
inventory_router.register("documents", DocumentViewSet, basename="inventory-document")
inventory_router.register("batches", StockBatchViewSet, basename="inventory-batch")
inventory_router.register("serials", StockSerialViewSet, basename="inventory-serial")

def health_check(request):
    db_ok = True
    try:
        connection.ensure_connection()
    except DatabaseError:
        db_ok = False
    email_delivery = (
        "disabled" if settings.EMAIL_DELIVERY_DISABLED
        else "development"
        if settings.EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend"
        else "configured"
    )
    if not db_ok:
        overall_status = "error"
    elif email_delivery == "disabled":
        overall_status = "degraded"
    else:
        overall_status = "ok"
    return JsonResponse(
        {"status": overall_status, "database": db_ok, "email_delivery": email_delivery},
        status=200 if db_ok else 503,
    )


urlpatterns = [
    path(f"{settings.ADMIN_PATH}/", admin.site.urls),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/v1/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("health/", health_check, name="health-check"),
    path("api/v1/auth/token/", LoginView.as_view(), name="token_obtain_pair"),
    path("api/v1/auth/token/refresh/", SessionRefreshView.as_view(), name="token_refresh"),
    path("api/v1/auth/logout/", LogoutView.as_view(), name="logout"),
    path("api/v1/auth/me/", MeView.as_view(), name="me"),
    path("api/v1/auth/password-reset/", PasswordResetRequestView.as_view(), name="password-reset"),
    path("api/v1/auth/password-reset/confirm/", PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    path("api/v1/auth/password/change/", PasswordChangeView.as_view(), name="password-change"),
    path("api/v1/auth/register-company/", CompanyRegistrationView.as_view({"post": "create"}), name="register-company"),
    path("api/v1/auth/verify-email/", VerifyEmailView.as_view(), name="verify-email"),
    path("api/v1/auth/resend-verification/", ResendVerificationView.as_view(), name="resend-verification"),
    path("api/v1/company/branding/", CompanyBrandingView.as_view(), name="company-branding"),
    path("api/v1/company/branding/logo/", CompanyLogoView.as_view(), name="company-branding-logo"),
    path("api/v1/imports/<str:resource>/", TenantDataImportView.as_view(), name="tenant-data-import"),
    path("api/v1/public/legal/", PublicLegalView.as_view(), name="public-legal"),
    path("api/v1/legal/accept/", LegalAcceptView.as_view(), name="legal-accept"),
    path("api/v1/public/<slug:slug>/", PublicCompanyView.as_view(), name="public-company"),
    path("api/v1/public/<slug:slug>/availability/", PublicAvailabilityView.as_view(), name="public-availability"),
    path("api/v1/public/<slug:slug>/bookings/", PublicBookingCreateView.as_view(), name="public-booking-create"),
    path("api/v1/public/surveys/<uuid:token>/", PublicBookingSurveyView.as_view(), name="public-booking-survey"),
    path("api/v1/public/<slug:slug>/bookings/<str:code>/", PublicBookingDetailView.as_view(), name="public-booking-detail"),
    path("api/v1/public/<slug:slug>/bookings/<str:code>/consents/", PublicBookingConsentView.as_view(), name="public-booking-consents"),
    path(
        "api/v1/public/<slug:slug>/bookings/<str:code>/receipt/",
        PublicBookingReceiptView.as_view(), name="public-booking-receipt",
    ),
    path(
        "api/v1/public/<slug:slug>/bookings/<str:code>/confirm/",
        PublicBookingConfirmView.as_view(), name="public-booking-confirm",
    ),
    path("api/v1/public/<slug:slug>/bookings/<str:code>/cancel/", PublicBookingCancelView.as_view(), name="public-booking-cancel"),
    path(
        "api/v1/public/<slug:slug>/bookings/<str:code>/reschedule/",
        PublicBookingRescheduleView.as_view(), name="public-booking-reschedule",
    ),
    path("b/<slug:slug>/", PublicBookingPageView.as_view(), name="public-booking-page"),
    path(
        "b/<slug:slug>/reserva/<str:code>/",
        PublicBookingPageView.as_view(), name="public-booking-page-reservation",
    ),
    path("api/v1/inventory/", include(inventory_router.urls)),
    path("api/v1/reports/sales-summary/", SalesSummaryView.as_view(), name="sales-summary"),
    path("api/v1/reports/cash-summary/", CashSummaryView.as_view(), name="cash-summary"),
    path("api/v1/reports/tips-summary/", TipsSummaryView.as_view(), name="tips-summary"),
    path("api/v1/tips/deliveries/", TipDeliveryView.as_view(), name="tip-deliveries"),
    path(
        "api/v1/tips/deliveries/<uuid:delivery_id>/undo/",
        TipDeliveryUndoView.as_view(), name="tip-delivery-undo",
    ),
    path("api/v1/reports/export/", ReportExportView.as_view(), name="reports-export"),
    path("api/v1/saas/summary/", SaasSummaryView.as_view(), name="saas-summary"),
    path("api/v1/saas/legal/", SaasLegalView.as_view(), name="saas-legal"),
    path("api/v1/saas/", include(saas_router.urls)),
    path("api/v1/mobile/bootstrap/", MobileBootstrapView.as_view(), name="mobile-bootstrap"),
    path("api/v1/mobile/sync/<str:resource>/", MobileSyncView.as_view(), name="mobile-sync"),
    path("api/v1/mobile/operations/", MobileOperationView.as_view(), name="mobile-operations"),
    path("api/v1/mobile/devices/", MobileDeviceView.as_view(), name="mobile-devices"),
    path(
        "api/v1/mobile/devices/<str:installation_id>/",
        MobileDeviceDetailView.as_view(), name="mobile-device-detail",
    ),
    path(
        "api/v1/mobile/notifications/",
        MobileNotificationView.as_view(), name="mobile-notifications",
    ),
    path(
        "api/v1/mobile/notifications/read-all/",
        MobileNotificationReadAllView.as_view(), name="mobile-notifications-read-all",
    ),
    path(
        "api/v1/mobile/notifications/<uuid:pk>/read/",
        MobileNotificationReadView.as_view(), name="mobile-notification-read",
    ),
    path("api/v1/billing/payment-method/", BillingSnapshotView.as_view(),
         name="billing-payment-method-snapshot"),
    path("api/v1/billing/fake/checkout/<str:reference>/",
         FakeCheckoutView.as_view(), name="billing-fake-checkout"),
    path("api/v1/billing/fake/addon-checkout/<str:reference>/",
         FakeAddonCheckoutView.as_view(), name="billing-fake-addon-checkout"),
    path("api/v1/billing/mercadopago/webhook/", MercadoPagoWebhookView.as_view(),
         name="mercadopago-webhook"),
    path("api/v1/notifications/send-reminders/", SendBookingRemindersView.as_view(),
         name="send-booking-reminders"),
    path("api/v1/billing/reconcile/", BillingReconcileView.as_view(),
         name="billing-reconcile"),
    path("api/v1/subscription/invoices/<uuid:pk>/pdf/",
         InvoicePDFView.as_view(), name="subscription-invoice-pdf"),
    path("api/v1/saas/invoices/<uuid:pk>/pdf/",
         InvoicePDFView.as_view(), name="saas-invoice-pdf"),
    path("api/v1/", include(router.urls)),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif os.getenv("AGENDA_SERVE_MEDIA") == "true":
    urlpatterns += [path("media/<path:path>", serve, {"document_root": settings.MEDIA_ROOT})]
