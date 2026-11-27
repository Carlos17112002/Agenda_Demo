# Rediseño público y marco legal — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rediseñar login y `/precios`, agregar consentimiento de datos, centro de cookies, políticas legales públicas y consola SaaS de datos legales, y blindar el frontend contra secretos.

**Architecture:** Nueva app Django `apps.legal` (perfil legal singleton + aceptaciones auditables) expone un payload público, una consola SaaS editable y un endpoint de aceptación autenticado; los flujos existentes (registro, alta SaaS, reserva pública) exigen `consent` y registran `LegalAcceptance` en la misma transacción. En web, un `ConsentProvider` con almacenamiento `localStorage` gobierna banner, preferencias y el tema opcional; las páginas legales se alimentan del payload público. Login y precios se rehacen con un panel de marca oscuro compartido. La app Flutter bloquea el primer ingreso hasta aceptar y gana una pantalla de privacidad.

**Tech Stack:** Django 6 + DRF + SQLite, React 18 + Vite 6 + TypeScript + TanStack Query + zod + Tailwind (tokens CSS), Flutter (provider, http, flutter_secure_storage), Vitest/MSW, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-27-rediseno-publico-legal-design.md` (aprobado por Carlos el 2026-11-27)

## Global Constraints

- Sin commits ni push sin autorización explícita de Carlos. Cada tarea termina con checkpoint de reporte, no con commit.
- Ejecutar inline sobre `master`; no crear worktree ni rama salvo que Carlos lo pida.
- Aislamiento multiempresa: toda lectura/escritura de `LegalAcceptance` se deriva del tenant autenticado (`request.tenant`); nunca se acepta `company` del cliente.
- Nunca exponer secretos en frontend: `SECRET_KEY`, `DATABASE_URL`, `MERCADOPAGO_ACCESS_TOKEN`, `MERCADOPAGO_PUBLIC_KEY`, `MERCADOPAGO_WEBHOOK_SECRET`, `BILLING_RECONCILE_TOKEN`, credenciales SMTP. Solo son públicas `VITE_API_BASE_URL` y `VITE_MOBILE_APK_URL`.
- Datos de tarjeta: solo marca, últimos 4 y correo del pagador. Prohibido almacenar PAN/CVV.
- Mercado Pago: tokens solo server-side; webhook con HMAC obligatorio (no tocar esa lógica).
- Nunca registrar `key.properties` ni el keystore release; el release GitHub v1.0.0 y el APK siguen sin autorización.
- UI y copy en español de Chile. Web con tema claro por defecto y soporte oscuro mediante `[data-theme='dark']`; no usar variantes `dark:` (Tailwind no tiene `darkMode: 'class'`).
- Versiones legales fijas: términos `1.0`, privacidad `1.0`, cookies `1.0`, vigencia `2026-11-27`.
- Backend tests: `cd backend && DJANGO_TESTING=true python manage.py test ...`. Migraciones: `python manage.py makemigrations --check --dry-run` **sin** `DJANGO_TESTING`.
- Web verificación: `cd web && npm test`, `npm run lint`, `npm run build`.
- Flutter verificación: `cd mobile && flutter analyze`, `flutter test`.
- Todo campo legal vacío se oculta en UI; si faltan `tax_id` o `contact_email`, mostrar “Información de contacto pendiente”.

---

## File Structure

### Backend — nueva app `backend/apps/legal/`
- `__init__.py`, `apps.py`, `models.py` — `LegalProfile` (singleton pk=1) y `LegalAcceptance`.
- `versions.py` — constantes de versión y vigencia.
- `services.py` — payload público, links, registrar/consultar aceptación.
- `serializers.py` — perfil editable SaaS.
- `views.py` — público, consola SaaS y aceptación autenticada.
- `admin.py` — lectura de aceptaciones, edición de perfil.
- `migrations/0001_initial.py` — generada.
- `tests/` — `test_models.py`, `test_public_endpoint.py`, `test_saas_endpoint.py`, `test_consent_flows.py`, `test_payload_guard.py`.

### Backend — archivos existentes
- `backend/config/settings.py` — `INSTALLED_APPS += "apps.legal"`.
- `backend/config/urls.py` — rutas literales **antes** de `public/<slug>/` y antes del include `saas/`.
- `backend/apps/tenancy/serializers.py` — consentimiento en alta autoservicio y alta SaaS.
- `backend/apps/bookings/serializers.py` y `public.py` — consentimiento y aceptación en reserva pública.
- `backend/apps/bookings/public_page.py` — `web_base_url` en contexto.
- `backend/apps/mobile/views.py` — bloque `legal` en bootstrap.
- Tests existentes que envían esos payloads (agregar `consent: True`).

### Web — nuevos
- `web/src/api/types.ts` (modificado) y `web/src/api/publicAccounts.ts`, `saas.ts`, `queryKeys.ts` (modificados).
- `web/src/consent/consentStore.ts`, `ConsentProvider.tsx`, `CookieBanner.tsx`, `CookiePreferencesDialog.tsx`, tests.
- `web/src/features/legal/LegalLayout.tsx`, `LegalDocumentPage.tsx`, `legalContent.ts`, tests.
- `web/src/features/public/PublicHeader.tsx`, `PublicFooter.tsx`, `LoginBrandPanel.tsx`.
- `web/src/features/saas/SaasLegalPage.tsx`.

### Web — modificados
- `web/src/app/providers.tsx` (ConsentProvider), `router.tsx`, `AppLayout.tsx` (pie legal), `components/ui/Dialog.tsx` (`widthClass`), `features/auth/LoginPage.tsx`, `features/public/PublicPricingPage.tsx`, `features/public/SignupDialog.tsx`, `features/saas/SaasAdminLayout.tsx`, `features/saas/SaasCompanyFormDialog.tsx`, `styles.css`, `theme/ThemeProvider.tsx`.

### Reserva pública
- `backend/templates/public/booking.html`, `backend/static/public/booking.js`, `backend/static/public/booking.css`.

### Flutter
- `mobile/lib/data/models.dart` (legal), `state/app_state.dart` (`acceptLegal`), `screens/legal_consent_screen.dart`, `screens/privacy_screen.dart`, `screens/profile_screen.dart`, `app.dart`, tests.

---

# Fase 1 — Backend legal

### Task 1: App legal, modelos, migración y perfil singleton

**Files:**
- Create: `backend/apps/legal/__init__.py`, `apps.py`, `versions.py`, `models.py`, `services.py`, `admin.py`
- Create: `backend/apps/legal/migrations/__init__.py`
- Create: `backend/apps/legal/tests/__init__.py`, `test_models.py`
- Modify: `backend/config/settings.py:27-37`

**Interfaces:**
- Produces:
  - `LegalProfile.get_solo() -> LegalProfile` (pk=1, crea si no existe).
  - `LegalProfile` fields: `legal_name`, `tax_id`, `address`, `contact_email`, `phone`, `updated_at`.
  - `LegalAcceptance` fields: `id`, `kind`, `company`, `user`, `booking`, `terms_version`, `privacy_version`, `ip_address`, `user_agent`, `accepted_at`.
  - `LegalAcceptance.Kind`: `SELF_SIGNUP`, `SAAS_PROVISIONING`, `PUBLIC_BOOKING`, `APP_FIRST_LOGIN`.
  - `apps/legal/versions.py`: `LEGAL_TERMS_VERSION = "1.0"`, `LEGAL_PRIVACY_VERSION = "1.0"`, `LEGAL_COOKIE_VERSION = "1.0"`, `LEGAL_EFFECTIVE_DATE = "2026-11-27"`.
  - `services.record_acceptance(*, company, user=None, kind, booking=None, request=None) -> LegalAcceptance`
  - `services.acceptance_status(*, company, user) -> dict`
  - `services.legal_links() -> dict[str, str]`
  - `services.public_legal_payload() -> dict`

- [ ] **Step 1: Escribir tests de modelos y singleton**

`backend/apps/legal/tests/test_models.py`:

```python
from django.test import TestCase

from apps.legal.models import LegalAcceptance, LegalProfile
from apps.legal.services import acceptance_status, record_acceptance
from apps.tenancy.tests.utils import make_company, make_user


class LegalProfileTests(TestCase):
    def test_get_solo_creates_one_profile_and_reuses_it(self):
        first = LegalProfile.get_solo()
        second = LegalProfile.get_solo()
        self.assertEqual(first.pk, 1)
        self.assertEqual(second.pk, 1)
        self.assertEqual(LegalProfile.objects.count(), 1)
        self.assertEqual(first.legal_name, "AGENDA")

    def test_save_forces_singleton_pk(self):
        profile = LegalProfile(legal_name="AGENDA SpA")
        profile.save()
        profile.save()
        self.assertEqual(LegalProfile.objects.count(), 1)
        self.assertEqual(LegalProfile.get_solo().legal_name, "AGENDA SpA")


class LegalAcceptanceTests(TestCase):
    def test_record_acceptance_is_idempotent_per_user_and_version(self):
        company = make_company("legal-accept", "Legal Accept")
        user = make_user("acepta@example.com")

        first = record_acceptance(
            company=company, user=user, kind=LegalAcceptance.Kind.APP_FIRST_LOGIN,
        )
        second = record_acceptance(
            company=company, user=user, kind=LegalAcceptance.Kind.APP_FIRST_LOGIN,
        )

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(LegalAcceptance.objects.count(), 1)
        status = acceptance_status(company=company, user=user)
        self.assertTrue(status["accepted"])
        self.assertEqual(status["terms_version"], "1.0")
        self.assertIn("/legal/terminos", status["links"]["terms"])

    def test_public_booking_acceptance_can_have_no_user(self):
        company = make_company("legal-booking", "Legal Booking")
        acceptance = record_acceptance(
            company=company, kind=LegalAcceptance.Kind.PUBLIC_BOOKING,
        )
        self.assertIsNone(acceptance.user)
        self.assertEqual(acceptance.company_id, company.id)
```

- [ ] **Step 2: Correr el test y verlo fallar**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_models -v 2`
Expected: FAIL con `ModuleNotFoundError: No module named 'apps.legal'`.

- [ ] **Step 3: Crear la app y los modelos**

`backend/apps/legal/versions.py`:

```python
LEGAL_TERMS_VERSION = "1.0"
LEGAL_PRIVACY_VERSION = "1.0"
LEGAL_COOKIE_VERSION = "1.0"
LEGAL_EFFECTIVE_DATE = "2026-11-27"
```

`backend/apps/legal/models.py`:

```python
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
```

`backend/apps/legal/services.py`:

```python
from django.conf import settings

from .models import LegalAcceptance, LegalProfile
from .versions import (
    LEGAL_COOKIE_VERSION, LEGAL_EFFECTIVE_DATE, LEGAL_PRIVACY_VERSION,
    LEGAL_TERMS_VERSION,
)


def legal_links():
    base = settings.AGENDA_WEB_BASE_URL
    return {
        "terms": f"{base}/legal/terminos",
        "privacy": f"{base}/legal/privacidad",
        "cookies": f"{base}/legal/cookies",
        "refunds": f"{base}/legal/reembolsos",
    }


def public_legal_payload():
    profile = LegalProfile.get_solo()
    return {
        "legal_name": profile.legal_name,
        "tax_id": profile.tax_id,
        "address": profile.address,
        "contact_email": profile.contact_email,
        "phone": profile.phone,
        "terms_version": LEGAL_TERMS_VERSION,
        "privacy_version": LEGAL_PRIVACY_VERSION,
        "cookie_version": LEGAL_COOKIE_VERSION,
        "effective_date": LEGAL_EFFECTIVE_DATE,
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
        "complete": bool(profile.tax_id and profile.contact_email),
    }


def _request_metadata(request):
    if request is None:
        return {"ip_address": None, "user_agent": ""}
    return {
        "ip_address": request.META.get("REMOTE_ADDR") or None,
        "user_agent": request.META.get("HTTP_USER_AGENT", "")[:240],
    }


def record_acceptance(*, company, user=None, kind, booking=None, request=None):
    metadata = _request_metadata(request)
    if user is not None:
        acceptance, _ = LegalAcceptance.objects.get_or_create(
            company=company, user=user, kind=kind,
            terms_version=LEGAL_TERMS_VERSION,
            privacy_version=LEGAL_PRIVACY_VERSION,
            defaults={**metadata, "booking": booking},
        )
        return acceptance
    return LegalAcceptance.objects.create(
        company=company, user=None, kind=kind, booking=booking,
        terms_version=LEGAL_TERMS_VERSION, privacy_version=LEGAL_PRIVACY_VERSION,
        **metadata,
    )


def acceptance_status(*, company, user):
    acceptance = (
        LegalAcceptance.objects.filter(
            company=company, user=user, kind=LegalAcceptance.Kind.APP_FIRST_LOGIN,
            terms_version=LEGAL_TERMS_VERSION, privacy_version=LEGAL_PRIVACY_VERSION,
        ).order_by("-accepted_at").first()
    )
    return {
        "accepted": acceptance is not None,
        "terms_version": LEGAL_TERMS_VERSION,
        "privacy_version": LEGAL_PRIVACY_VERSION,
        "accepted_at": acceptance.accepted_at.isoformat() if acceptance else None,
        "links": legal_links(),
    }
```

`backend/apps/legal/admin.py`:

```python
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
```

`backend/apps/legal/apps.py`:

```python
from django.apps import AppConfig


class LegalConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.legal"
    verbose_name = "Marco legal"
```

Registrar en `settings.py` justo después de `"apps.mobile",`:

```python
    "apps.legal",
```

- [ ] **Step 4: Generar migración**

Run: `cd backend && python manage.py makemigrations legal`
Expected: crea `apps/legal/migrations/0001_initial.py` con `LegalProfile` y `LegalAcceptance`.

- [ ] **Step 5: Correr tests y verificar migraciones**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_models -v 2`
Expected: PASS.

Run: `cd backend && python manage.py makemigrations --check --dry-run`
Expected: `No changes detected`.

- [ ] **Step 6: Checkpoint**

Reportar a Carlos: app legal creada, tests de modelos en verde, migración sin drift. Sin commit.

---

### Task 2: Endpoint público `/api/v1/public/legal/` con orden de rutas

**Files:**
- Create: `backend/apps/legal/tests/test_public_endpoint.py`
- Modify: `backend/apps/legal/serializers.py` (nuevo), `views.py` (nuevo), `backend/config/urls.py:97-120`

**Interfaces:**
- Consumes: `public_legal_payload()` de Task 1.
- Produces: `GET /api/v1/public/legal/` → 200 con el payload; ruta literal resuelta antes de `api/v1/public/<slug:slug>/`.

- [ ] **Step 1: Escribir tests del endpoint y del orden de rutas**

`backend/apps/legal/tests/test_public_endpoint.py`:

```python
from django.test import TestCase
from rest_framework.test import APIClient

from apps.legal.models import LegalProfile
from apps.tenancy.models import Company


class PublicLegalEndpointTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_public_payload_is_readable_without_auth(self):
        profile = LegalProfile.get_solo()
        profile.tax_id = "76.123.456-7"
        profile.contact_email = "contacto@agenda.cl"
        profile.save()

        response = self.client.get("/api/v1/public/legal/")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.data["legal_name"], "AGENDA")
        self.assertEqual(response.data["terms_version"], "1.0")
        self.assertEqual(response.data["cookie_version"], "1.0")
        self.assertEqual(response.data["effective_date"], "2026-11-27")
        self.assertTrue(response.data["complete"])

    def test_literal_route_wins_over_company_slug(self):
        Company.objects.create(name="Legal SL", slug="legal", status="active")

        response = self.client.get("/api/v1/public/legal/")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertIn("terms_version", response.data)

    def test_payload_never_includes_private_settings(self):
        response = self.client.get("/api/v1/public/legal/")
        keys = set(response.data.keys())
        self.assertEqual(keys, {
            "legal_name", "tax_id", "address", "contact_email", "phone",
            "terms_version", "privacy_version", "cookie_version",
            "effective_date", "updated_at", "complete",
        })
```

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_public_endpoint -v 2`
Expected: FAIL con 404 en los tres tests.

- [ ] **Step 3: Implementar vistas y rutas**

`backend/apps/legal/serializers.py` (por ahora solo el perfil SaaS de Task 3; se crea aquí vacío de dependencias):

```python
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
```

`backend/apps/legal/views.py`:

```python
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .services import public_legal_payload


class PublicLegalView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(public_legal_payload())
```

En `backend/config/urls.py`, dentro de `urlpatterns` **antes** de `path("api/v1/public/<slug:slug>/", ...)` (línea ~111):

```python
    path("api/v1/public/legal/", PublicLegalView.as_view(), name="public-legal"),
```

Importar:

```python
from apps.legal.views import PublicLegalView
```

- [ ] **Step 4: Correr tests**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_public_endpoint -v 2`
Expected: PASS (3 tests).

- [ ] **Step 5: Checkpoint**

Reportar. Sin commit.

---

### Task 3: Consola SaaS `/api/v1/saas/legal/` (GET/PATCH + auditoría)

**Files:**
- Create: `backend/apps/legal/tests/test_saas_endpoint.py`
- Modify: `backend/apps/legal/views.py`, `backend/config/urls.py:129-130`

**Interfaces:**
- Consumes: `SaasLegalProfileSerializer`, `LegalProfile.get_solo()`, `record_event`.
- Produces: `GET/PATCH /api/v1/saas/legal/` solo superadmin; PATCH registra `AuditEvent(action="legal.profile_updated")`.

- [ ] **Step 1: Escribir tests de permisos y auditoría**

`backend/apps/legal/tests/test_saas_endpoint.py`:

```python
from django.test import TestCase

from apps.audit.models import AuditEvent
from apps.billing.tests.utils import authenticated_client, make_saas_admin
from apps.legal.models import LegalProfile
from apps.tenancy.tests.utils import make_user

URL = "/api/v1/saas/legal/"


class SaasLegalEndpointTests(TestCase):
    def test_regular_user_is_forbidden(self):
        client = authenticated_client(make_user("regular@example.com"))
        self.assertEqual(client.get(URL).status_code, 403)

    def test_superadmin_reads_default_profile(self):
        client = authenticated_client(make_saas_admin())
        response = client.get(URL)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["legal_name"], "AGENDA")

    def test_superadmin_updates_profile_and_audits(self):
        client = authenticated_client(make_saas_admin())
        response = client.patch(URL, {
            "legal_name": "AGENDA SpA",
            "tax_id": "76.123.456-7",
            "address": "Av. Siempre Viva 742, Santiago",
            "contact_email": "legal@agenda.cl",
            "phone": "+56 9 1111 2222",
        }, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        profile = LegalProfile.get_solo()
        self.assertEqual(profile.legal_name, "AGENDA SpA")
        self.assertEqual(profile.contact_email, "legal@agenda.cl")
        self.assertTrue(AuditEvent.objects.filter(action="legal.profile_updated").exists())

    def test_blank_legal_name_is_rejected(self):
        client = authenticated_client(make_saas_admin())
        response = client.patch(URL, {"legal_name": "   "}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("legal_name", response.data)
```

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_saas_endpoint -v 2`
Expected: FAIL con 404.

- [ ] **Step 3: Implementar vista y ruta**

Añadir a `backend/apps/legal/views.py`:

```python
from rest_framework.permissions import IsAuthenticated

from apps.audit.services import record_event
from apps.billing.permissions import IsSaasAdmin
from .models import LegalProfile
from .serializers import SaasLegalProfileSerializer


class SaasLegalView(APIView):
    permission_classes = [IsAuthenticated, IsSaasAdmin]

    def get(self, request):
        profile = LegalProfile.get_solo()
        return Response(SaasLegalProfileSerializer(profile).data)

    def patch(self, request):
        profile = LegalProfile.get_solo()
        serializer = SaasLegalProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        profile = serializer.save()
        record_event(
            company=None, actor=request.user, action="legal.profile_updated",
            instance=profile, metadata={"fields": sorted(serializer.validated_data)},
        )
        return Response(SaasLegalProfileSerializer(profile).data)
```

En `config/urls.py`, **antes** de `path("api/v1/saas/", include(saas_router.urls))` (línea ~130):

```python
    path("api/v1/saas/legal/", SaasLegalView.as_view(), name="saas-legal"),
```

Ampliar el import:

```python
from apps.legal.views import PublicLegalView, SaasLegalView
```

- [ ] **Step 4: Correr tests**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_saas_endpoint -v 2`
Expected: PASS (4 tests).

- [ ] **Step 5: Checkpoint**

Reportar. Sin commit.

---

### Task 4: Consentimiento en alta autoservicio

**Files:**
- Create: `backend/apps/legal/tests/test_consent_flows.py`
- Modify: `backend/apps/tenancy/serializers.py:203-247` (`CompanyRegistrationSerializer`), `backend/apps/tenancy/tests/test_public_registration.py:22-28`

**Interfaces:**
- Consumes: `record_acceptance`, `LegalAcceptance.Kind.SELF_SIGNUP`.
- Produces: `consent` obligatorio en `POST /api/v1/auth/register-company/`; rechazo 400 con mensaje exacto; aceptación creada antes de enviar el correo.

- [ ] **Step 1: Ajustar el helper existente y escribir los tests nuevos**

En `backend/apps/tenancy/tests/test_public_registration.py`, dentro de `register()`, agregar `"consent": True` al payload:

```python
        payload = {
            "company_name": "Barbería Central", "email": "dueno@example.com",
            "password": "Strong-Horse-Battery-483!", "first_name": "Dueña",
            "consent": True,
        }
```

Crear `backend/apps/legal/tests/test_consent_flows.py`:

```python
from django.core import mail
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.legal.models import LegalAcceptance
from apps.tenancy.models import Company


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class SelfSignupConsentTests(TestCase):
    def setUp(self):
        mail.outbox.clear()
        self.client = APIClient()
        self.payload = {
            "company_name": "Estudio Norte", "email": "norte@example.com",
            "password": "Strong-Horse-Battery-483!", "first_name": "Ana",
        }

    def test_consent_is_required(self):
        response = self.client.post("/api/v1/auth/register-company/", self.payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("consent", response.data)
        self.assertFalse(Company.objects.filter(slug="estudio-norte").exists())

    def test_false_consent_is_rejected(self):
        response = self.client.post(
            "/api/v1/auth/register-company/",
            {**self.payload, "consent": False}, format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["consent"][0],
            "Debes aceptar los términos y la política de privacidad.",
        )

    def test_signup_records_acceptance(self):
        response = self.client.post(
            "/api/v1/auth/register-company/",
            {**self.payload, "consent": True}, format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        acceptance = LegalAcceptance.objects.get(kind=LegalAcceptance.Kind.SELF_SIGNUP)
        company = Company.objects.get(slug="estudio-norte")
        self.assertEqual(acceptance.company, company)
        self.assertEqual(acceptance.terms_version, "1.0")
        self.assertEqual(acceptance.user.email, "norte@example.com")
        self.assertEqual(len(mail.outbox), 1)
```

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_consent_flows.SelfSignupConsentTests -v 2`
Expected: FAIL — el registro sin `consent` responde 201 y no hay aceptación.

- [ ] **Step 3: Agregar `consent` al serializer de registro**

En `CompanyRegistrationSerializer`, después de `plan`:

```python
    consent = serializers.BooleanField()

    def validate_consent(self, value):
        if not value:
            raise serializers.ValidationError(
                "Debes aceptar los términos y la política de privacidad."
            )
        return value
```

En `create()`, después de `send_verification_email(user, plan=plan)`:

```python
        from apps.legal.models import LegalAcceptance
        from apps.legal.services import record_acceptance

        record_acceptance(
            company=company, user=user,
            kind=LegalAcceptance.Kind.SELF_SIGNUP,
            request=self.context.get("request"),
        )
```

- [ ] **Step 4: Correr test nuevo y regresión de registro**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_consent_flows.SelfSignupConsentTests apps.tenancy.tests.test_public_registration -v 1`
Expected: PASS.

- [ ] **Step 5: Checkpoint**

Reportar. Sin commit.

---

### Task 5: Consentimiento en alta desde consola SaaS

**Files:**
- Modify: `backend/apps/tenancy/serializers.py:245-292` (`SaasCompanyCreateSerializer`)
- Modify: `backend/apps/tenancy/tests/test_saas_company_creation.py:22-30`
- Modify: `backend/apps/legal/tests/test_consent_flows.py` (nueva clase)

**Interfaces:**
- Produces: `consent` obligatorio en `POST /api/v1/saas/companies/`; aceptación `SAAS_PROVISIONING` con el superadmin como `user`; empresa creada en la misma operación.

- [ ] **Step 1: Escribir el test y ajustar el payload existente**

En `test_saas_company_creation.py`, `payload()` agrega `"consent": True`.

Agregar al final de `backend/apps/legal/tests/test_consent_flows.py`:

```python
from apps.billing.tests.utils import authenticated_client, make_saas_admin


class SaasProvisioningConsentTests(TestCase):
    def test_consent_required_and_acceptance_recorded(self):
        admin = make_saas_admin()
        client = authenticated_client(admin)
        payload = {
            "company_name": "Spa Serena", "slug": "spa-serena",
            "email": "serena@example.com", "first_name": "Carla",
        }

        rejected = client.post("/api/v1/saas/companies/", payload, format="json")
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(
            rejected.data["consent"][0],
            "Debes declarar que cuentas con la autorización del cliente.",
        )

        created = client.post(
            "/api/v1/saas/companies/", {**payload, "consent": True}, format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        acceptance = LegalAcceptance.objects.get(
            kind=LegalAcceptance.Kind.SAAS_PROVISIONING,
        )
        self.assertEqual(acceptance.user, admin)
        self.assertEqual(str(acceptance.company_id), created.data["company_id"])
```

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_consent_flows.SaasProvisioningConsentTests -v 2`
Expected: FAIL porque la creación sin `consent` responde 201.

- [ ] **Step 3: Implementar**

En `SaasCompanyCreateSerializer`:

```python
    consent = serializers.BooleanField()

    def validate_consent(self, value):
        if not value:
            raise serializers.ValidationError(
                "Debes declarar que cuentas con la autorización del cliente."
            )
        return value
```

En `create()`, después de `provision_company(...)`:

```python
        from apps.legal.models import LegalAcceptance
        from apps.legal.services import record_acceptance

        record_acceptance(
            company=company, user=request.user,
            kind=LegalAcceptance.Kind.SAAS_PROVISIONING, request=request,
        )
```

- [ ] **Step 4: Correr test nuevo y regresión SaaS**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_consent_flows.SaasProvisioningConsentTests apps.tenancy.tests.test_saas_company_creation -v 1`
Expected: PASS.

- [ ] **Step 5: Checkpoint**

Reportar. Sin commit.

---

### Task 6: Consentimiento en reserva pública

**Files:**
- Modify: `backend/apps/bookings/serializers.py:131-160`
- Modify: `backend/apps/bookings/public.py:124-140`
- Modify: `backend/apps/bookings/tests/test_public_portal.py:28-38`
- Modify: `backend/apps/legal/tests/test_consent_flows.py` (nueva clase)

**Interfaces:**
- Produces: `consent` obligatorio en `POST /api/v1/public/<slug>/bookings/`; aceptación `PUBLIC_BOOKING` con FK a la reserva, creada dentro de `transaction.atomic()`.

- [ ] **Step 1: Escribir test y ajustar helper**

En `apps/bookings/tests/test_public_portal.py`, `public_payload()` agrega `"consent": True`.

Nueva clase en `test_consent_flows.py`:

```python
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from apps.bookings.tests.test_public_portal import BookingScenarioMixin
from apps.bookings.tests.utils import local_dt


class PublicBookingConsentTests(BookingScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario(slug="consent-booking")
        self.day = timezone.localdate(timezone=ZoneInfo("America/Santiago")) + timedelta(days=7)

    def payload(self):
        start = local_dt(self.day, 10)
        return {
            "branch": str(self.branch.id), "service": str(self.service.id),
            "worker": str(self.worker.id), "start_at": start.isoformat(),
            "first_name": "María", "last_name": "López",
            "email": "maria@example.com", "phone": "+56911111111",
        }

    def test_booking_requires_consent(self):
        response = self.public.post(
            f"/api/v1/public/consent-booking/bookings/", self.payload(), format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["consent"][0],
            "Debes aceptar los términos y la política de privacidad.",
        )
        self.assertEqual(LegalAcceptance.objects.count(), 0)

    def test_booking_records_acceptance_with_booking(self):
        response = self.public.post(
            f"/api/v1/public/consent-booking/bookings/",
            {**self.payload(), "consent": True}, format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        acceptance = LegalAcceptance.objects.get(kind=LegalAcceptance.Kind.PUBLIC_BOOKING)
        self.assertIsNone(acceptance.user)
        self.assertEqual(acceptance.booking.public_code, response.data["public_code"])
```

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_consent_flows.PublicBookingConsentTests -v 2`
Expected: FAIL — sin `consent` la reserva se crea.

- [ ] **Step 3: Implementar**

En `PublicBookingCreateSerializer`:

```python
    consent = serializers.BooleanField()

    def validate_consent(self, value):
        if not value:
            raise serializers.ValidationError(
                "Debes aceptar los términos y la política de privacidad."
            )
        return value
```

En `PublicBookingCreateView.post`, dentro de `with transaction.atomic():` después de `create_booking(...)`:

```python
            from apps.legal.models import LegalAcceptance
            from apps.legal.services import record_acceptance

            record_acceptance(
                company=company, kind=LegalAcceptance.Kind.PUBLIC_BOOKING,
                booking=booking, request=request,
            )
```

- [ ] **Step 4: Correr test nuevo, portal público y página pública**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_consent_flows.PublicBookingConsentTests apps.bookings.tests.test_public_portal apps.bookings.tests.test_public_page -v 1`
Expected: PASS.

- [ ] **Step 5: Checkpoint**

Reportar. Sin commit.

---

### Task 7: Endpoint de aceptación y payload legal en bootstrap móvil

**Files:**
- Modify: `backend/apps/legal/views.py`
- Modify: `backend/config/urls.py` (ruta `api/v1/legal/accept/`)
- Modify: `backend/apps/mobile/views.py` (bootstrap)
- Create: `backend/apps/legal/tests/test_consent_flows.py` (nueva clase)
- Modify: `backend/apps/mobile/tests/test_bootstrap_billing.py`

**Interfaces:**
- Produces:
  - `POST /api/v1/legal/accept/` (JWT + `X-Tenant-Context`) → `{accepted_at, terms_version, privacy_version}`; idempotente.
  - `MobileBootstrapView` incluye `legal: {accepted, terms_version, privacy_version, accepted_at, links}`.

- [ ] **Step 1: Escribir tests**

Agregar a `test_consent_flows.py`:

```python
from apps.identity.models import Membership
from apps.tenancy.tests.utils import make_context, make_membership, make_company, make_user, tenant_client


class AcceptEndpointTests(TestCase):
    def setUp(self):
        self.company = make_company("acepta-app", "Acepta App")
        self.user = make_user("app-user@example.com")
        make_membership(self.user, self.company, Membership.Role.OWNER)
        self.context = make_context(self.user, self.company)
        self.client = tenant_client(self.user, self.context)

    def test_accept_is_idempotent_and_ignores_client_company(self):
        first = self.client.post(
            "/api/v1/legal/accept/", {"company": "otra"}, format="json",
        )
        second = self.client.post("/api/v1/legal/accept/", {}, format="json")

        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(first.data["accepted_at"], second.data["accepted_at"])
        acceptance = LegalAcceptance.objects.get(
            company=self.company, user=self.user, kind=LegalAcceptance.Kind.APP_FIRST_LOGIN,
        )
        self.assertEqual(acceptance.company, self.company)

    def test_requires_tenant_context(self):
        from rest_framework.test import APIClient
        client = APIClient()
        client.force_authenticate(user=self.user)
        self.assertEqual(client.post("/api/v1/legal/accept/", {}).status_code, 403)
```

Test de bootstrap: agregar al final de `backend/apps/mobile/tests/test_bootstrap_billing.py` dentro de `BootstrapBillingTests` (que ya hereda `BillingScenarioMixin`):

```python
    def test_bootstrap_includes_legal_status(self):
        self.build_billing_scenario(billing_exempt=False)
        response = self.client.get("/api/v1/mobile/bootstrap/")
        self.assertEqual(response.status_code, 200, response.data)
        legal = response.data["legal"]
        self.assertFalse(legal["accepted"])
        self.assertEqual(legal["terms_version"], "1.0")
        self.assertEqual(legal["privacy_version"], "1.0")
        self.assertIsNone(legal["accepted_at"])
        self.assertIn("/legal/privacidad", legal["links"]["privacy"])
```

Y actualizar `Files`: `Modify: backend/apps/mobile/tests/test_bootstrap_billing.py` (no crear archivo nuevo).

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_consent_flows.AcceptEndpointTests -v 2`
Expected: FAIL con 404.

- [ ] **Step 3: Implementar endpoint**

Añadir a `backend/apps/legal/views.py`:

```python
from apps.tenancy.permissions import HasTenantContext
from .models import LegalAcceptance
from .services import record_acceptance


class LegalAcceptView(APIView):
    permission_classes = [IsAuthenticated, HasTenantContext]

    def post(self, request):
        acceptance = record_acceptance(
            company=request.tenant, user=request.user,
            kind=LegalAcceptance.Kind.APP_FIRST_LOGIN, request=request,
        )
        return Response({
            "accepted_at": acceptance.accepted_at.isoformat(),
            "terms_version": acceptance.terms_version,
            "privacy_version": acceptance.privacy_version,
        })
```

Ruta en `config/urls.py`, junto a las demás rutas de auth (antes de `api/v1/` include):

```python
    path("api/v1/legal/accept/", LegalAcceptView.as_view(), name="legal-accept"),
```

Import actualizado:

```python
from apps.legal.views import LegalAcceptView, PublicLegalView, SaasLegalView
```

- [ ] **Step 4: Bootstrap móvil**

En `MobileBootstrapView`, importar:

```python
from apps.legal.services import acceptance_status
```

Y agregar al payload de respuesta, junto a `billing`:

```python
            "legal": acceptance_status(company=company, user=request.user),
```

(Usar la variable de empresa y usuario ya presentes en la vista; no reconsultar tenant.)

- [ ] **Step 5: Correr tests y regresión móvil**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal apps.mobile -v 1`
Expected: PASS.

- [ ] **Step 6: Checkpoint de fase**

Run: `cd backend && DJANGO_TESTING=true python manage.py test -v 1`
Expected: toda la suite en verde.

Reportar a Carlos: backend legal completo y suite verde. Sin commit.

---

# Fase 2 — Web legal y cookies

### Task 8: Tipos, clientes API y query keys

**Files:**
- Modify: `web/src/api/types.ts`, `web/src/api/publicAccounts.ts`, `web/src/api/saas.ts`, `web/src/api/queryKeys.ts`
- Create: `web/src/api/legal.test.ts`

**Interfaces:**
- Produces:
  - `PublicLegal`, `SaasLegalProfile`, `LegalAcceptanceStatus` en `types.ts`.
  - `RegisterCompanyInput.consent: boolean`; `SaasCompanyCreateInput.consent: boolean`.
  - `publicAccountsApi.legal(): Promise<PublicLegal>`.
  - `saasApi.getLegal(): Promise<SaasLegalProfile>`, `saasApi.updateLegal(input: Partial<SaasLegalProfile>): Promise<SaasLegalProfile>`.
  - `queryKeys.publicLegal()`, `queryKeys.saasLegal()`.

- [ ] **Step 1: Escribir tests de contrato con MSW**

`web/src/api/legal.test.ts`:

```ts
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';

import { publicAccountsApi, saasApi } from './runtime';
import { server } from '../test/server';

describe('legal api', () => {
  it('loads the public legal payload without auth', async () => {
    server.use(
      http.get('*/api/v1/public/legal/', () => HttpResponse.json({
        legal_name: 'AGENDA', tax_id: '', address: '', contact_email: '', phone: '',
        terms_version: '1.0', privacy_version: '1.0', cookie_version: '1.0',
        effective_date: '2026-11-27', updated_at: null, complete: false,
      })),
    );
    const data = await publicAccountsApi.legal();
    expect(data.terms_version).toBe('1.0');
    expect(data.complete).toBe(false);
  });

  it('reads and patches the saas legal profile', async () => {
    server.use(
      http.get('*/api/v1/saas/legal/', () => HttpResponse.json({
        legal_name: 'AGENDA', tax_id: '', address: '', contact_email: '', phone: '',
        updated_at: null,
      })),
      http.patch('*/api/v1/saas/legal/', async ({ request }) => {
        const body = await request.json() as { contact_email: string };
        return HttpResponse.json({
          legal_name: 'AGENDA', tax_id: '', address: '',
          contact_email: body.contact_email, phone: '', updated_at: '2026-11-27T10:00:00Z',
        });
      }),
    );
    const profile = await saasApi.getLegal();
    expect(profile.legal_name).toBe('AGENDA');
    const updated = await saasApi.updateLegal({ contact_email: 'legal@agenda.cl' });
    expect(updated.contact_email).toBe('legal@agenda.cl');
  });
});
```

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd web && npx vitest run src/api/legal.test.ts`
Expected: FAIL — `legal`/`getLegal` no existen.

- [ ] **Step 3: Implementar tipos y clientes**

Agregar en `types.ts`:

```ts
export type PublicLegal = {
  legal_name: string;
  tax_id: string;
  address: string;
  contact_email: string;
  phone: string;
  terms_version: string;
  privacy_version: string;
  cookie_version: string;
  effective_date: string;
  updated_at: string | null;
  complete: boolean;
};

export type SaasLegalProfile = {
  legal_name: string;
  tax_id: string;
  address: string;
  contact_email: string;
  phone: string;
  updated_at: string | null;
};

export type LegalAcceptanceStatus = {
  accepted: boolean;
  terms_version: string;
  privacy_version: string;
  accepted_at: string | null;
  links: { terms: string; privacy: string; cookies: string; refunds: string };
};
```

Agregar `consent: boolean;` a `RegisterCompanyInput` y `SaasCompanyCreateInput`.

`publicAccounts.ts`:

```ts
    legal: () => client.request<PublicLegal>('/api/v1/public/legal/', { auth: false }),
```

Importar `PublicLegal`.

`saas.ts`:

```ts
    getLegal: () => client.get<SaasLegalProfile>('/api/v1/saas/legal/'),
    updateLegal: (input: Partial<SaasLegalProfile>) =>
      client.patch<SaasLegalProfile>('/api/v1/saas/legal/', input),
```

Importar `SaasLegalProfile`.

`queryKeys.ts`:

```ts
  publicLegal: () => ['public-legal'] as const,
  saasLegal: () => ['saas-legal'] as const,
```

- [ ] **Step 4: Correr test, lint y tipos**

Run: `cd web && npx vitest run src/api/legal.test.ts && npx tsc --noEmit`
Expected: PASS y sin errores de tipos.

- [ ] **Step 5: Checkpoint**

Reportar. Sin commit.

---

### Task 9: Consent store, provider, banner y diálogo de preferencias

**Files:**
- Create: `web/src/consent/consentStore.ts`, `web/src/consent/ConsentProvider.tsx`, `web/src/consent/CookieBanner.tsx`, `web/src/consent/CookiePreferencesDialog.tsx`
- Create: `web/src/consent/consentStore.test.ts`, `web/src/consent/ConsentProvider.test.tsx`
- Modify: `web/src/app/providers.tsx`, `web/src/theme/ThemeProvider.tsx`

**Interfaces:**
- Produces:
  - `CONSENT_KEY = 'agenda.consent.v1'`, `CONSENT_VERSION = '1.0'`, `THEME_KEY = 'agenda.web.theme'`.
  - `readConsent(): ConsentRecord | null`, `writeConsent(preferences: boolean): ConsentRecord`, `preferencesAllowed(): boolean`, `clearOptionalData(): void`.
  - `ConsentProvider` + `useConsent()` con `{consent, preferencesAllowed, bannerOpen, preferencesOpen, acceptAll, rejectOptional, savePreferences, openPreferences, closePreferences}`.
  - `ThemeProvider` solo persiste el tema cuando `preferencesAllowed` es true; si se revoca, vuelve a `companyMode`.

- [ ] **Step 1: Escribir tests del store y del flujo**

`web/src/consent/consentStore.test.ts`:

```ts
import { beforeEach, describe, expect, it } from 'vitest';

import {
  CONSENT_KEY, clearOptionalData, preferencesAllowed, readConsent, writeConsent,
} from './consentStore';

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});

describe('consentStore', () => {
  it('returns null when there is no valid record', () => {
    expect(readConsent()).toBeNull();
    expect(preferencesAllowed()).toBe(false);
    localStorage.setItem(CONSENT_KEY, JSON.stringify({ version: '0.9' }));
    expect(readConsent()).toBeNull();
  });

  it('stores the decision with version and timestamp', () => {
    const record = writeConsent(true);
    expect(record.version).toBe('1.0');
    expect(record.preferences.preferences).toBe(true);
    expect(readConsent()?.preferences.preferences).toBe(true);
    expect(preferencesAllowed()).toBe(true);
  });

  it('clears optional data when preferences are revoked', () => {
    sessionStorage.setItem('agenda.web.theme', 'dark');
    clearOptionalData();
    expect(sessionStorage.getItem('agenda.web.theme')).toBeNull();
  });
});
```

`web/src/consent/ConsentProvider.test.tsx`:

```tsx
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';

import { ConsentProvider, useConsent } from './ConsentProvider';

function Probe() {
  const { preferencesAllowed, acceptAll, rejectOptional, openPreferences } = useConsent();
  return (
    <div>
      <p>prefs:{String(preferencesAllowed)}</p>
      <button onClick={acceptAll}>all</button>
      <button onClick={rejectOptional}>necessary</button>
      <button onClick={openPreferences}>open</button>
    </div>
  );
}

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});

describe('ConsentProvider', () => {
  it('shows banner on first visit and accepts all', async () => {
    const user = userEvent.setup();
    render(<ConsentProvider><Probe /></ConsentProvider>);
    expect(screen.getByText('all')).toBeInTheDocument();
    expect(screen.getByText(/necesarias para tu sesión/)).toBeInTheDocument();

    await user.click(screen.getByText('all'));

    expect(screen.getByText('prefs:true')).toBeInTheDocument();
    expect(screen.queryByText(/necesarias para tu sesión/)).not.toBeInTheDocument();
  });

  it('rejects optional and can reopen preferences', async () => {
    const user = userEvent.setup();
    render(<ConsentProvider><Probe /></ConsentProvider>);
    await user.click(screen.getByText('necessary'));
    expect(screen.getByText('prefs:false')).toBeInTheDocument();
    await user.click(screen.getByText('open'));
    expect(screen.getByText('Preferencias de cookies')).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd web && npx vitest run src/consent`
Expected: FAIL — módulos no existen.

- [ ] **Step 3: Implementar store**

`web/src/consent/consentStore.ts`:

```ts
// Claves opcionales registradas: 'agenda.web.theme'. Al agregar otra clave
// opcional, incluirla aquí y en clearOptionalData().
export const CONSENT_KEY = 'agenda.consent.v1';
export const CONSENT_VERSION = '1.0';
export const THEME_KEY = 'agenda.web.theme';

export type ConsentRecord = {
  version: string;
  preferences: { necessary: true; preferences: boolean };
  updated_at: string;
};

function isValid(value: unknown): value is ConsentRecord {
  if (typeof value !== 'object' || value === null) return false;
  const record = value as Record<string, unknown>;
  const preferences = record.preferences as Record<string, unknown> | undefined;
  return (
    record.version === CONSENT_VERSION &&
    typeof record.updated_at === 'string' &&
    typeof preferences === 'object' &&
    preferences !== null &&
    preferences.necessary === true &&
    typeof preferences.preferences === 'boolean'
  );
}

export function readConsent(): ConsentRecord | null {
  const raw = localStorage.getItem(CONSENT_KEY);
  if (!raw) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    return isValid(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

export function writeConsent(preferences: boolean): ConsentRecord {
  const record: ConsentRecord = {
    version: CONSENT_VERSION,
    preferences: { necessary: true, preferences },
    updated_at: new Date().toISOString(),
  };
  localStorage.setItem(CONSENT_KEY, JSON.stringify(record));
  return record;
}

export function preferencesAllowed(): boolean {
  return readConsent()?.preferences.preferences === true;
}

export function clearOptionalData(): void {
  sessionStorage.removeItem(THEME_KEY);
}
```

- [ ] **Step 4: Implementar provider, banner y diálogo**

`ConsentProvider.tsx`:

```tsx
import {
  createContext, useCallback, useContext, useMemo, useState, type ReactNode,
} from 'react';

import { CookieBanner } from './CookieBanner';
import { CookiePreferencesDialog } from './CookiePreferencesDialog';
import {
  clearOptionalData, readConsent, writeConsent, type ConsentRecord,
} from './consentStore';

type ConsentContextValue = {
  consent: ConsentRecord | null;
  preferencesAllowed: boolean;
  bannerOpen: boolean;
  preferencesOpen: boolean;
  acceptAll(): void;
  rejectOptional(): void;
  savePreferences(preferences: boolean): void;
  openPreferences(): void;
  closePreferences(): void;
};

const ConsentContext = createContext<ConsentContextValue | null>(null);

export function ConsentProvider({ children }: { children: ReactNode }) {
  const [consent, setConsent] = useState<ConsentRecord | null>(readConsent);
  const [bannerOpen, setBannerOpen] = useState(() => readConsent() === null);
  const [preferencesOpen, setPreferencesOpen] = useState(false);

  const apply = useCallback((preferences: boolean) => {
    if (!preferences) clearOptionalData();
    const record = writeConsent(preferences);
    setConsent(record);
    setBannerOpen(false);
    setPreferencesOpen(false);
  }, []);

  const value = useMemo<ConsentContextValue>(() => ({
    consent,
    preferencesAllowed: consent?.preferences.preferences === true,
    bannerOpen,
    preferencesOpen,
    acceptAll: () => apply(true),
    rejectOptional: () => apply(false),
    savePreferences: apply,
    openPreferences: () => setPreferencesOpen(true),
    closePreferences: () => setPreferencesOpen(false),
  }), [apply, bannerOpen, consent, preferencesOpen]);

  return (
    <ConsentContext.Provider value={value}>
      {children}
      {bannerOpen ? (
        <CookieBanner
          onAcceptAll={value.acceptAll}
          onRejectOptional={value.rejectOptional}
          onOpenPreferences={value.openPreferences}
        />
      ) : null}
      <CookiePreferencesDialog />
    </ConsentContext.Provider>
  );
}

export function useConsent(): ConsentContextValue {
  const value = useContext(ConsentContext);
  if (!value) throw new Error('useConsent debe usarse dentro de ConsentProvider.');
  return value;
}
```

`CookieBanner.tsx`:

```tsx
import { Button } from '../components/ui/Button';

export function CookieBanner({
  onAcceptAll,
  onRejectOptional,
  onOpenPreferences,
}: {
  onAcceptAll: () => void;
  onRejectOptional: () => void;
  onOpenPreferences: () => void;
}) {
  return (
    <section
      role="region"
      aria-label="Preferencias de cookies"
      className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-panel/95 px-4 py-4 shadow-card backdrop-blur"
    >
      <div className="mx-auto flex max-w-5xl flex-col gap-3 sm:flex-row sm:items-center">
        <p className="flex-1 text-sm leading-relaxed text-muted">
          Usamos cookies necesarias para tu sesión y, si aceptas, preferencias
          como el tema. Sin publicidad ni seguimiento.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" onClick={onOpenPreferences}>Preferencias</Button>
          <Button variant="secondary" onClick={onRejectOptional}>Solo necesarias</Button>
          <Button onClick={onAcceptAll}>Aceptar todas</Button>
        </div>
      </div>
    </section>
  );
}
```

`CookiePreferencesDialog.tsx`:

```tsx
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { Button } from '../components/ui/Button';
import { Dialog } from '../components/ui/Dialog';
import { useConsent } from './ConsentProvider';

export function CookiePreferencesDialog() {
  const {
    consent, preferencesOpen, preferencesAllowed, closePreferences,
    savePreferences, acceptAll, rejectOptional,
  } = useConsent();
  const [preferences, setPreferences] = useState(preferencesAllowed);

  useEffect(() => {
    if (preferencesOpen) setPreferences(preferencesAllowed);
  }, [preferencesAllowed, preferencesOpen]);

  return (
    <Dialog
      open={preferencesOpen}
      onOpenChange={(open) => { if (!open) closePreferences(); }}
      title="Preferencias de cookies"
      description="Elige qué cookies opcionales permites. Las necesarias no se pueden desactivar."
      footer={
        <>
          <Button variant="ghost" onClick={rejectOptional}>Solo necesarias</Button>
          <Button variant="secondary" onClick={acceptAll}>Aceptar todas</Button>
          <Button onClick={() => savePreferences(preferences)}>Guardar preferencias</Button>
        </>
      }
    >
      <div className="space-y-4 text-sm">
        <div className="rounded-control border border-line p-4">
          <p className="font-semibold text-ink">Necesarias</p>
          <p className="mt-1 text-muted">
            Mantienen tu sesión, tu empresa y tus preferencias de cookies.
            Siempre activas.
          </p>
        </div>
        <label className="flex items-start gap-3 rounded-control border border-line p-4">
          <input
            type="checkbox"
            className="mt-1 h-4 w-4 accent-[var(--brand-primary)]"
            checked={preferences}
            onChange={(event) => setPreferences(event.target.checked)}
          />
          <span>
            <span className="block font-semibold text-ink">Preferencias</span>
            <span className="mt-1 block text-muted">
              Recuerda tu tema elegido. Si lo desactivas, se usa el tema de la
              empresa en cada visita.
            </span>
          </span>
        </label>
        <p className="text-xs text-muted">
          Versión {consent?.version ?? '1.0'} · vigente desde 2026-11-27 ·{' '}
          <Link to="/legal/cookies" className="font-semibold text-brand hover:underline">
            Política de cookies
          </Link>
        </p>
      </div>
    </Dialog>
  );
}
```

- [ ] **Step 5: Montar el provider y adaptar el tema**

En `providers.tsx`, envolver todo con `ConsentProvider`:

```tsx
import { ConsentProvider } from '../consent/ConsentProvider';
...
  return (
    <QueryClientProvider client={client}>
      <ConsentProvider>
        <AuthProvider gateway={gateway} store={store} runtime={runtime}>
          <ThemeHost>
            <BrandThemeSync />
            {children ?? <RouterProvider router={router} />}
          </ThemeHost>
        </AuthProvider>
      </ConsentProvider>
    </QueryClientProvider>
  );
```

En `ThemeProvider.tsx`:

```tsx
import { useConsent } from '../consent/ConsentProvider';
import { THEME_KEY } from '../consent/consentStore';

export function ThemeProvider({ children, companyMode = 'light' }: {
  children: ReactNode;
  companyMode?: ThemeMode;
}) {
  const { preferencesAllowed } = useConsent();
  const [preference, setPreference] = useState<ThemeMode | null>(() =>
    preferencesAllowed ? readPreference() : null,
  );

  useEffect(() => {
    if (!preferencesAllowed) setPreference(null);
  }, [preferencesAllowed]);

  const mode = preference ?? companyMode;

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = mode;
    root.classList.toggle('dark', mode === 'dark');
    root.style.colorScheme = mode;
  }, [mode]);

  const setMode = useCallback((next: ThemeMode) => {
    if (preferencesAllowed) sessionStorage.setItem(THEME_KEY, next);
    setPreference(next);
  }, [preferencesAllowed]);
  ...
}
```

Usar `THEME_KEY` también en `readPreference()` y eliminar la constante local `STORAGE_KEY`.

- [ ] **Step 6: Correr tests**

Run: `cd web && npx vitest run src/consent && npx tsc --noEmit && npm run lint`
Expected: PASS y lint limpio.

- [ ] **Step 7: Checkpoint**

Reportar. Sin commit.

---

### Task 10: Layout legal, cuatro documentos, rutas y pie público

**Files:**
- Create: `web/src/features/legal/legalContent.ts`, `LegalLayout.tsx`, `LegalDocumentPage.tsx`, `LegalDocumentPage.test.tsx`
- Create: `web/src/features/public/PublicHeader.tsx`, `PublicFooter.tsx`
- Modify: `web/src/app/router.tsx:35-38`

**Interfaces:**
- Consumes: `publicAccountsApi.legal()`, `queryKeys.publicLegal()`, `useConsent().openPreferences`.
- Produces:
  - `LegalDocumentPage` con prop `kind: 'terminos' | 'privacidad' | 'cookies' | 'reembolsos'`.
  - `PublicHeader({ action? })`, `PublicFooter()` reutilizables por login y precios.
  - Rutas públicas `/legal/terminos`, `/legal/privacidad`, `/legal/cookies`, `/legal/reembolsos`.

- [ ] **Step 1: Escribir test de página legal**

`web/src/features/legal/LegalDocumentPage.test.tsx`:

```tsx
import { render, screen } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it } from 'vitest';

import { ConsentProvider } from '../../consent/ConsentProvider';
import { server } from '../../test/server';
import { LegalDocumentPage } from './LegalDocumentPage';

const payload = {
  legal_name: 'AGENDA SpA', tax_id: '76.123.456-7',
  address: 'Av. Siempre Viva 742', contact_email: 'legal@agenda.cl', phone: '+56 9 1111 2222',
  terms_version: '1.0', privacy_version: '1.0', cookie_version: '1.0',
  effective_date: '2026-11-27', updated_at: null, complete: true,
};

function renderPage(kind: 'terminos' | 'privacidad' = 'terminos') {
  return render(
    <ConsentProvider>
      <MemoryRouter initialEntries={[`/legal/${kind}`]}>
        <Routes><Route path="/legal/:kind" element={<LegalDocumentPage kind={kind} />} /></Routes>
      </MemoryRouter>
    </ConsentProvider>,
  );
}

describe('LegalDocumentPage', () => {
  it('renders identity, version and terms sections', async () => {
    server.use(http.get('*/api/v1/public/legal/', () => HttpResponse.json(payload)));
    renderPage('terminos');
    expect(await screen.findByText('AGENDA SpA')).toBeInTheDocument();
    expect(screen.getByText(/Versión 1\.0/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Uso aceptable' })).toBeInTheDocument();
  });

  it('keeps the document readable if identity fails', async () => {
    server.use(http.get('*/api/v1/public/legal/', () => HttpResponse.json({}, { status: 500 })));
    renderPage('privacidad');
    expect(await screen.findByText('No pudimos cargar los datos del responsable.')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Datos que tratamos' })).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd web && npx vitest run src/features/legal`
Expected: FAIL — archivos no existen.

- [ ] **Step 3: Crear contenido legal estructurado**

`legalContent.ts` define:

```ts
export type LegalKind = 'terminos' | 'privacidad' | 'cookies' | 'reembolsos';

export type LegalSection = { heading: string; paragraphs: string[]; table?: Array<[string, string, string, string]> };
export type LegalDoc = { slug: string; title: string; intro: string; sections: LegalSection[] };

export const LEGAL_DOCS: Record<LegalKind, LegalDoc> = { ... };
```

Contenido obligatorio por documento (redactar en español de Chile, con esta estructura):

**Términos de uso** — secciones: `Quiénes somos`, `Tu cuenta`, `Uso aceptable`, `Planes y pagos`, `Prueba y disponibilidad`, `Datos de tus clientes`, `Propiedad intelectual`, `Suspensión y término`, `Cambios`, `Ley aplicable`. Cláusulas obligatorias: precios en CLP publicados en `/precios`; cobro procesado por Mercado Pago y AGENDA no almacena datos de tarjeta; renovación automática y cancelación desde Facturación; la empresa es responsable de los datos de sus clientes y AGENDA actúa como encargado; ley chilena.

**Política de privacidad** — secciones: `Responsable`, `Datos que tratamos`, `Para qué usamos tus datos`, `Base de licitud`, `Encargados y transferencias`, `Cuánto tiempo conservamos`, `Tus derechos`, `Seguridad`, `Cookies`, `Si eres cliente de una empresa que usa AGENDA`, `Menores de edad`, `Cambios`. Cláusulas obligatorias: encargados Mercado Pago (pagos), Render (alojamiento) y proveedor SMTP (correos); conservación 90 días tras el cierre salvo facturación, que se conserva 6 años; derechos de acceso, rectificación, cancelación, oposición y portabilidad escribiendo a `contact_email`; si eres cliente final, la empresa que usa AGENDA es responsable y puedes dirigirte a ella.

**Política de cookies** — secciones: `Qué son`, `Qué categorías usamos`, `Cookies y almacenamiento que usamos`, `Cómo cambiar tus preferencias`, `Duración`, `Contacto`. Tabla exacta: `agenda.web.refresh` (necesaria, sessionStorage, renueva la sesión), `agenda.web.session` (necesaria, localStorage, sesión y empresa activa), `agenda.consent.v1` (necesaria, localStorage, preferencias de cookies), `agenda.web.theme` (preferencias, sessionStorage, tema elegido), `agenda.booking.notice.v1` (necesaria, localStorage, aviso de cookies de reserva). Sin publicidad ni seguimiento.

**Política de reembolsos** — secciones: `Alcance`, `Sin reembolso por uso voluntario`, `Errores de cobro`, `Cómo solicitarlo`, `Derechos del consumidor`, `Contacto`. Cláusulas obligatorias: no se reembolsan períodos iniciados por decisión del cliente, pero puede cancelar para no renovar; se reembolsan cobros duplicados, montos incorrectos y cobros posteriores a una cancelación confirmada; solicitud a `contact_email` con empresa, RUT, fecha y comprobante; respuesta en máximo 10 días hábiles; nada limita los derechos de la Ley 19.496.

Cada documento declara `slug`, `title` y una intro de una frase.

- [ ] **Step 4: Implementar layout, página y pie público**

`LegalLayout.tsx`: header con `PublicHeader`, contenedor `mx-auto max-w-3xl px-6 py-10`, bloque de identidad con `legal_name`, RUT, dirección, correo y teléfono (solo campos no vacíos), línea `Versión {version} · Vigente desde {effective_date}`, y `PublicFooter`. Clase `print:hidden` en header, nav y footer. Si `legalQuery.isError`, mostrar texto `No pudimos cargar los datos del responsable.` con botón `Reintentar`; el documento sigue renderizado.

`LegalDocumentPage.tsx`: mapea `LEGAL_DOCS[kind].sections` a `<section>` con `<h2>` y párrafos; en cookies renderiza la tabla con `<table>` y `<caption class="sr-only">`. Incluye un enlace “Preferencias de cookies” que llama a `openPreferences()`.

`PublicHeader.tsx`:

```tsx
import { Link } from 'react-router-dom';

export function PublicHeader({ action }: { action?: { label: string; to: string } }) {
  return (
    <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-6">
      <Link to="/precios" className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-[0.2em] text-muted">
        <span className="h-1 w-6 rounded-full bg-brand" aria-hidden="true" />
        AGENDA
      </Link>
      {action ? (
        <Link to={action.to} className="text-sm font-semibold text-ink hover:underline">
          {action.label}
        </Link>
      ) : null}
    </header>
  );
}
```

`PublicFooter.tsx`:

```tsx
import { Link } from 'react-router-dom';

import { useConsent } from '../../consent/ConsentProvider';

export function PublicFooter() {
  const { openPreferences } = useConsent();
  return (
    <footer className="mt-16 border-t border-line/70 py-8 print:hidden">
      <div className="mx-auto flex max-w-6xl flex-col gap-3 px-6 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
        <p>© 2026 AGENDA · Hecho en Chile</p>
        <nav aria-label="Legal" className="flex flex-wrap gap-4">
          <Link to="/legal/terminos" className="hover:text-ink">Términos</Link>
          <Link to="/legal/privacidad" className="hover:text-ink">Privacidad</Link>
          <Link to="/legal/cookies" className="hover:text-ink">Cookies</Link>
          <Link to="/legal/reembolsos" className="hover:text-ink">Reembolsos</Link>
          <button type="button" onClick={openPreferences} className="hover:text-ink">
            Preferencias de cookies
          </button>
        </nav>
      </div>
    </footer>
  );
}
```

Rutas en `router.tsx`:

```tsx
  { path: '/legal/terminos', element: <LegalDocumentPage kind="terminos" /> },
  { path: '/legal/privacidad', element: <LegalDocumentPage kind="privacidad" /> },
  { path: '/legal/cookies', element: <LegalDocumentPage kind="cookies" /> },
  { path: '/legal/reembolsos', element: <LegalDocumentPage kind="reembolsos" /> },
```

- [ ] **Step 5: Correr tests, build y lint**

Run: `cd web && npx vitest run src/features/legal && npx tsc --noEmit && npm run lint`
Expected: PASS.

- [ ] **Step 6: Checkpoint**

Reportar. Sin commit.

---

### Task 11: Accesos a preferencias de cookies en panel y consola SaaS

**Files:**
- Modify: `web/src/app/AppLayout.tsx:115-149`
- Modify: `web/src/features/saas/SaasAdminLayout.tsx`
- Modify: `web/src/styles.css` (`.footer-links` opcional si se requiere)

**Interfaces:**
- Consumes: `useConsent().openPreferences`.
- Produces: enlace “Preferencias de cookies” en el pie del panel autenticado y en la consola SaaS, además del pie público.

- [ ] **Step 1: Agregar enlace en el panel**

En `AppLayout`, importar `useConsent` y, antes del cierre del bloque de usuario, agregar:

```tsx
          <button
            type="button"
            onClick={openPreferences}
            className="mt-1 block px-1 text-left text-xs font-semibold text-brand hover:underline"
          >
            Preferencias de cookies
          </button>
```

Añadir junto a los otros enlaces legales:

```tsx
          <NavLink to="/legal/terminos" className="mt-1 block px-1 text-xs font-semibold text-brand hover:underline">
            Términos y privacidad
          </NavLink>
```

- [ ] **Step 2: Agregar enlace en consola SaaS**

En `SaasAdminLayout`, importar `useConsent` y colocar bajo el correo del usuario:

```tsx
          <button
            type="button"
            onClick={openPreferences}
            className="text-xs font-semibold text-brand hover:underline"
          >
            Preferencias de cookies
          </button>
```

- [ ] **Step 3: Verificar**

Run: `cd web && npx tsc --noEmit && npm run lint && npx vitest run`
Expected: PASS.

- [ ] **Step 4: Checkpoint de fase**

Run: `cd web && npm run build`
Expected: build correcto.

Reportar. Sin commit.

---

# Fase 3 — Rediseño público y consola SaaS legal

### Task 12: Rediseño del login con panel de marca

**Files:**
- Create: `web/src/features/public/LoginBrandPanel.tsx`
- Modify: `web/src/features/auth/LoginPage.tsx`
- Modify: `web/src/styles.css`
- Modify: `web/e2e/auth.spec.ts:41`, `web/e2e/members.spec.ts:33` (el título cambia de “Panel del operador” a “Bienvenido de nuevo”)

**Interfaces:**
- Consumes: `PublicFooter`, `LoginBrandPanel`, `useConsent` (solo para el pie).
- Produces: layout de dos columnas desde `lg`, panel oscuro fijo, formulario intacto con los mismos redirects.

- [ ] **Step 1: Implementar el panel de marca**

`LoginBrandPanel.tsx` (sin lógica; solo presentación, `aria-hidden` en la tarjeta de muestra):

```tsx
const BULLETS = [
  'Reservas y agenda en tiempo real',
  'Clientes, equipo y permisos',
  'Cobros y facturación claros',
];

export function LoginBrandPanel() {
  return (
    <aside className="login-brand-panel relative hidden overflow-hidden p-12 lg:flex lg:flex-col lg:justify-between">
      <div>
        <p className="text-[10px] font-bold uppercase tracking-[0.28em] text-white/70">AGENDA</p>
        <h2 className="mt-6 max-w-md text-4xl font-extrabold leading-tight tracking-tight text-white">
          Tu agenda, en orden.
        </h2>
        <p className="mt-4 max-w-sm text-sm leading-relaxed text-white/70">
          Reservas, clientes, equipo y cobros en un solo lugar.
        </p>
        <ul className="mt-8 space-y-3">
          {BULLETS.map((item) => (
            <li key={item} className="flex items-center gap-3 text-sm text-white/85">
              <svg viewBox="0 0 20 20" aria-hidden="true" className="h-4 w-4 shrink-0 fill-none stroke-current">
                <path d="M4 10.5 8 14l8-8" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              {item}
            </li>
          ))}
        </ul>
      </div>
      <div aria-hidden="true" className="mt-12 max-w-sm rounded-card border border-white/10 bg-white/5 p-4 backdrop-blur">
        <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-white/50">Hoy</p>
        <div className="mt-2 flex items-center justify-between gap-3">
          <div>
            <p className="text-sm font-bold text-white">10:30 · Ana Pérez</p>
            <p className="text-xs text-white/60">Corte de pelo · Confirmada</p>
          </div>
          <span className="rounded-full bg-emerald-400/15 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-emerald-300">
            Lista
          </span>
        </div>
      </div>
      <p className="mt-8 text-[11px] font-medium text-white/50">Acceso seguro · Datos protegidos</p>
    </aside>
  );
}
```

- [ ] **Step 2: Rehacer `LoginPage`**

Mantener schema, `onSubmit` y el `useEffect` de redirects sin cambios. Reemplazar el `return` por:

```tsx
  return (
    <main className="flex min-h-screen flex-col bg-surface">
      <div className="grid flex-1 lg:grid-cols-[52%_48%]">
        <LoginBrandPanel />
        <section className="flex flex-col justify-center px-6 py-10 sm:px-10 lg:px-14">
          <div className="mx-auto w-full max-w-md">
            <div className="lg:hidden">
              <div className="login-brand-panel -mx-6 -mt-10 mb-8 px-6 py-10 text-white">
                <p className="text-[10px] font-bold uppercase tracking-[0.24em] text-white/70">AGENDA</p>
                <h2 className="mt-3 text-2xl font-extrabold tracking-tight">Tu agenda, en orden.</h2>
              </div>
            </div>
            <span className="block h-1 w-10 rounded-full bg-brand" aria-hidden="true" />
            <h1 className="mt-4 text-3xl font-extrabold tracking-tight text-ink">Bienvenido de nuevo</h1>
            <p className="mt-1.5 text-sm text-muted">Accede con tu cuenta de la empresa.</p>

            <form className="mt-6 space-y-4" onSubmit={handleSubmit(onSubmit)} noValidate>
              {submitError ?? authError ? (
                <ErrorBanner message={submitError ?? authError ?? ''} />
              ) : null}
              <Field label="Correo" htmlFor="login-email" error={errors.email?.message}>
                <Input id="login-email" type="email" autoComplete="email" {...register('email')} />
              </Field>
              <Field label="Contraseña" htmlFor="login-password" error={errors.password?.message}>
                <Input id="login-password" type="password" autoComplete="current-password" {...register('password')} />
              </Field>
              <Button type="submit" loading={isSubmitting} loadingLabel="Entrando…" className="w-full">
                Entrar
              </Button>
            </form>

            <p className="mt-4 text-center text-sm text-muted">
              ¿Aún no tienes cuenta?{' '}
              <Link to="/precios" className="font-medium text-brand hover:underline">Ver planes</Link>
            </p>
          </div>
        </section>
      </div>
      <PublicFooter />
    </main>
  );
```

- [ ] **Step 3: Agregar CSS del panel**

En `styles.css`, dentro de `@layer components`:

```css
  .login-brand-panel {
    background:
      radial-gradient(520px 280px at 18% 12%, color-mix(in srgb, var(--brand-primary) 22%, transparent), transparent 70%),
      radial-gradient(420px 240px at 85% 85%, rgba(56, 189, 248, 0.16), transparent 70%),
      linear-gradient(160deg, #0b1120 0%, #111827 55%, #1f2937 100%);
    color: #f8fafc;
  }
```

- [ ] **Step 4: Actualizar E2E del título del login**

Reemplazar `getByRole('heading', { name: 'Panel del operador' })` por `getByRole('heading', { name: 'Bienvenido de nuevo' })` en `e2e/auth.spec.ts` y `e2e/members.spec.ts`. Buscar otras referencias:

Run: `cd web && grep -rn "Panel del operador" e2e src`
Expected: sin resultados.

Run: `cd web && npx playwright test e2e/auth.spec.ts`
Expected: PASS (requiere backend y web levantados según `e2e/global-setup.ts`; si no se puede levantar, registrar que no se ejecutó).

- [ ] **Step 5: Verificar en navegador (claro y oscuro)**

Run: `cd web && npm run dev` y abrir `http://127.0.0.1:5173/login`.
Verificar: dos columnas ≥1024px, panel oscuro con halos, tarjeta de muestra, formulario operable, redirect correcto, footer legal, tema oscuro sin textos ilegibles. Captura DOM si el navegador headless no permite screenshot.

- [ ] **Step 6: Checkpoint**

Reportar. Sin commit.

---

### Task 13: Rediseño de `/precios` con hero y FAQ

**Files:**
- Modify: `web/src/features/public/PublicPricingPage.tsx`
- Modify: `web/src/styles.css`

**Interfaces:**
- Consumes: `PublicHeader`, `PublicFooter`, datos de planes existentes.
- Produces: hero oscuro con dos halos rojos, sellos de confianza, tarjetas con checklist y cinta “Recomendado” solo con 3 planes, FAQ nativo `<details>`.

- [ ] **Step 1: Reescribir la página**

Mantener `useQuery`, `selected`, `SignupDialog`. Estructura:

```tsx
const SEALS = ['Mercado Pago', 'Datos protegidos', 'Sin permanencia'];

const FAQ = [
  ['¿Cuánto dura la prueba?', 'Cada plan indica sus días de prueba. Al terminar, debes registrar un método de pago para mantener el acceso.'],
  ['¿Cuándo se cobra?', 'El primer cobro ocurre al activar tu método de pago. Luego se renueva automáticamente según el período del plan.'],
  ['¿Puedo cancelar?', 'Sí. Cancela desde Facturación y mantienes el acceso hasta el final del período ya pagado.'],
  ['¿AGENDA guarda mi tarjeta?', 'No. El cobro lo procesa Mercado Pago; AGENDA solo guarda la marca, los últimos 4 dígitos y el correo del pagador.'],
];
```

Render:

```tsx
  return (
    <main className="min-h-screen bg-surface">
      <PublicHeader action={{ label: 'Ya tengo cuenta', to: '/login' }} />

      <section className="public-hero mx-auto max-w-6xl rounded-card px-6 py-14 sm:px-10">
        <p className="text-[11px] font-bold uppercase tracking-[0.2em] text-white/60">Planes</p>
        <h1 className="mt-3 max-w-2xl text-4xl font-extrabold tracking-tight sm:text-5xl">
          Agenda para tu negocio
        </h1>
        <p className="mt-4 max-w-xl text-sm leading-relaxed text-white/75">
          Reservas, clientes, equipo, inventario y reportes en un solo panel.
          Elige un plan y activa tu cuenta desde tu correo.
        </p>
        <ul className="mt-8 flex flex-wrap gap-2">
          {SEALS.map((seal) => (
            <li key={seal} className="rounded-full border border-white/15 bg-white/10 px-3 py-1 text-[11px] font-semibold text-white/80">
              {seal}
            </li>
          ))}
        </ul>
      </section>

      <section className="mx-auto max-w-6xl px-6 py-10">
        {plansQuery.isError ? <ErrorBanner message="No pudimos cargar los planes. Recarga la página." /> :
         plansQuery.isLoading ? <Skeleton rows={6} /> :
         plans.length === 0 ? <EmptyState title="Pronto habrá planes disponibles" description="Estamos preparando la contratación en línea." /> : (
          <div className="grid gap-4 md:grid-cols-3">
            {plans.map((plan, index) => {
              const recommended = plans.length === 3 && index === 1;
              return (
                <article key={plan.id} className={`relative flex flex-col rounded-card border bg-panel p-6 shadow-card ${recommended ? 'border-brand' : 'border-line'}`}>
                  {recommended ? (
                    <span className="absolute -top-3 left-6 rounded-full bg-brand px-3 py-1 text-[10px] font-bold uppercase tracking-wide text-brand-fg">
                      Recomendado
                    </span>
                  ) : null}
                  <h2 className="text-lg font-extrabold tracking-tight text-ink">{plan.name}</h2>
                  <p className="mt-1 text-sm text-muted">{plan.description}</p>
                  <p className="mt-5 text-3xl font-extrabold tracking-tight text-ink">
                    {formatAmount(plan)}
                    <span className="text-sm font-medium text-muted"> / {PERIOD_LABEL[plan.billing_period] ?? plan.billing_period}</span>
                  </p>
                  <p className="mt-1 text-[11px] font-bold uppercase tracking-[0.12em] text-muted">
                    {plan.trial_days} días de prueba
                  </p>
                  <ul className="mt-4 flex-1 space-y-2 text-sm text-ink">
                    {featureSummary(plan).split('·').map((item) => item.trim()).filter(Boolean).map((item) => (
                      <li key={item} className="flex gap-2">
                        <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-brand" aria-hidden="true" />
                        {item}
                      </li>
                    ))}
                  </ul>
                  <Button className="mt-6 w-full" onClick={() => setSelected(plan)}>Contratar</Button>
                </article>
              );
            })}
          </div>
        )}
      </section>

      <section className="mx-auto max-w-3xl px-6 pb-4">
        <h2 className="text-xl font-extrabold tracking-tight text-ink">Preguntas frecuentes</h2>
        <div className="mt-4 divide-y divide-line rounded-card border border-line bg-panel">
          {FAQ.map(([question, answer]) => (
            <details key={question} className="group px-5 py-4">
              <summary className="cursor-pointer list-none text-sm font-semibold text-ink marker:content-none">
                {question}
              </summary>
              <p className="mt-2 text-sm leading-relaxed text-muted">{answer}</p>
            </details>
          ))}
        </div>
      </section>

      <PublicFooter />
      <SignupDialog plan={selected} onOpenChange={(open) => { if (!open) setSelected(null); }} />
    </main>
  );
```

- [ ] **Step 2: CSS del hero**

En `styles.css`, `@layer components`:

```css
  .public-hero {
    margin-top: 1.5rem;
    background:
      radial-gradient(600px 260px at 12% 0%, color-mix(in srgb, var(--brand-primary) 24%, transparent), transparent 70%),
      radial-gradient(460px 220px at 78% 20%, rgba(248, 113, 113, 0.16), transparent 70%),
      linear-gradient(135deg, #0b1120 0%, #111827 55%, #1f2937 100%);
    color: #f8fafc;
    box-shadow: 0 30px 80px -40px rgb(15 23 42 / 0.55);
  }
```

- [ ] **Step 3: Verificar en navegador**

`/precios` en claro y oscuro, 3 planes → cinta en el segundo; con 1–2 planes no aparece. FAQ abre/cierra. `Contratar` abre diálogo.

- [ ] **Step 4: Checkpoint**

Reportar. Sin commit.

---

### Task 14: Diálogo de alta ampliado con consentimiento

**Files:**
- Modify: `web/src/features/public/SignupDialog.tsx`
- Modify: `web/src/components/ui/Dialog.tsx` (agregar `widthClass` opcional)
- Modify: `web/src/features/public/SignupDialog.test.tsx` (crear si no existe)
- Modify: `web/src/api/types.ts` (`RegisterCompanyInput.consent` ya en Task 8)

**Interfaces:**
- Produces: diálogo `max-w-2xl` con resumen del plan, consentimiento obligatorio (`id="signup-consent"`), nota de seguridad, pasos posteriores; envía `consent: true`.

- [ ] **Step 1: Escribir test del consentimiento**

`web/src/features/public/SignupDialog.test.tsx`:

```tsx
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';

import { ConsentProvider } from '../../consent/ConsentProvider';
import { server } from '../../test/server';
import { SignupDialog } from './SignupDialog';

const plan = {
  id: 'p1', code: 'starter', name: 'Starter', description: 'Para empezar',
  price: '9990', currency: 'CLP', billing_period: 'monthly', trial_days: 14,
  features: {}, limits: {},
} as never;

describe('SignupDialog', () => {
  it('blocks submit until consent is checked', async () => {
    const user = userEvent.setup();
    render(
      <ConsentProvider>
        <MemoryRouter>
          <SignupDialog plan={plan} onOpenChange={() => {}} />
        </MemoryRouter>
      </ConsentProvider>,
    );
    await user.type(screen.getByLabelText('Nombre de la empresa'), 'Estudio Uno');
    await user.type(screen.getByLabelText('Correo'), 'uno@example.com');
    await user.type(screen.getByLabelText('Contraseña'), 'Strong-Horse-Battery-483!');
    await user.click(screen.getByRole('button', { name: 'Crear cuenta' }));

    expect(await screen.findByText('Debes aceptar los términos y la política de privacidad.')).toBeInTheDocument();
  });

  it('sends consent true when checked', async () => {
    const user = userEvent.setup();
    let received: Record<string, unknown> | null = null;
    server.use(
      http.post('*/api/v1/auth/register-company/', async ({ request }) => {
        received = await request.json() as Record<string, unknown>;
        return HttpResponse.json({ email: 'uno@example.com', company_name: 'Estudio Uno' }, { status: 201 });
      }),
    );
    render(
      <ConsentProvider>
        <MemoryRouter>
          <SignupDialog plan={plan} onOpenChange={() => {}} />
        </MemoryRouter>
      </ConsentProvider>,
    );
    await user.type(screen.getByLabelText('Nombre de la empresa'), 'Estudio Uno');
    await user.type(screen.getByLabelText('Correo'), 'uno@example.com');
    await user.type(screen.getByLabelText('Contraseña'), 'Strong-Horse-Battery-483!');
    await user.click(screen.getByLabelText(/Acepto los términos de uso/));
    await user.click(screen.getByRole('button', { name: 'Crear cuenta' }));

    expect(await screen.findByText('Revisa tu correo')).toBeInTheDocument();
    expect(received?.consent).toBe(true);
  });
});
```

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd web && npx vitest run src/features/public/SignupDialog.test.tsx`
Expected: FAIL — no existe checkbox ni error.

- [ ] **Step 3: Implementar**

Primero, permitir ancho personalizado en `Dialog` sin alterar los diálogos existentes:

```tsx
type DialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  footer?: ReactNode;
  wide?: boolean;
  widthClass?: string;
  children: ReactNode;
};
```

En el `className` del contenido:

```tsx
className={`fixed left-1/2 top-1/2 z-50 max-h-[90vh] w-[92vw] ${widthClass ?? (wide ? 'max-w-4xl' : 'max-w-lg')} -translate-x-1/2 ...`}
```

`SignupDialog` usa `widthClass="max-w-2xl"`.

Schema:

```ts
  consent: z.boolean().refine((value) => value, {
    message: 'Debes aceptar los términos y la política de privacidad.',
  }),
```

`defaultValues` agrega `consent: false`; `reset()` también.

En `onSubmit`, enviar `consent: true`.

`Dialog` con `widthClass="max-w-2xl"`, título `Contratar plan ${plan?.name ?? ''}`. Cuerpo:

```tsx
        <form className="space-y-5" onSubmit={handleSubmit(onSubmit)} noValidate>
          {submitError ? <ErrorBanner message={submitError} /> : null}
          <div className="rounded-control border border-line bg-surface/60 p-4">
            <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-muted">Plan seleccionado</p>
            <p className="mt-1 text-lg font-extrabold text-ink">{plan.name}</p>
            <p className="text-sm text-muted">
              {formatAmount(plan)} / {PERIOD_LABEL[plan.billing_period] ?? plan.billing_period} · {plan.trial_days} días de prueba
            </p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            {/* campos existentes, uno por celda de la grilla */}
          </div>

          <label htmlFor="signup-consent" className="flex items-start gap-3 rounded-control border border-line p-4 text-sm">
            <input id="signup-consent" type="checkbox" className="mt-1 h-4 w-4 accent-[var(--brand-primary)]" {...register('consent')} />
            <span className="text-muted">
              Acepto los <Link to="/legal/terminos" target="_blank" rel="noreferrer noopener" className="font-semibold text-brand hover:underline">términos de uso</Link> y la{' '}
              <Link to="/legal/privacidad" target="_blank" rel="noreferrer noopener" className="font-semibold text-brand hover:underline">política de privacidad</Link>, y autorizo el tratamiento de mis datos para crear y administrar mi cuenta.
            </span>
          </label>
          {errors.consent?.message ? <p role="alert" className="text-sm text-danger">{errors.consent.message}</p> : null}

          <p className="rounded-control bg-surface/60 p-4 text-xs leading-relaxed text-muted">
            Tu contraseña se guarda cifrada. AGENDA nunca ve los datos de tu tarjeta: el cobro lo procesa Mercado Pago.
          </p>

          <Button type="submit" loading={isSubmitting} loadingLabel="Creando cuenta…" className="w-full">Crear cuenta</Button>
        </form>
```

Estados de éxito agregan los pasos:

```tsx
          <ol className="list-decimal space-y-1 pl-5 text-sm text-muted">
            <li>Activa tu cuenta desde el correo.</li>
            <li>Ingresa al panel.</li>
            <li>Registra tu método de pago.</li>
          </ol>
```

Usar `PERIOD_LABEL` local y `formatAmount` de `../saas/planFormat`.

- [ ] **Step 4: Correr tests y build**

Run: `cd web && npx vitest run src/features/public && npx tsc --noEmit && npm run lint`
Expected: PASS.

- [ ] **Step 5: Checkpoint**

Reportar. Sin commit.

---

### Task 15: Página legal en consola SaaS y consentimiento al crear empresa

**Files:**
- Create: `web/src/features/saas/SaasLegalPage.tsx`
- Modify: `web/src/features/saas/SaasAdminLayout.tsx`, `web/src/app/router.tsx:54-57`
- Modify: `web/src/features/saas/SaasCompanyFormDialog.tsx` (consentimiento)
- Modify: `web/src/features/saas/SaasCompaniesPage.tsx` (paso `consent` en payload)

**Interfaces:**
- Consumes: `saasApi.getLegal/updateLegal`, `queryKeys.saasLegal`, `SaasCompanyCreateInput.consent`.
- Produces: pestaña “Legal”, formulario de datos del responsable con guardado y checklist de completitud; alta SaaS envía `consent: true`.

- [ ] **Step 1: Implementar `SaasLegalPage`**

Usar `useQuery`/`useMutation` y `useQueryClient`:

```tsx
export function SaasLegalPage() {
  const queryClient = useQueryClient();
  const legalQuery = useQuery({ queryKey: queryKeys.saasLegal(), queryFn: () => saasApi.getLegal() });
  const [saved, setSaved] = useState(false);
  const {
    register, handleSubmit, reset,
    formState: { errors, isSubmitting },
  } = useForm<SaasLegalProfile>({
    resolver: zodResolver(schema),
    values: legalQuery.data,
  });
  const mutation = useMutation({
    mutationFn: (values: SaasLegalProfile) => saasApi.updateLegal(values),
    onSuccess: (profile) => {
      queryClient.setQueryData(queryKeys.saasLegal(), profile);
      setSaved(true);
      reset(profile);
    },
  });
  ...
}
```

Schema zod: `legal_name` mín. 1 (`Indica la razón social.`), `tax_id` máx. 20, `address` máx. 240, `contact_email` email u vacío, `phone` máx. 32.

Contenido: encabezado “Datos legales del responsable”, aviso ámbar si `!profile.tax_id || !profile.contact_email` (“Información de contacto pendiente: completa RUT y correo para publicar los documentos”), campos, botón “Guardar cambios”, texto “Guardado” con `updated_at`, y checklist con enlaces de vista previa `/legal/terminos|privacidad|cookies|reembolsos`.

Ruta en `router.tsx` dentro de `/saas`:

```tsx
      { path: 'legal', element: <SaasLegalPage /> },
```

Pestaña en `SaasAdminLayout`:

```tsx
        <NavLink to="/saas/legal" className={...}>Legal</NavLink>
```

- [ ] **Step 2: Consentimiento en alta SaaS**

En `SaasCompanyFormDialog`, agregar al schema `consent: z.literal(true, { message: 'Debes declarar que cuentas con la autorización del cliente.' })` y un checkbox con `id="saas-consent"`:

```tsx
        <label htmlFor="saas-consent" className="flex items-start gap-3 rounded-control border border-line p-4 text-sm">
          <input id="saas-consent" type="checkbox" className="mt-1 h-4 w-4 accent-[var(--brand-primary)]" {...register('consent')} />
          <span className="text-muted">
            Declaro contar con la autorización del cliente para crear su empresa y tratar los datos de su cuenta.
          </span>
        </label>
```

Asegurar `consent: true` en el payload que llega a `saasApi.createCompany`.

- [ ] **Step 3: Verificar**

Run: `cd web && npx tsc --noEmit && npm run lint && npx vitest run`
Expected: PASS.

- [ ] **Step 4: Verificación en navegador**

Con superadmin local: `/saas/legal` carga, guarda datos y muestra checklist; crear empresa sin marcar consentimiento bloquea el envío con el mensaje exacto.

- [ ] **Step 5: Checkpoint de fase**

Run: `cd web && npm run build`
Expected: build correcto. Reportar. Sin commit.

---

# Fase 4 — Reserva pública y app móvil

### Task 16: Consentimiento, pie legal y aviso de cookies en la página de reservas

**Files:**
- Modify: `backend/apps/bookings/public_page.py` (contexto `web_base_url`)
- Modify: `backend/templates/public/booking.html`
- Modify: `backend/static/public/booking.js`
- Modify: `backend/static/public/booking.css`
- Modify: `backend/apps/bookings/tests/test_public_page.py`

**Interfaces:**
- Produces:
  - `<main id="booking-app" data-web-base-url="...">`.
  - Checkbox `#booking-consent` obligatorio; `booking.js` envía `consent` y muestra el error 400 enfocando el checkbox.
  - Pie con enlaces legales y botón de preferencias; aviso de cookies con `localStorage['agenda.booking.notice.v1'] = '1'`.

- [ ] **Step 1: Test de la página**

En `test_public_page.py` agregar:

```python
    def test_booking_page_includes_legal_links_and_web_base(self):
        response = self.client.get(f"/b/{self.company.slug}/")
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn('data-web-base-url="http://127.0.0.1:5173"', html)
        self.assertIn('id="booking-consent"', html)
        self.assertIn('/legal/terminos', html)
        self.assertIn('/legal/cookies', html)
```

(Usar el `setUp` y empresa ya existentes en ese archivo.)

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.bookings.tests.test_public_page -v 2`
Expected: FAIL por atributos ausentes.

- [ ] **Step 3: Contexto y plantilla**

En `PublicBookingPageView`, agregar al contexto:

```python
            "web_base_url": settings.AGENDA_WEB_BASE_URL,
```

(Importar `from django.conf import settings` si no está.)

En `booking.html`, atributo del `<main>`:

```html
        data-web-base-url="{{ web_base_url }}"
```

Antes del botón de envío del formulario de contacto:

```html
          <label class="consent" for="booking-consent">
            <input id="booking-consent" type="checkbox" />
            <span>
              Acepto los <a href="{{ web_base_url }}/legal/terminos" target="_blank" rel="noreferrer noopener">términos</a>
              y la <a href="{{ web_base_url }}/legal/privacidad" target="_blank" rel="noreferrer noopener">política de privacidad</a>
              y autorizo a {{ branding.display_name }} a usar mis datos para gestionar esta reserva.
            </span>
          </label>
```

Pie:

```html
  <footer class="footer">
    <span>Reservas en línea · {{ branding.display_name }}</span>
    <nav class="footer-links" aria-label="Legal">
      <a href="{{ web_base_url }}/legal/terminos" target="_blank" rel="noreferrer noopener">Términos</a>
      <a href="{{ web_base_url }}/legal/privacidad" target="_blank" rel="noreferrer noopener">Privacidad</a>
      <a href="{{ web_base_url }}/legal/cookies" target="_blank" rel="noreferrer noopener">Cookies</a>
      <a href="{{ web_base_url }}/legal/reembolsos" target="_blank" rel="noreferrer noopener">Reembolsos</a>
      <button type="button" id="booking-cookie-preferences">Preferencias de cookies</button>
    </nav>
  </footer>
  <div id="cookie-notice" class="cookie-notice" hidden>
    <p>Usamos solo cookies necesarias para procesar tu reserva. Sin publicidad ni seguimiento.</p>
    <button type="button" id="cookie-notice-accept">Entendido</button>
  </div>
```

- [ ] **Step 4: JS**

En `booking.js`, junto al resto de constantes `$('...')` al inicio:

```js
  const consentBox = $('booking-consent');
  const webBaseUrl = root.dataset.webBaseUrl || '';
```

En el objeto `payload` del submit, agregar:

```js
      consent: Boolean(consentBox?.checked),
```

En el submit, después de la validación de nombre y correo:

```js
    if (consentBox && !consentBox.checked) {
      showError(formError, 'Debes aceptar los términos y la política de privacidad.');
      consentBox.focus();
      return;
    }
```

No hay manejo de errores nuevo: el `if (!response.ok) throw new Error(firstError(body, ...))` existente ya muestra el mensaje del serializer (`Debes aceptar los términos y la política de privacidad.`).

Aviso de cookies:

```js
  const notice = $('cookie-notice');
  if (notice && localStorage.getItem('agenda.booking.notice.v1') !== '1') {
    notice.hidden = false;
  }
  $('cookie-notice-accept')?.addEventListener('click', () => {
    localStorage.setItem('agenda.booking.notice.v1', '1');
    if (notice) notice.hidden = true;
  });
  $('booking-cookie-preferences')?.addEventListener('click', () => {
    if (webBaseUrl) window.open(`${webBaseUrl}/legal/cookies`, '_blank', 'noopener');
  });
```

- [ ] **Step 5: CSS**

Agregar a `booking.css`:

```css
.consent { display: flex; gap: 0.65rem; align-items: flex-start; font-size: 0.85rem; line-height: 1.45; margin: 1rem 0; }
.consent input { margin-top: 0.2rem; accent-color: var(--primary, #dc2626); }
.footer-links { display: flex; flex-wrap: wrap; gap: 0.9rem; justify-content: center; margin-top: 0.5rem; }
.footer-links a, .footer-links button { color: inherit; font-size: 0.8rem; text-decoration: underline; background: none; border: 0; padding: 0; cursor: pointer; }
.cookie-notice { position: fixed; left: 1rem; right: 1rem; bottom: 1rem; z-index: 20; display: flex; gap: 1rem; align-items: center; justify-content: space-between; padding: 0.85rem 1rem; border-radius: 0.9rem; background: var(--panel, #fff); border: 1px solid var(--line, #e5e7eb); box-shadow: 0 12px 30px rgba(0,0,0,.12); font-size: 0.85rem; }
.cookie-notice[hidden] { display: none; }
```

- [ ] **Step 6: Correr tests**

Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.bookings.tests.test_public_page apps.bookings.tests.test_public_portal -v 1`
Expected: PASS.

- [ ] **Step 7: Verificación manual**

Con el servidor local, abrir la página pública de una empresa demo: checkbox bloquea el envío, el error aparece, el pie tiene 4 enlaces y preferencias, el aviso de cookies desaparece tras “Entendido”. Probar claro y oscuro por empresa.

- [ ] **Step 8: Checkpoint**

Reportar. Sin commit.

---

### Task 17: Flutter — modelo, estado y llamada de aceptación

**Files:**
- Modify: `mobile/lib/data/models.dart`
- Modify: `mobile/lib/state/app_state.dart`
- Create: `mobile/test/bootstrap_legal_test.dart`

**Interfaces:**
- Produces:
  - `Bootstrap.legalAccepted`, `legalTermsVersion`, `legalPrivacyVersion`, `legalLinks` (`Map<String, String>`).
  - `AppState.acceptLegal() -> Future<bool>` que hace POST `/api/v1/legal/accept/` y recarga bootstrap.

- [ ] **Step 1: Test del modelo**

`mobile/test/bootstrap_legal_test.dart`:

```dart
import 'package:agenda_mobile/data/models.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, dynamic> _payload({String? acceptedAt}) => {
  'user': {'email': 'a@example.com'},
  'company': {'name': 'Demo'},
  'membership': {},
  'permissions': [],
  'features': {},
  'modules': {},
  'billing_state': 'usable',
  'subscription': null,
  'branches': [],
  'sync_resources': [],
  'server_time': '',
  'legal': {
    'accepted': acceptedAt != null,
    'terms_version': '1.0',
    'privacy_version': '1.0',
    'accepted_at': acceptedAt,
    'links': {
      'terms': 'http://x/legal/terminos',
      'privacy': 'http://x/legal/privacidad',
      'cookies': 'http://x/legal/cookies',
      'refunds': 'http://x/legal/reembolsos',
    },
  },
};

void main() {
  test('parses legal status from bootstrap', () {
    final pending = Bootstrap.fromJson(_payload());
    expect(pending.legalAccepted, isFalse);
    expect(pending.legalTermsVersion, '1.0');
    expect(pending.legalLinks['privacy'], 'http://x/legal/privacidad');

    final accepted = Bootstrap.fromJson(_payload(acceptedAt: '2026-11-27T12:00:00Z'));
    expect(accepted.legalAccepted, isTrue);
  });

  test('defaults to not accepted when legal block is missing', () {
    final json = _payload()..remove('legal');
    expect(Bootstrap.fromJson(json).legalAccepted, isFalse);
    expect(Bootstrap.fromJson(json).legalLinks, isEmpty);
  });
}
```

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd mobile && flutter test test/bootstrap_legal_test.dart`
Expected: FAIL — getters no existen.

- [ ] **Step 3: Modelo**

En `Bootstrap` agregar `final Map<String, dynamic> legal;` con default `const {}` y en `fromJson`/`toJson`:

```dart
      legal: json['legal'] is Map ? _map(json['legal']) : const {},
```

Getters:

```dart
  bool get legalAccepted => legal['accepted'] == true;
  String get legalTermsVersion => (legal['terms_version'] ?? '1.0').toString();
  String get legalPrivacyVersion => (legal['privacy_version'] ?? '1.0').toString();
  Map<String, String> get legalLinks {
    final raw = legal['links'];
    if (raw is! Map) return const {};
    return raw.map((key, value) => MapEntry('$key', '$value'));
  }
```

- [ ] **Step 4: Estado**

En `app_state.dart`, junto a `refreshBilling`, agregar:

```dart
  Future<bool> acceptLegal() async {
    try {
      await api.postMap('/api/v1/legal/accept/');
      await _loadBootstrap();
      return true;
    } on ApiException catch (error) {
      errorMessage = error.message;
      notifyListeners();
      return false;
    }
  }
```

`_loadBootstrap()` ya refresca `bootstrap` y notifica; no usar `_messageFor` (no existe en este archivo).

- [ ] **Step 5: Correr tests**

Run: `cd mobile && flutter test test/bootstrap_legal_test.dart && flutter analyze`
Expected: PASS y sin issues.

- [ ] **Step 6: Checkpoint**

Reportar. Sin commit.

---

### Task 18: Flutter — pantalla bloqueante de consentimiento

**Files:**
- Create: `mobile/lib/screens/legal_consent_screen.dart`
- Create: `mobile/test/legal_gate_test.dart`
- Modify: `mobile/lib/app.dart:57-75`

**Interfaces:**
- Consumes: `AppState.acceptLegal()`, `Bootstrap.legalLinks`.
- Produces: orden del gate `cambio de clave → activación de cobro → consentimiento → app`.

- [ ] **Step 1: Test del orden del gate**

`mobile/test/legal_gate_test.dart`:

```dart
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:agenda_mobile/app.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/state/app_state.dart';

Bootstrap _bootstrap() => Bootstrap.fromJson({
      'user': {'email': 'owner@example.com'},
      'company': {'name': 'Estudio Aurora'},
      'membership': {'role': 'owner'},
      'permissions': <String>[],
      'features': <String, dynamic>{},
      'modules': <String, dynamic>{},
      'billing_state': 'usable',
      'branches': <dynamic>[],
      'sync_resources': <dynamic>[],
      'server_time': '2026-11-27T12:00:00Z',
      'billing': {'requires_payment_method': false},
      'legal': {
        'accepted': false,
        'terms_version': '1.0',
        'privacy_version': '1.0',
        'accepted_at': null,
        'links': {'terms': 'http://x/legal/terminos'},
      },
    });

void main() {
  testWidgets('muestra el consentimiento legal antes de la app', (tester) async {
    final app = AppState();
    app.bootstrap = _bootstrap();
    app.status = AppStatus.ready;

    await tester.pumpWidget(AgendaApp(state: app));

    expect(find.text('Antes de continuar'), findsOneWidget);
    expect(find.text('Aceptar y continuar'), findsOneWidget);
  });
}
```

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd mobile && flutter test test/legal_gate_test.dart`
Expected: FAIL — el gate muestra `HomeShell` y no encuentra "Antes de continuar".

- [ ] **Step 3: Pantalla**

`legal_consent_screen.dart`:

```dart
import 'package:url_launcher/url_launcher.dart';

import '../state/app_state.dart';
import '../widgets/common.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

class LegalConsentScreen extends StatefulWidget {
  const LegalConsentScreen({super.key});

  @override
  State<LegalConsentScreen> createState() => _LegalConsentScreenState();
}

class _LegalConsentScreenState extends State<LegalConsentScreen> {
  bool _checked = false;
  bool _sending = false;
  String? _error;

  Future<void> _submit() async {
    setState(() { _sending = true; _error = null; });
    final ok = await context.read<AppState>().acceptLegal();
    if (!ok && mounted) {
      setState(() { _sending = false; _error = 'No pudimos guardar tu aceptación. Inténtalo nuevamente.'; });
    }
  }

  Future<void> _open(String? url) async {
    final uri = Uri.tryParse(url ?? '');
    if (uri != null) await launchUrl(uri, mode: LaunchMode.externalApplication);
  }

  @override
  Widget build(BuildContext context) {
    final links = context.watch<AppState>().bootstrap?.legalLinks ?? const {};
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(28),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 460),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const AppLogo(),
                  const SizedBox(height: 24),
                  const Text('Antes de continuar', style: TextStyle(fontSize: 24, fontWeight: FontWeight.w900)),
                  const SizedBox(height: 10),
                  const Text(
                    'Necesitamos tu aceptación para usar la agenda de tu empresa.',
                    style: TextStyle(height: 1.45),
                  ),
                  const SizedBox(height: 20),
                  CheckboxListTile(
                    value: _checked,
                    onChanged: _sending ? null : (value) => setState(() => _checked = value ?? false),
                    controlAffinity: ListTileControlAffinity.leading,
                    contentPadding: EdgeInsets.zero,
                    title: const Text('He leído y acepto los términos de uso y la política de privacidad.'),
                  ),
                  Wrap(
                    spacing: 12,
                    children: [
                      TextButton(onPressed: () => _open(links['terms']), child: const Text('Términos de uso')),
                      TextButton(onPressed: () => _open(links['privacy']), child: const Text('Política de privacidad')),
                      TextButton(onPressed: () => _open(links['cookies']), child: const Text('Cookies')),
                    ],
                  ),
                  if (_error != null) ...[
                    const SizedBox(height: 8),
                    Text(_error!, style: const TextStyle(color: Colors.red)),
                  ],
                  const SizedBox(height: 16),
                  FilledButton(
                    onPressed: _checked && !_sending ? _submit : null,
                    child: _sending
                        ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2))
                        : const Text('Aceptar y continuar'),
                  ),
                  TextButton(
                    onPressed: () => context.read<AppState>().logout(),
                    child: const Text('Cerrar sesión'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
```

- [ ] **Step 4: Gate**

En `app.dart`, importar la pantalla y cambiar:

```dart
      AppStatus.ready => app.bootstrap?.mustChangePassword == true
          ? const ChangePasswordScreen()
          : app.bootstrap?.requiresPaymentMethod == true
              ? const BillingActivationScreen()
              : app.bootstrap?.legalAccepted == false
                  ? const LegalConsentScreen()
                  : const HomeShell(),
```

- [ ] **Step 5: Correr tests y analyze**

Run: `cd mobile && flutter test && flutter analyze`
Expected: PASS y sin issues.

- [ ] **Step 6: Checkpoint**

Reportar. Sin commit.

---

### Task 19: Flutter — pantalla de privacidad desde Perfil

**Files:**
- Create: `mobile/lib/screens/privacy_screen.dart`
- Create: `mobile/test/privacy_screen_test.dart`
- Modify: `mobile/lib/screens/profile_screen.dart` (acceso desde Perfil)

**Interfaces:**
- Produces: `PrivacyScreen` con estado de aceptación, enlaces legales, explicación de almacenamiento local y botón “Revisar consentimiento” que vuelve al gate o reabre `LegalConsentScreen`.

- [ ] **Step 1: Test de la pantalla**

`mobile/test/privacy_screen_test.dart`:

```dart
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/privacy_screen.dart';
import 'package:agenda_mobile/state/app_state.dart';

Bootstrap _bootstrap({String? acceptedAt}) => Bootstrap.fromJson({
      'user': {'email': 'owner@example.com'},
      'company': {'name': 'Estudio Aurora'},
      'membership': {'role': 'owner'},
      'permissions': <String>[],
      'features': <String, dynamic>{},
      'modules': <String, dynamic>{},
      'billing_state': 'usable',
      'branches': <dynamic>[],
      'sync_resources': <dynamic>[],
      'server_time': '2026-11-27T12:00:00Z',
      'legal': {
        'accepted': acceptedAt != null,
        'terms_version': '1.0',
        'privacy_version': '1.0',
        'accepted_at': acceptedAt,
        'links': {
          'terms': 'http://x/legal/terminos',
          'privacy': 'http://x/legal/privacidad',
          'cookies': 'http://x/legal/cookies',
          'refunds': 'http://x/legal/reembolsos',
        },
      },
    });

void main() {
  testWidgets('muestra estado, enlaces y almacenamiento local', (tester) async {
    final app = AppState();
    app.bootstrap = _bootstrap(acceptedAt: '2026-11-27T12:00:00Z');
    await tester.pumpWidget(
      ChangeNotifierProvider<AppState>.value(
        value: app,
        child: const MaterialApp(home: PrivacyScreen()),
      ),
    );

    expect(find.text('Privacidad'), findsOneWidget);
    expect(find.textContaining('Aceptado el 27/11/2026'), findsOneWidget);
    expect(find.text('Términos de uso'), findsOneWidget);
    expect(find.text('Política de privacidad'), findsOneWidget);
    expect(find.text('Política de cookies'), findsOneWidget);
    expect(find.text('Reembolsos'), findsOneWidget);
    expect(find.textContaining('No usamos cookies de publicidad'), findsOneWidget);
    expect(find.text('Revisar consentimiento'), findsOneWidget);
  });
}
```

- [ ] **Step 2: Correr y ver el fallo**

Run: `cd mobile && flutter test test/privacy_screen_test.dart`
Expected: FAIL — `privacy_screen.dart` no existe.

- [ ] **Step 3: Implementar pantalla**

`privacy_screen.dart`:

```dart
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../state/app_state.dart';
import '../widgets/common.dart';
import 'legal_consent_screen.dart';

class PrivacyScreen extends StatelessWidget {
  const PrivacyScreen({super.key});

  static const _labels = {
    'terms': 'Términos de uso',
    'privacy': 'Política de privacidad',
    'cookies': 'Política de cookies',
    'refunds': 'Reembolsos',
  };

  Future<void> _open(String? url) async {
    final uri = Uri.tryParse(url ?? '');
    if (uri != null) await launchUrl(uri, mode: LaunchMode.externalApplication);
  }

  String _statusLabel(Map<String, dynamic> legal) {
    final date = DateTime.tryParse(legal['accepted_at']?.toString() ?? '');
    if (date == null) return 'Pendiente de aceptación.';
    final day = date.day.toString().padLeft(2, '0');
    final month = date.month.toString().padLeft(2, '0');
    return 'Aceptado el $day/$month/${date.year}.';
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final legal = app.bootstrap?.legal ?? const <String, dynamic>{};
    final links = app.bootstrap?.legalLinks ?? const <String, String>{};

    return Scaffold(
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.only(bottom: 40),
          children: [
            const ScreenHeader(title: 'Privacidad', subtitle: 'Términos, cookies y consentimiento'),
            const SectionLabel('Estado de tu aceptación'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: SurfaceCard(
                child: Text(_statusLabel(legal), style: const TextStyle(fontWeight: FontWeight.w700)),
              ),
            ),
            const SizedBox(height: 12),
            const SectionLabel('Documentos'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: SurfaceCard(
                padding: EdgeInsets.zero,
                child: Column(
                  children: [
                    for (final entry in _labels.entries)
                      ListTile(
                        title: Text(entry.value),
                        trailing: const Icon(Icons.open_in_new_rounded, size: 18),
                        onTap: () => _open(links[entry.key]),
                      ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: Text(
                'Guardamos en este dispositivo solo tu sesión y, si lo elegiste, el tema. '
                'No usamos cookies de publicidad ni seguimiento.',
                style: TextStyle(color: context.palette.muted, height: 1.45),
              ),
            ),
            const SizedBox(height: 20),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: FilledButton(
                onPressed: () => Navigator.of(context).push(
                  MaterialPageRoute(builder: (_) => const LegalConsentScreen()),
                ),
                child: const Text('Revisar consentimiento'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
```

- [ ] **Step 4: Acceso desde Perfil**

En `profile_screen.dart`, agregar un `ListTile` dentro de la sección de cuenta:

```dart
ListTile(
  leading: const Icon(Icons.privacy_tip_outlined),
  title: const Text('Privacidad'),
  subtitle: const Text('Términos, cookies y consentimiento'),
  trailing: const Icon(Icons.chevron_right),
  onTap: () => Navigator.of(context).push(
    MaterialPageRoute(builder: (_) => const PrivacyScreen()),
  ),
)
```

Importar `'privacy_screen.dart'`.

- [ ] **Step 5: Correr tests y analyze**

Run: `cd mobile && flutter test test/privacy_screen_test.dart && flutter analyze`
Expected: PASS.

- [ ] **Step 6: Checkpoint de fase**

Run: `cd mobile && flutter test`
Expected: toda la suite en verde. Reportar. Sin commit.

---

# Fase 5 — Cierre

### Task 20: Guardias de secretos, payload público y documentación

**Files:**
- Create: `web/src/test/secrets.test.ts`
- Create: `backend/apps/legal/tests/test_payload_guard.py`
- Modify: `README.md`

**Interfaces:**
- Produces: tests que fallan si aparece una variable `VITE_*` sensible o si el payload legal expone claves privadas; sección README con inventario de variables y cómo completar los datos legales.

- [ ] **Step 1: Test de secretos en web**

`web/src/test/secrets.test.ts`:

```ts
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

const ROOT = join(process.cwd(), 'src');
const ALLOWED = new Set(['VITE_API_BASE_URL', 'VITE_MOBILE_APK_URL']);
const SENSITIVE = /VITE_[A-Z0-9_]*(SECRET|TOKEN|PASSWORD|PRIVATE|KEY)/;

function walk(dir: string, files: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path, files);
    else if (/\.(ts|tsx|js|jsx|json|env)$/.test(name)) files.push(path);
  }
  return files;
}

describe('secret guard', () => {
  it('never references sensitive VITE_ variables', () => {
    const offenders = walk(ROOT).flatMap((file) => {
      const matches = readFileSync(file, 'utf8').match(/VITE_[A-Z0-9_]+/g) ?? [];
      return matches
        .filter((name) => SENSITIVE.test(name) && !ALLOWED.has(name))
        .map((name) => `${file}: ${name}`);
    });
    expect(offenders).toEqual([]);
  });
});
```

- [ ] **Step 2: Test del payload backend**

`backend/apps/legal/tests/test_payload_guard.py`:

```python
from django.test import TestCase
from rest_framework.test import APIClient


class PublicLegalPayloadGuardTests(TestCase):
    def test_no_private_settings_leak(self):
        response = APIClient().get("/api/v1/public/legal/")
        body = response.content.decode().lower()
        forbidden = [
            "secret", "mercadopago", "access_token", "webhook_secret",
            "billing_reconcile", "database_url", "password", "smtp",
        ]
        for token in forbidden:
            self.assertNotIn(token, body, token)
```

- [ ] **Step 3: README**

Agregar dos secciones:

```markdown
## Variables públicas y secretos

Variables seguras para el frontend: `VITE_API_BASE_URL` y `VITE_MOBILE_APK_URL`.
Nunca uses `VITE_` para `SECRET_KEY`, `DATABASE_URL`, tokens de Mercado Pago,
`BILLING_RECONCILE_TOKEN` ni credenciales SMTP: el bundle web es público.
Esas variables viven solo en el entorno del backend/Render.

## Datos legales del responsable

Completa razón social, RUT, domicilio, correo y teléfono desde `/saas/legal`
(usuario superadmin) o en el admin de Django (`LegalProfile`). Mientras falten
RUT o correo, los documentos muestran “Información de contacto pendiente”.
Las versiones vigentes se controlan en `backend/apps/legal/versions.py`.
```

- [ ] **Step 4: Correr guardias**

Run: `cd web && npx vitest run src/test/secrets.test.ts`
Run: `cd backend && DJANGO_TESTING=true python manage.py test apps.legal.tests.test_payload_guard -v 1`
Expected: PASS.

- [ ] **Step 5: Checkpoint**

Reportar. Sin commit.

---

### Task 21: Verificación integral y cierre

**Files:** ninguno (solo verificación).

- [ ] **Step 1: Backend completo**

Run: `cd backend && DJANGO_TESTING=true python manage.py test -v 1`
Expected: toda la suite en verde.

Run: `cd backend && python manage.py makemigrations --check --dry-run`
Expected: `No changes detected`.

- [ ] **Step 2: Web**

Run: `cd web && npm test`
Run: `cd web && npm run lint`
Run: `cd web && npm run build`
Expected: tests, lint y build en verde.

- [ ] **Step 3: Flutter**

Run: `cd mobile && flutter analyze`
Run: `cd mobile && flutter test`
Expected: sin issues y tests en verde.

- [ ] **Step 4: Verificación funcional en navegador**

Con backend y web locales:

1. `/login`: panel oscuro, formulario funcional, footer legal, “Preferencias de cookies” abre el diálogo.
2. `/precios`: hero, sellos, cinta “Recomendado” con 3 planes, FAQ, diálogo exige consentimiento y envía `consent: true`.
3. `/legal/terminos|privacidad|cookies|reembolsos`: identidad, versión y fecha, tabla de cookies, enlaces del pie, imprimible.
4. Primer ingreso en `/agenda` con cuenta nueva: banner de cookies; “Solo necesarias” deja el tema siguiendo a la empresa; “Aceptar todas” + cambio de tema persiste en `sessionStorage`.
5. Empresa con tema oscuro: todas las pantallas rediseñadas legibles.
6. Reserva pública: checkbox obligatorio, error 400, enlaces legales, aviso de cookies.
7. `/saas/legal`: editar datos, ver auditoría (`AuditEvent` con `legal.profile_updated`), checklist de completitud.

Si el navegador headless no permite capturas, validar con snapshots DOM y consultas a la base (`LegalAcceptance`, `AuditEvent`).

- [ ] **Step 5: Revisión del aislamiento**

Verificar con dos empresas demo que:
- `POST /api/v1/legal/accept/` con contexto de la empresa A crea la aceptación en A, aunque el body incluya otra empresa.
- Ningún endpoint devuelve aceptaciones de otra empresa.

- [ ] **Step 6: Checkpoint final**

Reportar a Carlos con el resumen de fases, comandos ejecutados y resultados. Sin commit ni push sin autorización explícita.

---

## Self-Review (hecho al escribir)

- **Cobertura del spec:** backend legal (§3), consentimiento en cuatro flujos (§3), bootstrap móvil (§3), web legal y cookies (§4), login y precios (§4), consola SaaS (§4), reserva pública (§5), Flutter (§6), versiones y re-consentimiento (§7), secretos (§8), accesibilidad vía `role="region"`, `aria-label`, foco y `print:hidden` (§9), tests (§10), fases y orden (§11). Cada requisito tiene tarea.
- **Sin placeholders:** todas las tareas incluyen tests y código concretos; el contenido legal se define por secciones y cláusulas obligatorias exactas.
- **Consistencia de tipos:** `record_acceptance` se usa con los mismos nombres en Tasks 4–7; `PublicLegal` y `LegalAcceptanceStatus` coinciden entre Tasks 8–10; `legalAccepted`/`legalLinks` coinciden entre Tasks 17–19; `THEME_KEY` es la única constante de tema tras Task 9.
- **Riesgo conocido:** los textos legales requieren revisión de abogado antes de producción; el plan los deja completos pero marcados como versión 1.0.
