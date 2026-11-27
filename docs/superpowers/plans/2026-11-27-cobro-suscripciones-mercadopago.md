# Cobro de suscripciones con Mercado Pago — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cobrar automáticamente cada plan mensual/anual con Mercado Pago y bloquear panel web y app Flutter hasta que la empresa registre una tarjeta, sin bloquear la página pública de reservas.

**Architecture:** Se agrega una capa de pasarela (`BillingGateway`) con implementación `MercadoPagoGateway` y una `FakeGateway` para desarrollo/pruebas. Una empresa sin método de pago autorizado recibe 402 `payment_method_required` en todo endpoint de negocio; los endpoints de facturación y el bootstrap siguen accesibles para poder registrar la tarjeta. La conciliación ocurre por webhook firmado, por un endpoint protegido que GitHub Actions dispara cada 30 minutos y al iniciar sesión (máximo una vez cada 15 minutos). El primer cobro se agenda para el fin de la prueba del plan; si el cobro falla, la empresa entra en los 7 días de gracia que ya define `Subscription.GRACE_DAYS`.

**Tech Stack:** Django 6 + DRF, SQLite local, Mercado Pago Preapproval API (HTTP con `urllib`), React 18 + Vite + react-query + MSW/Vitest, Flutter + Provider + `url_launcher`, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-11-27-cobro-suscripciones-mercadopago-design.md`

## Global Constraints

- **Sin commits ni push sin autorización explícita de Carlos.** Cada tarea termina con verificación y deja los cambios sin commitear; no ejecutes `git add`, `git commit` ni `git push`.
- Ejecución inline en `master` con un **checkpoint por fase**: al cerrar cada fase corre sus pruebas, resume el resultado y espera el OK de Carlos antes de la fase siguiente.
- **Aislamiento por empresa:** toda lectura/escritura de `BillingPaymentMethod` se filtra por `company`; jamás se acepta `company` desde el cuerpo de la petición.
- **Nunca guardar datos de tarjeta** (PAN, CVV, vencimiento). Solo marca, últimos 4 dígitos y correo del pagador si el proveedor los entrega.
- **Tokens de Mercado Pago solo en el servidor** (`MERCADOPAGO_ACCESS_TOKEN`), nunca en el panel ni en la app.
- **Webhook con firma HMAC obligatoria**; sin firma válida responde 401 y no procesa nada.
- Todos los textos de interfaz y correos van en **español**.
- UI web: **claro por defecto**, con variantes `dark:`; verificar ambos.
- La página pública de reservas (`/b/<slug>/`) y el portal público **no se modifican**: no pasan por el gate de cobro y siguen funcionando mientras la suscripción esté vigente. El bloqueo por método de pago afecta solo al panel web y a la app. Si la prueba de la suscripción vence sin pago, la página pública sigue el comportamiento ya existente (404 por `is_usable()`); eso no lo cambia este plan.
- Comandos de prueba:
  - Backend (desde `backend/`): `DJANGO_TESTING=true python manage.py test apps.billing.tests.<archivo> -v 2`
  - Web (desde `web/`): `npm test -- --run --maxWorkers=4`, `npm run build`, `npm run lint`
  - Flutter (desde `mobile/`): `flutter analyze`, `flutter test`

## Estructura de archivos

**Backend**

- `apps/tenancy/models.py`: campos `billing_exempt`, `billing_exempt_reason` en `Company`.
- `apps/billing/models.py`: modelo `BillingPaymentMethod`.
- `apps/billing/gateway/{__init__,base,fake,mercadopago,signature}.py`: capa de pasarela.
- `apps/billing/gating.py`: excepción `PaymentMethodRequired`, helpers de método y bloqueo.
- `apps/billing/snapshot.py`: payload `billing` para bootstrap y frontend.
- `apps/billing/payment_methods.py`: checkout, refresh, cancelación, activación, conciliación, email hooks.
- `apps/billing/notifications.py`: correos de cobro.
- `apps/billing/views.py`: viewset de método de pago, webhook, conciliación, checkout falso.
- `apps/billing/management/commands/billing_reconcile.py`: comando de conciliación.
- `apps/mobile/views.py`: bloque `billing` en bootstrap y conciliación al iniciar sesión.
- `apps/billing/serializers.py`: campos de cortesía en `SaasCompanySerializer` y `CompanyBillingSerializer`.
- `config/settings.py`, `config/urls.py`, `.env.example`, `README.md`: configuración y documentación.
- `.github/workflows/billing-reconcile.yml`: conciliación programada.

**Web**

- `src/api/types.ts`, `src/api/billing.ts`, `src/api/runtime.ts`, `src/api/queryKeys.ts`, `src/test/factories.ts`.
- `src/app/guards.tsx`, `src/app/router.tsx`, `src/app/AppLayout.tsx`.
- `src/features/billing/BillingPage.tsx` (+ `BillingPage.test.tsx`).
- `src/features/saas/SaasCompaniesPage.tsx`, `SaasEditCompanyDialog.tsx`, `SaasCompanyCreatedDialog.tsx`, `src/api/saas.ts`.

**Flutter**

- `pubspec.yaml`, `lib/data/models.dart`, `lib/state/app_state.dart`, `lib/app.dart`.
- `lib/screens/billing_activation_screen.dart`, `lib/screens/profile_screen.dart`.

---

# Fase 1 — Backend

### Task 1: Campos de cortesía y modelo de método de pago

**Files:**
- Modify: `backend/apps/tenancy/models.py`
- Modify: `backend/apps/billing/models.py`
- Create: `backend/apps/billing/tests/test_payment_method_model.py`
- Create (por `makemigrations`): `backend/apps/tenancy/migrations/000X_company_billing_exempt.py`, `backend/apps/billing/migrations/0002_billingpaymentmethod.py`

**Interfaces:**
- Produce: `Company.billing_exempt: bool` (default `False`), `Company.billing_exempt_reason: str` (default `""`).
- Produce: `BillingPaymentMethod` con `company`, `provider`, `provider_reference`, `status`, `card_brand`, `card_last4`, `payer_email`, `next_payment_at`, `last_synced_at`, `raw`; constantes `Provider.MERCADOPAGO`, `Status.PENDING/AUTHORIZED/PAUSED/CANCELLED`.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `backend/apps/billing/tests/test_payment_method_model.py`:

```python
from django.test import TestCase

from apps.billing.models import BillingPaymentMethod
from apps.tenancy.tests.utils import make_company


class BillingPaymentMethodModelTests(TestCase):
    def test_company_starts_without_courtesy(self):
        company = make_company("cobro-modelo")
        self.assertFalse(company.billing_exempt)
        self.assertEqual(company.billing_exempt_reason, "")

    def test_payment_method_defaults(self):
        company = make_company("cobro-modelo-2")
        method = BillingPaymentMethod.objects.create(
            company=company, provider_reference="mp-123",
        )
        self.assertEqual(method.provider, BillingPaymentMethod.Provider.MERCADOPAGO)
        self.assertEqual(method.status, BillingPaymentMethod.Status.PENDING)
        self.assertEqual(method.card_last4, "")
        self.assertEqual(method.raw, {})
```

- [ ] **Step 2: Ejecutar y verificar que falla**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_payment_method_model -v 2
```

Esperado: FAIL por `ImportError`/`AttributeError` de `BillingPaymentMethod` y `billing_exempt`.

- [ ] **Step 3: Implementar campos y modelo**

En `backend/apps/tenancy/models.py`, dentro de `Company`, después de `tax_identifier`:

```python
    billing_exempt = models.BooleanField(default=False)
    billing_exempt_reason = models.CharField(max_length=240, blank=True, default="")
```

En `backend/apps/billing/models.py`, al final, agrega:

```python
class BillingPaymentMethod(models.Model):
    class Provider(models.TextChoices):
        MERCADOPAGO = "mercadopago", "Mercado Pago"

    class Status(models.TextChoices):
        PENDING = "pending", "Pendiente"
        AUTHORIZED = "authorized", "Autorizado"
        PAUSED = "paused", "Pausado"
        CANCELLED = "cancelled", "Cancelado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="billing_payment_methods",
    )
    provider = models.CharField(
        max_length=20, choices=Provider.choices, default=Provider.MERCADOPAGO,
    )
    provider_reference = models.CharField(max_length=80, unique=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PENDING,
    )
    card_brand = models.CharField(max_length=32, blank=True, default="")
    card_last4 = models.CharField(max_length=4, blank=True, default="")
    payer_email = models.EmailField(blank=True, default="")
    next_payment_at = models.DateTimeField(null=True, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    raw = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["company", "status"])]
        constraints = [
            models.UniqueConstraint(
                fields=["company"],
                condition=Q(status__in=["pending", "authorized", "paused"]),
                name="unique_active_payment_method_per_company",
            ),
        ]

    def __str__(self):
        return f"{self.company_id} {self.provider} {self.status}"
```

- [ ] **Step 4: Generar migraciones y agregar el backfill de cortesía**

```bash
cd backend
python manage.py makemigrations tenancy billing
```

Edita la migración de `tenancy` recién creada y agrega, al inicio del archivo:

```python
def mark_existing_companies_exempt(apps, schema_editor):
    Company = apps.get_model("tenancy", "Company")
    Company.objects.filter(billing_exempt=False).update(
        billing_exempt=True,
        billing_exempt_reason="Cobro activado posteriormente",
    )


def unmark_companies(apps, schema_editor):
    Company = apps.get_model("tenancy", "Company")
    Company.objects.filter(billing_exempt_reason="Cobro activado posteriormente").update(
        billing_exempt=False, billing_exempt_reason="",
    )
```

Y en `operations`, después de los `AddField`:

```python
        migrations.RunPython(mark_existing_companies_exempt, unmark_companies),
```

- [ ] **Step 5: Ejecutar la prueba y las migraciones**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_payment_method_model -v 2
python manage.py migrate
```

Esperado: 2 pruebas OK y migraciones aplicadas sin error.

- [ ] **Step 6: Verificar que no rompiste facturación existente**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing -v 1
```

Esperado: toda la suite de `apps.billing` OK.

---

### Task 2: Capa de pasarela, FakeGateway y firma de webhook

**Files:**
- Create: `backend/apps/billing/gateway/__init__.py`
- Create: `backend/apps/billing/gateway/base.py`
- Create: `backend/apps/billing/gateway/fake.py`
- Create: `backend/apps/billing/gateway/signature.py`
- Create: `backend/apps/billing/tests/test_gateway.py`
- Modify: `backend/config/settings.py`

**Interfaces:**
- Produce: `BillingGateway` (métodos `create_preapproval`, `get_preapproval`, `cancel_preapproval`, `update_preapproval_amount`, `list_payments`, `get_authorized_payment`).
- Produce: `CheckoutSession(reference: str, checkout_url: str)`, `RemotePreapproval`, `RemotePayment`, `GatewayError`.
- Produce: `get_gateway() -> BillingGateway`; `reset_fake_state()`, `fake_authorize(reference) -> str | None`, `fake_add_payment(reference, *, amount, status="approved", payment_reference=None, paid_at=None)`, `fake_pause(reference)`, `fake_cancel(reference)`.
- Produce: `verify_mercadopago_signature(header, request_id, data_id, secret, tolerance_seconds=900) -> bool`.
- Produce settings: `BILLING_GATEWAY`, `MERCADOPAGO_ACCESS_TOKEN`, `MERCADOPAGO_PUBLIC_KEY`, `MERCADOPAGO_WEBHOOK_SECRET`, `MERCADOPAGO_MODE`, `BILLING_RECONCILE_TOKEN`, `BILLING_RECONCILE_INTERVAL_MINUTES`, `BILLING_FAKE_BASE_URL`.

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `backend/apps/billing/tests/test_gateway.py`:

```python
import hashlib
import hmac
from datetime import timedelta

from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from apps.billing.gateway import get_gateway, reset_fake_state
from apps.billing.gateway.signature import verify_mercadopago_signature
from apps.billing.tests.utils import make_plan
from apps.tenancy.tests.utils import make_company


@override_settings(BILLING_GATEWAY="fake", AGENDA_WEB_BASE_URL="http://panel.test")
class FakeGatewayTests(TestCase):
    def setUp(self):
        reset_fake_state()
        self.gateway = get_gateway()
        self.company = make_company("gateway-fake")
        self.plan = make_plan("gateway-plan", price="19990")

    def test_create_preapproval_returns_checkout_url(self):
        start_at = timezone.now() + timedelta(days=14)
        session = self.gateway.create_preapproval(
            company=self.company, plan=self.plan, start_at=start_at,
            back_url="http://panel.test/facturacion?retorno=1",
            payer_email="owner@example.com",
        )
        self.assertTrue(session.reference.startswith("fake-"))
        self.assertIn(session.reference, session.checkout_url)
        remote = self.gateway.get_preapproval(session.reference)
        self.assertEqual(remote.status, "pending")
        self.assertEqual(remote.payer_email, "owner@example.com")
        self.assertEqual(remote.next_payment_at, start_at)


class SignatureTests(SimpleTestCase):
    def _sign(self, secret, request_id, data_id, ts="1700000000"):
        manifest = f"id:{data_id};request-id:{request_id};ts:{ts};"
        digest = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
        return f"ts={ts},v1={digest}", ts

    def test_accepts_valid_signature(self):
        header, _ = self._sign("s3cret", "req-1", "123")
        self.assertTrue(
            verify_mercadopago_signature(header, "req-1", "123", "s3cret")
        )

    def test_rejects_tampered_signature(self):
        self.assertFalse(
            verify_mercadopago_signature("ts=1700000000,v1=deadbeef", "req-1", "123", "s3cret")
        )

    def test_rejects_missing_header(self):
        self.assertFalse(verify_mercadopago_signature("", "req-1", "123", "s3cret"))
```

- [ ] **Step 2: Ejecutar y verificar que falla**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_gateway -v 2
```

Esperado: FAIL por `ModuleNotFoundError: apps.billing.gateway`.

- [ ] **Step 3: Crear la base de la pasarela**

`backend/apps/billing/gateway/base.py`:

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal


class GatewayError(Exception):
    """La pasarela no está disponible o rechazó la operación."""


@dataclass
class CheckoutSession:
    reference: str
    checkout_url: str


@dataclass
class RemotePreapproval:
    reference: str
    status: str
    checkout_url: str = ""
    next_payment_at: datetime | None = None
    payer_email: str = ""
    card_brand: str = ""
    card_last4: str = ""
    raw: dict = field(default_factory=dict)


@dataclass
class RemotePayment:
    reference: str
    preapproval_reference: str
    status: str
    amount: Decimal
    paid_at: datetime


class BillingGateway(ABC):
    @abstractmethod
    def create_preapproval(self, *, company, plan, start_at, back_url,
                           payer_email="") -> CheckoutSession:
        raise NotImplementedError

    @abstractmethod
    def get_preapproval(self, reference) -> RemotePreapproval:
        raise NotImplementedError

    @abstractmethod
    def cancel_preapproval(self, reference) -> None:
        raise NotImplementedError

    @abstractmethod
    def update_preapproval_amount(self, reference, amount) -> None:
        raise NotImplementedError

    @abstractmethod
    def list_payments(self, reference) -> list[RemotePayment]:
        raise NotImplementedError

    @abstractmethod
    def get_authorized_payment(self, payment_id) -> RemotePayment | None:
        raise NotImplementedError
```

- [ ] **Step 4: Crear la FakeGateway**

`backend/apps/billing/gateway/fake.py`:

```python
from decimal import Decimal
from uuid import uuid4

from django.conf import settings
from django.utils import timezone

from .base import (
    BillingGateway, CheckoutSession, GatewayError, RemotePayment, RemotePreapproval,
)

_PREAPPROVALS: dict[str, dict] = {}
_PAYMENTS: dict[str, RemotePayment] = {}


def reset_fake_state():
    _PREAPPROVALS.clear()
    _PAYMENTS.clear()


class FakeGateway(BillingGateway):
    def create_preapproval(self, *, company, plan, start_at, back_url,
                           payer_email=""):
        reference = f"fake-{uuid4().hex[:12]}"
        session = CheckoutSession(
            reference=reference,
            checkout_url=f"{settings.BILLING_FAKE_BASE_URL}/api/v1/billing/fake/checkout/{reference}/",
        )
        _PREAPPROVALS[reference] = {
            "status": "pending",
            "start_at": start_at,
            "back_url": back_url,
            "payer_email": payer_email,
            "company_id": str(company.id),
            "plan_code": plan.code,
            "amount": Decimal(plan.price),
        }
        return session

    def get_preapproval(self, reference):
        data = _PREAPPROVALS.get(reference)
        if data is None:
            raise GatewayError("Preaprobación inexistente.")
        return RemotePreapproval(
            reference=reference,
            status=data["status"],
            next_payment_at=data["start_at"],
            payer_email=data["payer_email"],
            card_brand=data.get("card_brand", ""),
            card_last4=data.get("card_last4", ""),
            raw={"status": data["status"]},
        )

    def cancel_preapproval(self, reference):
        data = _PREAPPROVALS.get(reference)
        if data is None:
            raise GatewayError("Preaprobación inexistente.")
        data["status"] = "cancelled"

    def update_preapproval_amount(self, reference, amount):
        data = _PREAPPROVALS.get(reference)
        if data is None:
            raise GatewayError("Preaprobación inexistente.")
        data["amount"] = Decimal(amount)

    def list_payments(self, reference):
        return [p for p in _PAYMENTS.values() if p.preapproval_reference == reference]

    def get_authorized_payment(self, payment_id):
        return _PAYMENTS.get(payment_id)


def fake_authorize(reference, *, card_brand="visa", card_last4="4242"):
    data = _PREAPPROVALS.get(reference)
    if data is None:
        return None
    data["status"] = "authorized"
    data["card_brand"] = card_brand
    data["card_last4"] = card_last4
    return data["back_url"]


def fake_pause(reference):
    data = _PREAPPROVALS.get(reference)
    if data:
        data["status"] = "paused"


def fake_cancel(reference):
    data = _PREAPPROVALS.get(reference)
    if data:
        data["status"] = "cancelled"


def fake_preapproval_amount(reference):
    data = _PREAPPROVALS.get(reference)
    return data["amount"] if data else None


def fake_add_payment(reference, *, amount, status="approved",
                     payment_reference=None, paid_at=None):
    data = _PREAPPROVALS.get(reference)
    if data is None:
        raise GatewayError("Preaprobación inexistente.")
    payment_id = payment_reference or f"fake-pay-{uuid4().hex[:12]}"
    payment = RemotePayment(
        reference=payment_id,
        preapproval_reference=reference,
        status=status,
        amount=Decimal(amount),
        paid_at=paid_at or timezone.now(),
    )
    _PAYMENTS[payment_id] = payment
    return payment
```

- [ ] **Step 5: Crear la firma HMAC y el selector**

`backend/apps/billing/gateway/signature.py`:

```python
import hashlib
import hmac
import time


def verify_mercadopago_signature(header, request_id, data_id, secret,
                                 tolerance_seconds=900):
    if not header or not secret or not data_id:
        return False
    parts = {
        key.strip(): value.strip()
        for key, _, value in (piece.partition("=") for piece in header.split(","))
        if key.strip()
    }
    ts, v1 = parts.get("ts"), parts.get("v1")
    if not ts or not v1:
        return False
    try:
        if abs(time.time() - int(ts)) > tolerance_seconds:
            return False
    except ValueError:
        return False
    manifest = f"id:{data_id};request-id:{request_id or ''};ts:{ts};"
    expected = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, v1)
```

`backend/apps/billing/gateway/__init__.py`:

```python
from .base import (
    BillingGateway, CheckoutSession, GatewayError, RemotePayment, RemotePreapproval,
)
from .fake import (
    FakeGateway, fake_add_payment, fake_authorize, fake_cancel, fake_pause,
    fake_preapproval_amount, reset_fake_state,
)


def get_gateway():
    from django.conf import settings

    if settings.BILLING_GATEWAY == "mercadopago":
        from .mercadopago import MercadoPagoGateway
        return MercadoPagoGateway()
    return FakeGateway()


__all__ = [
    "BillingGateway", "CheckoutSession", "FakeGateway", "GatewayError",
    "RemotePayment", "RemotePreapproval", "fake_add_payment", "fake_authorize",
    "fake_cancel", "fake_pause", "fake_preapproval_amount", "get_gateway",
    "reset_fake_state",
]
```

- [ ] **Step 6: Agregar la configuración**

En `backend/config/settings.py`, después de `AGENDA_WEB_BASE_URL`:

```python
BILLING_GATEWAY = os.getenv("BILLING_GATEWAY", "fake").strip().lower()
MERCADOPAGO_ACCESS_TOKEN = os.getenv("MERCADOPAGO_ACCESS_TOKEN", "").strip()
MERCADOPAGO_PUBLIC_KEY = os.getenv("MERCADOPAGO_PUBLIC_KEY", "").strip()
MERCADOPAGO_WEBHOOK_SECRET = os.getenv("MERCADOPAGO_WEBHOOK_SECRET", "").strip()
MERCADOPAGO_MODE = os.getenv("MERCADOPAGO_MODE", "sandbox").strip().lower()
BILLING_RECONCILE_TOKEN = os.getenv("BILLING_RECONCILE_TOKEN", "").strip()
BILLING_RECONCILE_INTERVAL_MINUTES = int(
    os.getenv("BILLING_RECONCILE_INTERVAL_MINUTES", "15")
)
BILLING_FAKE_BASE_URL = os.getenv(
    "BILLING_FAKE_BASE_URL", "http://127.0.0.1:8000"
).strip().rstrip("/")
```

- [ ] **Step 7: Ejecutar la prueba**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_gateway -v 2
```

Esperado: 4 pruebas OK (1 de FakeGateway + 3 de firma).

---

### Task 3: MercadoPagoGateway real

**Files:**
- Create: `backend/apps/billing/gateway/mercadopago.py`
- Modify: `backend/apps/billing/tests/test_gateway.py`

**Interfaces:**
- Consume: `BillingGateway`, `RemotePreapproval`, `RemotePayment`, `GatewayError`.
- Produce: `MercadoPagoGateway(access_token=None, mode=None)` con timeout de 20 s y mapeo de estados `authorized/paused/cancelled/pending`.

- [ ] **Step 1: Agregar las pruebas que fallan**

Anexa al final de `backend/apps/billing/tests/test_gateway.py`:

```python
from unittest.mock import patch

from apps.billing.gateway.base import GatewayError
from apps.billing.gateway.mercadopago import MercadoPagoGateway


class MercadoPagoGatewayTests(TestCase):
    def setUp(self):
        self.company = make_company("gateway-mp")
        self.plan = make_plan("gateway-mp-plan", price="19990", billing_period="monthly")
        self.gateway = MercadoPagoGateway(access_token="token", mode="sandbox")

    def test_create_preapproval_maps_payload_and_sandbox_url(self):
        response = {"id": "mp-1", "init_point": "https://mp/init", "sandbox_init_point": "https://mp/sandbox"}
        with patch.object(self.gateway, "_request", return_value=response) as request_mock:
            session = self.gateway.create_preapproval(
                company=self.company, plan=self.plan,
                start_at=timezone.now(), back_url="http://panel.test/facturacion?retorno=1",
                payer_email="owner@example.com",
            )
        self.assertEqual(session.reference, "mp-1")
        self.assertEqual(session.checkout_url, "https://mp/sandbox")
        payload = request_mock.call_args.kwargs["payload"]
        self.assertEqual(payload["auto_recurring"]["transaction_amount"], 19990)
        self.assertEqual(payload["auto_recurring"]["frequency"], 1)
        self.assertEqual(payload["auto_recurring"]["frequency_type"], "months")
        self.assertEqual(payload["external_reference"], str(self.company.id))

    def test_get_preapproval_maps_status_and_card(self):
        response = {
            "id": "mp-2", "status": "authorized", "payer_email": "owner@example.com",
            "payment_method_id": "visa", "next_payment_date": "2026-12-01T12:00:00.000-03:00",
        }
        with patch.object(self.gateway, "_request", return_value=response):
            remote = self.gateway.get_preapproval("mp-2")
        self.assertEqual(remote.status, "authorized")
        self.assertEqual(remote.card_brand, "visa")
        self.assertIsNotNone(remote.next_payment_at)

    def test_cancel_preapproval_puts_cancelled(self):
        with patch.object(self.gateway, "_request", return_value={}) as request_mock:
            self.gateway.cancel_preapproval("mp-3")
        request_mock.assert_called_once_with(
            "PUT", "/preapproval/mp-3", payload={"status": "cancelled"},
        )

    def test_list_payments_maps_authorized_payments(self):
        response = {"results": [
            {"id": "auth-1", "preapproval_id": "mp-4", "status": "processed",
             "transaction_amount": 19990, "debit_date": "2026-11-30T10:00:00Z"},
            {"id": "auth-2", "preapproval_id": "mp-4", "status": "rejected",
             "transaction_amount": 19990, "debit_date": "2026-12-30T10:00:00Z"},
        ]}
        with patch.object(self.gateway, "_request", return_value=response):
            payments = self.gateway.list_payments("mp-4")
        self.assertEqual([p.status for p in payments], ["approved", "rejected"])
        self.assertEqual(payments[0].reference, "auth-1")

    def test_missing_token_raises_gateway_error(self):
        gateway = MercadoPagoGateway(access_token="", mode="sandbox")
        with self.assertRaises(GatewayError):
            gateway.get_preapproval("mp-5")
```

- [ ] **Step 2: Ejecutar y verificar que falla**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_gateway.MercadoPagoGatewayTests -v 2
```

Esperado: FAIL por `ModuleNotFoundError: apps.billing.gateway.mercadopago`.

- [ ] **Step 3: Implementar el cliente HTTP**

`backend/apps/billing/gateway/mercadopago.py`:

```python
import json
from datetime import datetime
from decimal import Decimal
from urllib import error, parse, request

from django.conf import settings
from django.utils import timezone

from .base import (
    BillingGateway, CheckoutSession, GatewayError, RemotePayment, RemotePreapproval,
)

STATUS_MAP = {
    "authorized": "authorized",
    "paused": "paused",
    "cancelled": "cancelled",
    "canceled": "cancelled",
    "pending": "pending",
}
PAYMENT_STATUS_MAP = {
    "processed": "approved",
    "approved": "approved",
    "rejected": "rejected",
    "cancelled": "rejected",
}


def _parse_datetime(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


class MercadoPagoGateway(BillingGateway):
    base_url = "https://api.mercadopago.com"

    def __init__(self, access_token=None, mode=None):
        self.access_token = access_token or settings.MERCADOPAGO_ACCESS_TOKEN
        self.mode = (mode or settings.MERCADOPAGO_MODE or "sandbox").lower()
        self.timeout = 20

    def _request(self, method, path, *, params=None, payload=None):
        if not self.access_token:
            raise GatewayError("Mercado Pago no está configurado.")
        url = f"{self.base_url}{path}"
        if params:
            url = f"{url}?{parse.urlencode(params)}"
        body = json.dumps(payload).encode() if payload is not None else None
        req = request.Request(
            url,
            data=body,
            method=method,
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
            },
        )
        try:
            with request.urlopen(req, timeout=self.timeout) as response:
                return json.loads(response.read().decode() or "{}")
        except error.HTTPError as exc:
            raise GatewayError(f"Mercado Pago respondió {exc.code}.") from exc
        except (error.URLError, TimeoutError, ValueError) as exc:
            raise GatewayError("No se pudo contactar a Mercado Pago.") from exc

    def create_preapproval(self, *, company, plan, start_at, back_url,
                           payer_email=""):
        frequency_type = "months"
        frequency = 12 if plan.billing_period == "yearly" else 1
        amount = int(plan.price) if plan.currency == "CLP" else float(plan.price)
        payload = {
            "reason": f"AGENDA · {plan.name}",
            "external_reference": str(company.id),
            "payer_email": payer_email or None,
            "back_url": back_url,
            "status": "pending",
            "auto_recurring": {
                "frequency": frequency,
                "frequency_type": frequency_type,
                "transaction_amount": amount,
                "currency_id": plan.currency,
                "start_date": start_at.isoformat(),
            },
        }
        data = self._request("POST", "/preapproval", payload=payload)
        reference = str(data.get("id", ""))
        if not reference:
            raise GatewayError("Mercado Pago no devolvió el identificador.")
        checkout_url = data.get("sandbox_init_point") if self.mode == "sandbox" else data.get("init_point")
        return CheckoutSession(
            reference=reference,
            checkout_url=checkout_url or data.get("init_point", ""),
        )

    def get_preapproval(self, reference):
        data = self._request("GET", f"/preapproval/{reference}")
        return RemotePreapproval(
            reference=str(data.get("id", reference)),
            status=STATUS_MAP.get(data.get("status", ""), "pending"),
            checkout_url=data.get("init_point", ""),
            next_payment_at=_parse_datetime(data.get("next_payment_date")),
            payer_email=data.get("payer_email", "") or "",
            card_brand=data.get("payment_method_id", "") or "",
            card_last4=data.get("card", {}).get("last_four_digits", "") if isinstance(data.get("card"), dict) else "",
            raw=data,
        )

    def cancel_preapproval(self, reference):
        self._request("PUT", f"/preapproval/{reference}", payload={"status": "cancelled"})

    def update_preapproval_amount(self, reference, amount):
        value = Decimal(str(amount))
        amount = int(value) if value == value.to_integral_value() else float(value)
        self._request(
            "PUT", f"/preapproval/{reference}",
            payload={"auto_recurring": {"transaction_amount": amount}},
        )

    def _map_payment(self, item):
        status = PAYMENT_STATUS_MAP.get(item.get("status", ""))
        if status is None:
            return None
        paid_at = _parse_datetime(item.get("debit_date") or item.get("date_created"))
        return RemotePayment(
            reference=str(item.get("id", "")),
            preapproval_reference=str(item.get("preapproval_id", "")),
            status=status,
            amount=Decimal(str(item.get("transaction_amount", "0"))),
            paid_at=paid_at or timezone.now(),
        )

    def list_payments(self, reference):
        data = self._request(
            "GET", "/authorized_payments/search", params={"preapproval_id": reference},
        )
        payments = (self._map_payment(item) for item in data.get("results", []))
        return [payment for payment in payments if payment is not None]

    def get_authorized_payment(self, payment_id):
        data = self._request("GET", f"/authorized_payments/{payment_id}")
        return self._map_payment(data)
```

- [ ] **Step 4: Ejecutar la prueba**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_gateway -v 2
```

Esperado: 9 pruebas OK (4 de la Task 2 + 5 de Mercado Pago).

- [ ] **Step 5: Verificar que no se filtran tokens**

```bash
git diff -- backend/config/settings.py backend/apps/billing/gateway
```

Esperado: solo lecturas de `os.getenv`; ningún token literal.

---

### Task 4: Snapshot de cobro y bloqueo por método de pago

**Files:**
- Modify: `backend/apps/billing/gating.py`
- Create: `backend/apps/billing/snapshot.py`
- Modify: `backend/apps/billing/tests/utils.py`
- Create: `backend/apps/billing/tests/test_payment_gate.py`

**Interfaces:**
- Consume: `BillingPaymentMethod`, `current_subscription`, `Subscription.GRACE_DAYS`.
- Produce: `PaymentMethodRequired(APIException)` (402, `payment_method_required`).
- Produce: `current_payment_method(company)`, `latest_payment_method(company)`, `requires_payment_method(company, subscription=None) -> bool`.
- Produce: `billing_snapshot(company) -> dict` con `requires_payment_method`, `exempt`, `plan`, `subscription_status`, `trial_ends_at`, `next_charge_at`, `card_last4`, `payment_method_status`, `days_remaining`.
- Cambia: `BillingScenarioMixin.build_billing_scenario(..., billing_exempt=True)` para que las suites existentes sigan verdes.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `backend/apps/billing/tests/test_payment_gate.py`:

```python
from decimal import Decimal

from django.test import TestCase

from apps.billing.models import BillingPaymentMethod
from apps.billing.services import change_plan
from apps.billing.tests.utils import BillingScenarioMixin, make_plan


class PaymentGateTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        self.build_billing_scenario(billing_exempt=False)

    def test_blocks_business_endpoint_without_method(self):
        response = self.client.get("/api/v1/customers/")
        self.assertEqual(response.status_code, 402)
        self.assertEqual(response.data["detail"].code, "payment_method_required")

    def test_courtesy_company_bypasses_requirement(self):
        self.company.billing_exempt = True
        self.company.save(update_fields=["billing_exempt"])
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 200)

    def test_authorized_method_unlocks_panel(self):
        BillingPaymentMethod.objects.create(
            company=self.company, provider_reference="mp-gate-1",
            status=BillingPaymentMethod.Status.AUTHORIZED,
        )
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 200)

    def test_free_plan_does_not_require_method(self):
        free = make_plan("gratis-gate", price="0")
        change_plan(self.subscription, free, actor=self.owner)
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 200)

    def test_billing_endpoints_stay_reachable(self):
        self.assertEqual(self.client.get("/api/v1/subscription/").status_code, 200)
        self.assertEqual(
            self.client.get("/api/v1/subscription/payments/").status_code, 200,
        )

    def test_expired_subscription_keeps_billing_reachable(self):
        self.subscription.trial_ends_at = self.subscription.started_at
        self.subscription.save(update_fields=["trial_ends_at"])
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 402)
        self.assertEqual(self.client.get("/api/v1/subscription/").status_code, 200)

    def test_public_portal_is_not_blocked_by_missing_method(self):
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 402)
        response = self.client.get(f"/api/v1/public/{self.company.slug}/")
        self.assertEqual(response.status_code, 200, response.data)

    def test_cancelled_subscription_does_not_require_method(self):
        self.subscription.cancel_at_period_end = True
        self.subscription.save(update_fields=["cancel_at_period_end"])
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 200)
        from apps.billing.snapshot import billing_snapshot

        data = billing_snapshot(self.company)
        self.assertFalse(data["requires_payment_method"])
        self.assertIsNone(data["next_charge_at"])

    def test_snapshot_reports_requirement_and_plan(self):
        from apps.billing.snapshot import billing_snapshot

        data = billing_snapshot(self.company)
        self.assertTrue(data["requires_payment_method"])
        self.assertFalse(data["exempt"])
        self.assertEqual(data["plan"]["code"], self.plan.code)
        self.assertEqual(Decimal(data["plan"]["price"]), Decimal("19990"))
        self.assertGreater(data["days_remaining"], 0)
```

- [ ] **Step 2: Ejecutar y verificar que falla**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_payment_gate -v 2
```

Esperado: FAIL por `TypeError` del parámetro `billing_exempt` y por el código de error inexistente.

- [ ] **Step 3: Ajustar el mixin de escenarios**

En `backend/apps/billing/tests/utils.py`, cambia la firma y agrega el marcado:

```python
    def build_billing_scenario(self, slug="saas-a", features=None, trial_days=14,
                               plan_price="19990", billing_exempt=True):
        self.company = make_company(slug, f"Empresa {slug}")
        if billing_exempt:
            self.company.billing_exempt = True
            self.company.billing_exempt_reason = "Escenario de prueba"
            self.company.save(update_fields=["billing_exempt", "billing_exempt_reason"])
```

- [ ] **Step 4: Implementar el bloqueo y los helpers**

En `backend/apps/billing/gating.py`, agrega la excepción después de `PlanLimitReached`:

```python
class PaymentMethodRequired(APIException):
    status_code = 402
    default_detail = "Registra un método de pago para usar la empresa."
    default_code = "payment_method_required"
```

Agrega los helpers al final del archivo:

```python
def current_payment_method(company):
    from .models import BillingPaymentMethod

    return (BillingPaymentMethod.objects.filter(
        company=company,
        status__in=[
            BillingPaymentMethod.Status.AUTHORIZED,
            BillingPaymentMethod.Status.PAUSED,
        ],
    ).order_by("-created_at").first())


def latest_payment_method(company):
    from .models import BillingPaymentMethod

    return BillingPaymentMethod.objects.filter(company=company).order_by(
        "-created_at",
    ).first()


def requires_payment_method(company, subscription=None):
    if company.billing_exempt:
        return False
    subscription = subscription or current_subscription(company)
    if subscription is None or subscription.plan.price <= 0:
        return False
    if subscription.cancel_at_period_end:
        return False
    return current_payment_method(company) is None
```

`requires_payment_method` devuelve `False` si la empresa ya canceló: mantiene acceso hasta el fin del período y ya no se le cobrará.

Modifica `enforce_tenant_billing` para que el orden sea: facturación, suscripción, método y módulo. La cortesía **no** se evalúa como un bypass global: solo exime del método de pago (vía `requires_payment_method`), porque una empresa de cortesía con la suscripción vencida debe seguir bloqueada y los módulos fuera de plan deben seguir dando 403.

```python
def enforce_tenant_billing(company, permission):
    """Subscription, plan-module and payment-method gate.

    La cortesía exime solo del cobro: la suscripción vencida y los módulos
    fuera del plan siguen aplicándose.
    """
    subscription = current_subscription(company)
    if permission.startswith("subscription."):
        return subscription
    if subscription is None:
        if Subscription.objects.filter(company=company).exists():
            raise SubscriptionInactive("La suscripción de la empresa finalizó.")
        return None
    if not subscription.is_usable():
        raise SubscriptionInactive()
    if requires_payment_method(company, subscription):
        raise PaymentMethodRequired()
    module = permission.split(".", 1)[0]
    feature = MODULE_FEATURES.get(module)
    if feature and not subscription.has_feature(feature):
        raise PlanFeatureUnavailable(
            f"El plan {subscription.plan.name} no incluye este módulo."
        )
    return subscription
```

- [ ] **Step 5: Crear el snapshot**

`backend/apps/billing/snapshot.py`:

```python
from .gating import (
    current_subscription, latest_payment_method, requires_payment_method,
)


def _iso(value):
    return value.isoformat() if value else None


def billing_snapshot(company):
    subscription = current_subscription(company)
    method = latest_payment_method(company)
    plan = subscription.plan if subscription else None
    trial_active = bool(
        subscription and subscription.status == subscription.Status.TRIALING
        and subscription.trial_ends_at
    )
    next_charge = None
    if subscription and subscription.cancel_at_period_end:
        next_charge = None
    elif method and method.next_payment_at and method.status != method.Status.CANCELLED:
        next_charge = method.next_payment_at
    elif trial_active:
        next_charge = subscription.trial_ends_at
    elif subscription:
        next_charge = subscription.current_period_end
    return {
        "requires_payment_method": requires_payment_method(company, subscription),
        "exempt": company.billing_exempt,
        "plan": {
            "code": plan.code,
            "name": plan.name,
            "price": str(plan.price),
            "currency": plan.currency,
            "billing_period": plan.billing_period,
        } if plan else None,
        "subscription_status": (
            str(subscription.effective_status()) if subscription else None
        ),
        "trial_ends_at": _iso(subscription.trial_ends_at) if subscription else None,
        "next_charge_at": _iso(next_charge),
        "card_last4": (method.card_last4 or None) if method else None,
        "payment_method_status": method.status if method else None,
        "days_remaining": subscription.days_remaining() if subscription else None,
    }
```

- [ ] **Step 6: Ejecutar la prueba nueva y las suites existentes**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_payment_gate -v 2
DJANGO_TESTING=true python manage.py test apps.billing apps.mobile -v 1
```

Esperado: gate OK; `apps.billing` y `apps.mobile` completos OK (el mixin deja las empresas de prueba como cortesía).

---

### Task 5: Servicios de cobro, activación y correos

**Files:**
- Create: `backend/apps/billing/payment_methods.py`
- Create: `backend/apps/billing/notifications.py`
- Create: `backend/apps/billing/tests/test_payment_methods.py`

**Interfaces:**
- Consume: `get_gateway`, `GatewayError`, `record_payment`, `start_subscription`, `cancel_subscription`, `open_subscription`, `billing_snapshot`, `current_payment_method`.
- Produce: `start_checkout(company, actor=None) -> dict({"checkout_url", "reference"})`.
- Produce: `refresh_payment_method(company) -> BillingPaymentMethod | None`.
- Produce: `cancel_payment_method(company, actor=None) -> BillingPaymentMethod | None`.
- Produce: `sync_method_amount(company) -> bool` (actualiza el monto de la preaprobación al cambiar de plan).
- Produce: `reconcile_method(method) -> int`, `maybe_reconcile(company, min_age_minutes=None) -> bool`.
- Produce: `record_gateway_payment(company, remote_payment) -> bool`.
- Produce: `send_card_registered_email(company)`, `send_payment_received_email(company, payment, invoice)`, `send_payment_failed_email(company)`.

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `backend/apps/billing/tests/test_payment_methods.py`:

```python
from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.billing.gateway import (
    fake_add_payment, fake_authorize, get_gateway, reset_fake_state,
)
from apps.billing.models import BillingPaymentMethod, Invoice, Payment, Subscription
from apps.billing.payment_methods import (
    cancel_payment_method, reconcile_method, refresh_payment_method, start_checkout,
)
from apps.billing.tests.utils import BillingScenarioMixin


@override_settings(
    BILLING_GATEWAY="fake",
    AGENDA_WEB_BASE_URL="http://panel.test",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class PaymentMethodServiceTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        reset_fake_state()
        self.build_billing_scenario(billing_exempt=False, trial_days=14)

    def test_checkout_schedules_first_charge_after_trial(self):
        result = start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        self.assertEqual(method.status, BillingPaymentMethod.Status.PENDING)
        self.assertIn(method.provider_reference, result["checkout_url"])
        self.assertGreaterEqual(method.next_payment_at, self.subscription.trial_ends_at)
        remote = get_gateway().get_preapproval(method.provider_reference)
        self.assertEqual(remote.status, "pending")

    def test_refresh_authorizes_and_keeps_trial_until_it_ends(self):
        start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)

        method = refresh_payment_method(self.company)

        self.assertEqual(method.status, BillingPaymentMethod.Status.AUTHORIZED)
        self.assertEqual(method.card_last4, "4242")
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, Subscription.Status.ACTIVE)
        self.assertEqual(self.subscription.current_period_end, self.subscription.trial_ends_at)
        self.assertFalse(self.client.get("/api/v1/customers/").status_code == 402)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("tarjeta", mail.outbox[0].subject.lower())

    def test_reconcile_records_approved_payment_once(self):
        start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)
        refresh_payment_method(self.company)
        fake_add_payment(method.provider_reference, amount="19990")

        method.refresh_from_db()
        self.assertEqual(reconcile_method(method), 1)
        self.assertEqual(Payment.objects.filter(company=self.company).count(), 1)
        self.assertEqual(Invoice.objects.filter(company=self.company).count(), 1)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, Subscription.Status.ACTIVE)
        self.assertGreater(self.subscription.current_period_end, self.subscription.trial_ends_at)
        self.assertEqual(reconcile_method(method), 0)
        self.assertEqual(Payment.objects.filter(company=self.company).count(), 1)

    def test_rejected_payment_marks_past_due_and_sends_email(self):
        start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)
        refresh_payment_method(self.company)
        mail.outbox.clear()
        method.refresh_from_db()
        fake_add_payment(method.provider_reference, amount="19990", status="rejected")

        reconcile_method(method)

        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, Subscription.Status.PAST_DUE)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("cobro", mail.outbox[0].subject.lower())

    def test_cancel_schedules_end_of_period(self):
        start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)
        refresh_payment_method(self.company)

        method = cancel_payment_method(self.company, actor=self.owner)

        self.assertEqual(method.status, BillingPaymentMethod.Status.CANCELLED)
        self.subscription.refresh_from_db()
        self.assertTrue(self.subscription.cancel_at_period_end)
        self.assertFalse(self.subscription.ended_at)

    def test_checkout_recovers_company_without_open_subscription(self):
        self.subscription.ended_at = timezone.now()
        self.subscription.status = Subscription.Status.EXPIRED
        self.subscription.save(update_fields=["ended_at", "status"])
        start_checkout(self.company, actor=self.owner)
        self.assertEqual(
            Subscription.objects.filter(company=self.company, ended_at__isnull=True).count(), 1,
        )

    def test_expired_trial_enters_grace_after_authorization(self):
        self.subscription.trial_ends_at = timezone.now() - timedelta(days=1)
        self.subscription.save(update_fields=["trial_ends_at"])
        start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)
        refresh_payment_method(self.company)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, Subscription.Status.PAST_DUE)
        self.assertTrue(self.subscription.is_usable())
```

- [ ] **Step 2: Ejecutar y verificar que falla**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_payment_methods -v 2
```

Esperado: FAIL por `ModuleNotFoundError: apps.billing.payment_methods`.

- [ ] **Step 3: Implementar los correos**

`backend/apps/billing/notifications.py`:

```python
import logging

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def _owner_email(company):
    membership = (company.memberships.filter(role="owner", active=True)
                  .select_related("user").first())
    return membership.user.email if membership else ""


def _send(company, subject, lines):
    recipient = _owner_email(company)
    if not recipient:
        return False
    try:
        send_mail(
            subject[:200], "\n".join(lines), settings.DEFAULT_FROM_EMAIL,
            [recipient], fail_silently=False,
        )
        return True
    except Exception:
        logger.exception("No se pudo enviar el correo de cobro a %s", recipient)
        return False


def send_card_registered_email(company):
    return _send(company, f"Tarjeta registrada · {company.name}", [
        f"Hola, equipo de {company.name}:",
        "",
        "Registramos correctamente el método de pago de su suscripción.",
        "El primer cobro se realizará al terminar el período de prueba del plan.",
        "",
        "Puedes revisar los detalles en el panel web, sección Facturación.",
    ])


def send_payment_received_email(company, payment, invoice):
    return _send(company, f"Cobro aprobado · {company.name}", [
        f"Hola, equipo de {company.name}:",
        "",
        f"Recibimos un pago de {payment.amount} {payment.currency}.",
        f"Factura: {invoice.number}",
        f"Período: {payment.period_start:%d-%m-%Y} a {payment.period_end:%d-%m-%Y}",
        "",
        "La suscripción quedó activa y el comprobante está disponible en el panel.",
    ])


def send_payment_failed_email(company):
    return _send(company, f"Cobro rechazado · {company.name}", [
        f"Hola, equipo de {company.name}:",
        "",
        "Mercado Pago rechazó el cobro de la suscripción.",
        "Tienes 7 días de gracia para actualizar la tarjeta antes del bloqueo.",
        "",
        f"Ingresa a la sección Facturación: {settings.AGENDA_WEB_BASE_URL}/facturacion",
        "Ahí puedes revisar y actualizar el método de pago.",
    ])
```

- [ ] **Step 4: Implementar los servicios**

`backend/apps/billing/payment_methods.py`:

```python
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.audit.services import record_event

from .gateway import GatewayError, get_gateway
from .gating import current_payment_method, current_subscription
from .models import BillingPaymentMethod, Payment, Subscription
from .notifications import (
    send_card_registered_email, send_payment_failed_email,
    send_payment_received_email,
)
from .services import (
    InvalidSubscriptionState, cancel_subscription, open_subscription,
    record_payment, start_subscription,
)

REMOTE_STATUS = {
    "authorized": BillingPaymentMethod.Status.AUTHORIZED,
    "paused": BillingPaymentMethod.Status.PAUSED,
    "cancelled": BillingPaymentMethod.Status.CANCELLED,
    "pending": BillingPaymentMethod.Status.PENDING,
}


def _back_url():
    return f"{settings.AGENDA_WEB_BASE_URL}/facturacion?retorno=1"


def _owner_email(company):
    membership = (company.memberships.filter(role="owner", active=True)
                  .select_related("user").first())
    return membership.user.email if membership else ""


def start_checkout(company, *, actor=None):
    subscription = open_subscription(company)
    if subscription is None:
        last = (Subscription.objects.filter(company=company).select_related("plan")
                .order_by("-started_at").first())
        if last is None:
            raise InvalidSubscriptionState("La empresa no tiene un plan asignado.")
        subscription = start_subscription(
            company, last.plan, trial_days=0, actor=actor,
        )
    gateway = get_gateway()
    # Una sola preaprobación vigente por empresa: si el cliente vuelve a iniciar el
    # registro (p. ej. para cambiar la tarjeta), anulamos el intento anterior en la
    # pasarela antes de crear el nuevo y evitar el 500 por la restricción única.
    for existing in BillingPaymentMethod.objects.filter(
        company=company,
        status__in=[
            BillingPaymentMethod.Status.PENDING,
            BillingPaymentMethod.Status.AUTHORIZED,
            BillingPaymentMethod.Status.PAUSED,
        ],
    ):
        try:
            gateway.cancel_preapproval(existing.provider_reference)
        except GatewayError:
            pass
        existing.status = BillingPaymentMethod.Status.CANCELLED
        existing.save(update_fields=["status", "updated_at"])
    now = timezone.now()
    trial_active = (
        subscription.status == Subscription.Status.TRIALING
        and subscription.trial_ends_at
        and subscription.trial_ends_at > now
    )
    start_at = subscription.trial_ends_at if trial_active else now + timedelta(minutes=5)
    session = gateway.create_preapproval(
        company=company,
        plan=subscription.plan,
        start_at=start_at,
        back_url=_back_url(),
        payer_email=_owner_email(company),
    )
    method = BillingPaymentMethod.objects.create(
        company=company,
        provider_reference=session.reference,
        next_payment_at=start_at,
        payer_email=_owner_email(company),
    )
    record_event(
        company=company, actor=actor, action="billing.checkout_started",
        instance=method, metadata={"reference": session.reference},
    )
    return {"checkout_url": session.checkout_url, "reference": session.reference}


def _activate_after_authorization(company):
    subscription = open_subscription(company, for_update=True)
    if subscription is None:
        return None
    now = timezone.now()
    if (subscription.status == Subscription.Status.TRIALING
            and subscription.trial_ends_at
            and subscription.trial_ends_at > now):
        subscription.status = Subscription.Status.ACTIVE
        subscription.current_period_start = subscription.trial_ends_at
        subscription.current_period_end = subscription.trial_ends_at
    else:
        subscription.status = Subscription.Status.PAST_DUE
        subscription.current_period_start = now
        subscription.current_period_end = now
    subscription.save(update_fields=[
        "status", "current_period_start", "current_period_end", "updated_at",
    ])
    return subscription


def _apply_remote_status(method, remote):
    previous = method.status
    method.status = REMOTE_STATUS.get(remote.status, method.status)
    method.next_payment_at = remote.next_payment_at or method.next_payment_at
    method.payer_email = remote.payer_email or method.payer_email
    method.card_brand = remote.card_brand or method.card_brand
    method.card_last4 = remote.card_last4 or method.card_last4
    method.last_synced_at = timezone.now()
    method.raw = remote.raw
    method.save(update_fields=[
        "status", "next_payment_at", "payer_email", "card_brand", "card_last4",
        "last_synced_at", "raw", "updated_at",
    ])
    if (method.status == BillingPaymentMethod.Status.AUTHORIZED
            and previous != BillingPaymentMethod.Status.AUTHORIZED):
        _activate_after_authorization(method.company)
        send_card_registered_email(method.company)
        record_event(
            company=method.company, actor=None, action="billing.method_authorized",
            instance=method, metadata={"reference": method.provider_reference},
        )


def refresh_payment_method(company):
    method = (BillingPaymentMethod.objects.filter(company=company)
              .order_by("-created_at").first())
    if method is None:
        return None
    if method.status != BillingPaymentMethod.Status.CANCELLED:
        _apply_remote_status(method, get_gateway().get_preapproval(method.provider_reference))
    return method


def sync_method_amount(company):
    method = current_payment_method(company)
    subscription = current_subscription(company)
    if method is None or subscription is None:
        return False
    try:
        get_gateway().update_preapproval_amount(
            method.provider_reference, subscription.plan.price,
        )
    except GatewayError:
        return False
    return True


def _mark_payment_failed(company):
    subscription = open_subscription(company, for_update=True)
    if subscription is None or subscription.status == Subscription.Status.PAST_DUE:
        return
    subscription.status = Subscription.Status.PAST_DUE
    subscription.save(update_fields=["status", "updated_at"])
    record_event(
        company=company, actor=None, action="billing.payment_failed",
        instance=subscription, metadata={"plan": subscription.plan.code},
    )
    send_payment_failed_email(company)


def record_gateway_payment(company, remote_payment):
    if Payment.objects.filter(
        company=company, reference=remote_payment.reference,
        status=Payment.Status.COMPLETED,
    ).exists():
        return False
    subscription = open_subscription(company)
    if subscription is None:
        return False
    payment = record_payment(
        subscription,
        amount=remote_payment.amount,
        method=Payment.Method.CARD,
        reference=remote_payment.reference,
        paid_at=remote_payment.paid_at,
        description=f"Suscripción {subscription.plan.name}",
    )
    invoice = payment.invoices.first()
    if invoice is not None:
        send_payment_received_email(company, payment, invoice)
    return True


def reconcile_method(method):
    if method.status == BillingPaymentMethod.Status.CANCELLED:
        return 0
    gateway = get_gateway()
    _apply_remote_status(method, gateway.get_preapproval(method.provider_reference))
    if method.status not in {
        BillingPaymentMethod.Status.AUTHORIZED,
        BillingPaymentMethod.Status.PAUSED,
    }:
        return 0
    recorded = 0
    for remote_payment in gateway.list_payments(method.provider_reference):
        if remote_payment.status == "approved":
            if record_gateway_payment(method.company, remote_payment):
                recorded += 1
        elif remote_payment.status == "rejected":
            _mark_payment_failed(method.company)
    return recorded


def maybe_reconcile(company, min_age_minutes=None):
    minutes = (
        settings.BILLING_RECONCILE_INTERVAL_MINUTES
        if min_age_minutes is None else min_age_minutes
    )
    method = (BillingPaymentMethod.objects.filter(
        company=company,
        status__in=[
            BillingPaymentMethod.Status.AUTHORIZED,
            BillingPaymentMethod.Status.PAUSED,
        ],
    ).order_by("-created_at").first())
    if method is None:
        return False
    if (method.last_synced_at
            and method.last_synced_at > timezone.now() - timedelta(minutes=minutes)):
        return False
    try:
        reconcile_method(method)
    except GatewayError:
        return False
    return True


def cancel_payment_method(company, *, actor=None):
    method = current_payment_method(company)
    if method is None:
        return None
    get_gateway().cancel_preapproval(method.provider_reference)
    method.status = BillingPaymentMethod.Status.CANCELLED
    method.last_synced_at = timezone.now()
    method.save(update_fields=["status", "last_synced_at", "updated_at"])
    subscription = current_subscription(company)
    if subscription is not None:
        cancel_subscription(subscription, immediate=False, actor=actor)
    record_event(
        company=company, actor=actor, action="billing.method_cancelled",
        instance=method, metadata={"reference": method.provider_reference},
    )
    return method
```

- [ ] **Step 5: Sincronizar el monto al cambiar de plan**

Agrega esta prueba a `PaymentMethodServiceTests` en `test_payment_methods.py`:

```python
    def test_plan_change_updates_preapproval_amount(self):
        from apps.billing.gateway import fake_preapproval_amount
        from apps.billing.services import change_plan
        from apps.billing.tests.utils import make_plan

        start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)
        refresh_payment_method(self.company)
        other = make_plan("plan-sync-2", price="29990")
        change_plan(self.subscription, other, actor=self.owner)
        self.assertEqual(
            fake_preapproval_amount(method.provider_reference), Decimal("29990"),
        )
```

En `backend/apps/billing/services.py`, dentro de `change_plan`, justo antes del `return subscription` final:

```python
    from .payment_methods import sync_method_amount

    sync_method_amount(subscription.company)
```

La importación es local a propósito: evita el ciclo `services → payment_methods → services`. Si la pasarela falla, `sync_method_amount` devuelve `False` sin romper el cambio de plan.

- [ ] **Step 6: Ejecutar la prueba**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_payment_methods -v 2
```

Esperado: 8 pruebas OK.

- [ ] **Step 7: Regresión de facturación y correos**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing apps.notifications -v 1
```

Esperado: OK.

---

### Task 6: Endpoints de método de pago y checkout falso

**Files:**
- Modify: `backend/apps/billing/views.py`
- Modify: `backend/config/urls.py`
- Create: `backend/apps/billing/tests/test_payment_method_api.py`

**Interfaces:**
- Consume: `start_checkout`, `refresh_payment_method`, `cancel_payment_method`, `billing_snapshot`, `get_gateway`, `GatewayError`, `fake_authorize`.
- Produce: `GET /api/v1/billing/payment-method/` → snapshot.
- Produce: `POST /api/v1/billing/payment-method/checkout/` → 201 `{"checkout_url", "reference"}`.
- Produce: `POST /api/v1/billing/payment-method/refresh/` → snapshot.
- Produce: `POST /api/v1/billing/payment-method/cancel/` → snapshot.
- Produce: `GET /api/v1/billing/fake/checkout/<reference>/` → 302 solo con `BILLING_GATEWAY=fake`.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `backend/apps/billing/tests/test_payment_method_api.py`:

```python
from django.test import TestCase, override_settings

from apps.billing.gateway import fake_authorize, reset_fake_state
from apps.billing.models import BillingPaymentMethod
from apps.billing.tests.utils import BillingScenarioMixin
from apps.identity.models import Membership


@override_settings(BILLING_GATEWAY="fake", AGENDA_WEB_BASE_URL="http://panel.test")
class PaymentMethodApiTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        reset_fake_state()
        self.build_billing_scenario(billing_exempt=False)

    def test_owner_runs_full_activation_flow(self):
        response = self.client.get("/api/v1/billing/payment-method/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["requires_payment_method"])

        response = self.client.post("/api/v1/billing/payment-method/checkout/")
        self.assertEqual(response.status_code, 201, response.data)
        checkout_url = response.data["checkout_url"]
        self.assertIn("/fake/checkout/", checkout_url)

        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)

        response = self.client.post("/api/v1/billing/payment-method/refresh/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["requires_payment_method"])
        self.assertEqual(response.data["card_last4"], "4242")
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 200)

        response = self.client.post("/api/v1/billing/payment-method/cancel/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["payment_method_status"], BillingPaymentMethod.Status.CANCELLED,
        )

    def test_reception_cannot_manage_payment_method(self):
        reception_client, _, _ = self.role_client(
            Membership.Role.RECEPTION, "reception-billing@example.com",
        )
        self.assertEqual(
            reception_client.get("/api/v1/billing/payment-method/").status_code, 200,
        )
        self.assertEqual(
            reception_client.post("/api/v1/billing/payment-method/checkout/").status_code, 403,
        )

    def test_fake_checkout_authorizes_and_redirects(self):
        from urllib.parse import urlparse

        response = self.client.post("/api/v1/billing/payment-method/checkout/")
        path = urlparse(response.data["checkout_url"]).path
        self.assertIn("/api/v1/billing/fake/checkout/", path)
        response = self.client.get(path)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/facturacion?retorno=1", response["Location"])
        method = BillingPaymentMethod.objects.get(company=self.company)
        self.assertEqual(method.status, BillingPaymentMethod.Status.PENDING)

    @override_settings(BILLING_GATEWAY="mercadopago", MERCADOPAGO_ACCESS_TOKEN="")
    def test_checkout_returns_503_when_gateway_unavailable(self):
        response = self.client.post("/api/v1/billing/payment-method/checkout/")
        self.assertEqual(response.status_code, 503)
```

- [ ] **Step 2: Ejecutar y verificar que falla**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_payment_method_api -v 2
```

Esperado: FAIL 404 en las rutas nuevas.

- [ ] **Step 3: Implementar vistas**

En `backend/apps/billing/views.py`, agrega imports y clases:

```python
import logging

from django.conf import settings
from django.http import Http404, HttpResponseRedirect
from rest_framework.exceptions import APIException

from .gateway import GatewayError, fake_authorize, get_gateway
from .payment_methods import (
    cancel_payment_method, refresh_payment_method, start_checkout,
)
from .snapshot import billing_snapshot

logger = logging.getLogger(__name__)
```

`viewsets`, `action`, `status`, `Response`, `APIView`, `AllowAny`, `IsAuthenticated`,
`HasTenantContext` y `HasTenantPermission` ya existen en el archivo. Añade solo las
clases:

```python
class GatewayUnavailable(APIException):
    status_code = 503
    default_detail = "La pasarela de pago no está disponible."
    default_code = "gateway_unavailable"


class BillingSnapshotView(APIView):
    """Lectura del estado de cobro para cualquier miembro de la empresa.

    No usa HasTenantPermission a propósito: recepción y trabajadores también
    quedan bloqueados y necesitan ver la página de activación. Solo se expone
    el snapshot, nunca datos de la tarjeta completos.
    """

    permission_classes = [IsAuthenticated, HasTenantContext]

    def get(self, request):
        return Response(billing_snapshot(tenant_of(request)))


class BillingPaymentMethodViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, HasTenantContext, HasTenantPermission]
    permission_map = {
        "checkout": "subscription.manage",
        "refresh": "subscription.read",
        "cancel": "subscription.manage",
    }

    def get_required_tenant_permission(self):
        return self.permission_map.get(self.action)

    @action(detail=False, methods=["post"])
    def checkout(self, request):
        company = tenant_of(request)
        try:
            result = start_checkout(company, actor=request.user)
        except GatewayError as exc:
            raise GatewayUnavailable(str(exc))
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"])
    def refresh(self, request):
        company = tenant_of(request)
        try:
            refresh_payment_method(company)
        except GatewayError as exc:
            raise GatewayUnavailable(str(exc))
        return Response(billing_snapshot(company))

    @action(detail=False, methods=["post"])
    def cancel(self, request):
        company = tenant_of(request)
        try:
            cancel_payment_method(company, actor=request.user)
        except GatewayError as exc:
            raise GatewayUnavailable(str(exc))
        return Response(billing_snapshot(company))


class FakeCheckoutView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, reference):
        if settings.BILLING_GATEWAY != "fake":
            raise Http404
        back_url = fake_authorize(reference)
        if back_url is None:
            raise Http404
        return HttpResponseRedirect(back_url)
```

- [ ] **Step 4: Registrar rutas**

En `backend/config/urls.py`:

```python
from apps.billing.views import (
    BillingPaymentMethodViewSet, BillingSnapshotView, FakeCheckoutView,
    PublicPlanViewSet, SaasCompanyViewSet, SaasInvoiceViewSet, SaasPaymentViewSet,
    SaasPlanViewSet, SaasSubscriptionViewSet, SaasSummaryView,
    SubscriptionInvoiceViewSet, SubscriptionPaymentViewSet, SubscriptionViewSet,
)
```

```python
router.register("billing/payment-method", BillingPaymentMethodViewSet,
                basename="billing-payment-method")
```

Y antes de `path("api/v1/", include(router.urls))`:

```python
    path("api/v1/billing/payment-method/", BillingSnapshotView.as_view(),
         name="billing-payment-method-snapshot"),
    path("api/v1/billing/fake/checkout/<str:reference>/",
         FakeCheckoutView.as_view(), name="billing-fake-checkout"),
```

La ruta explícita del snapshot va **antes** del `include(router.urls)`: el viewset ya
no expone `list`, así que el router no genera GET para ese prefijo y no hay colisión.

- [ ] **Step 5: Ejecutar la prueba**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_payment_method_api -v 2
```

Esperado: 4 pruebas OK.

---

### Task 7: Webhook firmado de Mercado Pago

**Files:**
- Modify: `backend/apps/billing/views.py`
- Modify: `backend/config/urls.py`
- Create: `backend/apps/billing/tests/test_webhook.py`

**Interfaces:**
- Consume: `verify_mercadopago_signature`, `get_gateway`, `reconcile_method`.
- Produce: `POST /api/v1/billing/mercadopago/webhook/` (público, sin CSRF, firma obligatoria).

- [ ] **Step 1: Escribir la prueba que falla**

Crea `backend/apps/billing/tests/test_webhook.py`:

```python
import hashlib
import hmac
import time
from unittest.mock import patch

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.billing.gateway import fake_add_payment, fake_authorize, reset_fake_state
from apps.billing.models import BillingPaymentMethod, Payment
from apps.billing.payment_methods import refresh_payment_method, start_checkout
from apps.billing.tests.utils import BillingScenarioMixin

SECRET = "webhook-secret"


def signed_headers(data_id, request_id="req-1"):
    ts = str(int(time.time()))
    manifest = f"id:{data_id};request-id:{request_id};ts:{ts};"
    digest = hmac.new(SECRET.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    return {
        "HTTP_X_REQUEST_ID": request_id,
        "HTTP_X_SIGNATURE": f"ts={ts},v1={digest}",
    }


@override_settings(
    BILLING_GATEWAY="fake", MERCADOPAGO_WEBHOOK_SECRET=SECRET,
    AGENDA_WEB_BASE_URL="http://panel.test",
)
class MercadoPagoWebhookTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        reset_fake_state()
        self.build_billing_scenario(billing_exempt=False)
        start_checkout(self.company, actor=self.owner)
        self.method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(self.method.provider_reference)
        refresh_payment_method(self.company)
        self.client = APIClient()

    def test_rejects_invalid_signature(self):
        response = self.client.post(
            "/api/v1/billing/mercadopago/webhook/",
            {"type": "subscription_authorized_payment", "data": {"id": "auth-1"}},
            format="json", HTTP_X_SIGNATURE="ts=1,v1=bad", HTTP_X_REQUEST_ID="req-1",
        )
        self.assertEqual(response.status_code, 401)

    def test_preapproval_event_syncs_method(self):
        response = self.client.post(
            "/api/v1/billing/mercadopago/webhook/",
            {"type": "subscription_preapproval",
             "data": {"id": self.method.provider_reference}},
            format="json", **signed_headers(self.method.provider_reference),
        )
        self.assertEqual(response.status_code, 200)
        self.method.refresh_from_db()
        self.assertEqual(self.method.status, BillingPaymentMethod.Status.AUTHORIZED)

    def test_authorized_payment_event_records_payment(self):
        payment = fake_add_payment(self.method.provider_reference, amount="19990")
        response = self.client.post(
            "/api/v1/billing/mercadopago/webhook/",
            {"type": "subscription_authorized_payment", "data": {"id": payment.reference}},
            format="json", **signed_headers(payment.reference),
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            Payment.objects.filter(company=self.company, reference=payment.reference).exists()
        )
```

- [ ] **Step 2: Ejecutar y verificar que falla**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_webhook -v 2
```

Esperado: FAIL 404.

- [ ] **Step 3: Implementar la vista**

Agrega en `backend/apps/billing/views.py`:

```python
from .gateway.signature import verify_mercadopago_signature
from .payment_methods import reconcile_method


class MercadoPagoWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        data_id = str(
            request.data.get("data", {}).get("id")
            or request.query_params.get("data.id")
            or request.query_params.get("id")
            or ""
        )
        request_id = request.headers.get("x-request-id", "")
        signature = request.headers.get("x-signature", "")
        if not verify_mercadopago_signature(
            signature, request_id, data_id, settings.MERCADOPAGO_WEBHOOK_SECRET,
        ):
            logger.warning(
                "Webhook de Mercado Pago con firma inválida (data_id=%s, request_id=%s)",
                data_id, request_id,
            )
            return Response({"detail": "Firma inválida."}, status=401)

        topic = (
            request.data.get("type") or request.query_params.get("type")
            or request.data.get("topic") or request.query_params.get("topic") or ""
        )
        try:
            if topic == "subscription_preapproval":
                method = BillingPaymentMethod.objects.filter(
                    provider_reference=data_id,
                ).first()
                if method is not None:
                    reconcile_method(method)
            elif topic == "subscription_authorized_payment":
                remote = get_gateway().get_authorized_payment(data_id)
                if remote is not None:
                    method = BillingPaymentMethod.objects.filter(
                        provider_reference=remote.preapproval_reference,
                    ).first()
                    if method is not None:
                        reconcile_method(method)
        except GatewayError:
            return Response({"detail": "Pasarela no disponible."}, status=503)
        return Response({"status": "ok"})
```

Agrega `BillingPaymentMethod` al import existente de `.models`:

```python
from .models import BillingPaymentMethod, Invoice, Payment, Plan, Subscription
```

- [ ] **Step 4: Registrar la ruta**

En `backend/config/urls.py`:

```python
from apps.billing.views import MercadoPagoWebhookView
```

```python
    path("api/v1/billing/mercadopago/webhook/",
         MercadoPagoWebhookView.as_view(), name="mercadopago-webhook"),
```

- [ ] **Step 5: Ejecutar la prueba**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_webhook -v 2
```

Esperado: 3 pruebas OK.

---

### Task 8: Conciliación programada

**Files:**
- Create: `backend/apps/billing/management/commands/billing_reconcile.py`
- Modify: `backend/apps/billing/views.py`
- Modify: `backend/config/urls.py`
- Create: `backend/apps/billing/tests/test_reconcile.py`

**Interfaces:**
- Consume: `maybe_reconcile`, `reconcile_method`, `GatewayError`, `BILLING_RECONCILE_TOKEN`.
- Produce: comando `python manage.py billing_reconcile`.
- Produce: `POST /api/v1/billing/reconcile/` con cabecera `X-Billing-Token`; rechaza 401 si falta o no coincide.

- [ ] **Step 1: Escribir la prueba que falla**

Crea `backend/apps/billing/tests/test_reconcile.py`:

```python
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.billing.gateway import fake_add_payment, fake_authorize, reset_fake_state
from apps.billing.models import BillingPaymentMethod, Payment
from apps.billing.payment_methods import refresh_payment_method, start_checkout
from apps.billing.tests.utils import BillingScenarioMixin

TOKEN = "reconcile-token"


@override_settings(
    BILLING_GATEWAY="fake", BILLING_RECONCILE_TOKEN=TOKEN,
    AGENDA_WEB_BASE_URL="http://panel.test",
)
class ReconcileTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        reset_fake_state()
        self.build_billing_scenario(billing_exempt=False)
        start_checkout(self.company, actor=self.owner)
        self.method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(self.method.provider_reference)
        refresh_payment_method(self.company)
        fake_add_payment(self.method.provider_reference, amount="19990")
        self.public = APIClient()

    def test_command_records_pending_payments(self):
        out = StringIO()
        call_command("billing_reconcile", stdout=out)
        self.assertIn("1 método", out.getvalue())
        self.assertEqual(Payment.objects.filter(company=self.company).count(), 1)

    def test_endpoint_requires_token(self):
        url = "/api/v1/billing/reconcile/"
        self.assertEqual(self.public.post(url).status_code, 401)
        self.assertEqual(
            self.public.post(url, HTTP_X_BILLING_TOKEN="wrong").status_code, 401,
        )

    def test_endpoint_runs_with_token(self):
        response = self.public.post(
            "/api/v1/billing/reconcile/", HTTP_X_BILLING_TOKEN=TOKEN,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["checked"], 1)
        self.assertEqual(Payment.objects.filter(company=self.company).count(), 1)
```

- [ ] **Step 2: Ejecutar y verificar que falla**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_reconcile -v 2
```

Esperado: FAIL por comando y ruta inexistentes.

- [ ] **Step 3: Implementar el comando**

`backend/apps/billing/management/commands/billing_reconcile.py`:

```python
from django.core.management.base import BaseCommand

from apps.billing.gateway import GatewayError
from apps.billing.models import BillingPaymentMethod
from apps.billing.payment_methods import reconcile_method


class Command(BaseCommand):
    help = "Concilia los métodos de pago autorizados con Mercado Pago."

    def handle(self, *args, **options):
        methods = BillingPaymentMethod.objects.filter(
            status__in=[
                BillingPaymentMethod.Status.AUTHORIZED,
                BillingPaymentMethod.Status.PAUSED,
            ],
        ).select_related("company")
        checked = 0
        recorded = 0
        for method in methods:
            checked += 1
            try:
                recorded += reconcile_method(method)
            except GatewayError as exc:
                self.stderr.write(f"{method.provider_reference}: {exc}")
        self.stdout.write(
            f"{checked} método(s) revisado(s), {recorded} pago(s) registrado(s)."
        )
```

Si la carpeta `management/commands` no existe, créala con `__init__.py` en ambos niveles.

- [ ] **Step 4: Implementar el endpoint**

En `backend/apps/billing/views.py`:

```python
class BillingReconcileView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        expected = settings.BILLING_RECONCILE_TOKEN
        if not expected or request.headers.get("x-billing-token") != expected:
            return Response({"detail": "No autorizado."}, status=401)
        methods = BillingPaymentMethod.objects.filter(
            status__in=[
                BillingPaymentMethod.Status.AUTHORIZED,
                BillingPaymentMethod.Status.PAUSED,
            ],
        )
        checked = 0
        recorded = 0
        errors = 0
        for method in methods:
            checked += 1
            try:
                recorded += reconcile_method(method)
            except GatewayError:
                errors += 1
        return Response({
            "checked": checked, "recorded": recorded, "errors": errors,
        })
```

- [ ] **Step 5: Registrar la ruta**

```python
from apps.billing.views import BillingReconcileView
```

```python
    path("api/v1/billing/reconcile/", BillingReconcileView.as_view(),
         name="billing-reconcile"),
```

- [ ] **Step 6: Ejecutar la prueba**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.billing.tests.test_reconcile -v 2
```

Esperado: 3 pruebas OK.

---

### Task 9: Bootstrap con cobro, consola SaaS y regresión

**Files:**
- Modify: `backend/apps/mobile/views.py`
- Modify: `backend/apps/billing/serializers.py`
- Modify: `backend/apps/billing/views.py`
- Modify: `backend/apps/billing/tests/test_billing_api.py` (solo si algún assert de campos cambia)
- Create: `backend/apps/billing/tests/test_saas_billing.py`
- Create: `backend/apps/mobile/tests/test_bootstrap_billing.py`

**Interfaces:**
- Produce: bootstrap con `"billing": billing_snapshot(company)`.
- Produce: `SaasCompanySerializer` con `billing_exempt`, `billing_exempt_reason`, `payment_method`.
- Produce: `CompanyBillingSerializer` y `PATCH /api/v1/saas/companies/{id}/billing/`.
- Produce: `send_payment_method_reminder` en el mensaje de creación SaaS (texto `detail`).

- [ ] **Step 1: Escribir las pruebas que fallan**

Crea `backend/apps/mobile/tests/test_bootstrap_billing.py`:

```python
from django.test import TestCase

from apps.billing.tests.utils import BillingScenarioMixin


class BootstrapBillingTests(BillingScenarioMixin, TestCase):
    def test_bootstrap_includes_billing_and_blocks_nothing(self):
        self.build_billing_scenario(billing_exempt=False)
        response = self.client.get("/api/v1/mobile/bootstrap/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["billing"]["requires_payment_method"])
        self.assertEqual(response.data["billing"]["plan"]["code"], self.plan.code)
```

Crea `backend/apps/billing/tests/test_saas_billing.py`:

```python
from django.test import TestCase
from rest_framework.test import APIClient

from apps.billing.models import BillingPaymentMethod
from apps.billing.tests.utils import (
    BillingScenarioMixin, authenticated_client, make_saas_admin,
)


class SaasBillingTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        self.build_billing_scenario(billing_exempt=False)
        self.admin = make_saas_admin()
        self.saas_client = authenticated_client(self.admin)

    def test_superadmin_sees_exempt_and_payment_method_fields(self):
        BillingPaymentMethod.objects.create(
            company=self.company, provider_reference="mp-console-1",
            status=BillingPaymentMethod.Status.AUTHORIZED, card_last4="4242",
        )
        response = self.saas_client.get("/api/v1/saas/companies/")
        self.assertEqual(response.status_code, 200)
        row = next(item for item in response.data["results"] if item["slug"] == self.company.slug)
        self.assertFalse(row["billing_exempt"])
        self.assertEqual(row["payment_method"]["card_last4"], "4242")

    def test_superadmin_grants_and_revokes_courtesy(self):
        response = self.saas_client.patch(
            f"/api/v1/saas/companies/{self.company.id}/billing/",
            {"billing_exempt": True, "billing_exempt_reason": "Cliente antiguo"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["billing_exempt"])
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 200)

        response = self.saas_client.patch(
            f"/api/v1/saas/companies/{self.company.id}/billing/",
            {"billing_exempt": False},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/customers/").status_code, 402)

    def test_owner_cannot_toggle_courtesy(self):
        response = self.client.patch(
            f"/api/v1/saas/companies/{self.company.id}/billing/",
            {"billing_exempt": True}, format="json",
        )
        self.assertEqual(response.status_code, 403)
```

- [ ] **Step 2: Ejecutar y verificar que fallan**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.mobile.tests.test_bootstrap_billing apps.billing.tests.test_saas_billing -v 2
```

Esperado: FAIL por `KeyError: 'billing'` y 404 en el PATCH.

- [ ] **Step 3: Añadir el bloque de cobro al bootstrap**

En `backend/apps/mobile/views.py`, importa:

```python
from apps.billing.payment_methods import maybe_reconcile
from apps.billing.snapshot import billing_snapshot
```

Dentro de `MobileBootstrapView.get`, después de `billing_state, subscription, features = billing_overview(company)`:

```python
        maybe_reconcile(company)
```

Y en el `return Response({...})`, agrega:

```python
            "billing": billing_snapshot(company),
```

- [ ] **Step 4: Extender el serializer SaaS**

En `backend/apps/billing/serializers.py`, dentro de `SaasCompanySerializer`:

```python
    billing_exempt = serializers.BooleanField(read_only=True)
    billing_exempt_reason = serializers.CharField(read_only=True)
    payment_method = serializers.SerializerMethodField()
```

```python
    def get_payment_method(self, company):
        method = (company.billing_payment_methods.filter(
            status__in=["authorized", "paused", "pending"],
        ).order_by("-created_at").first())
        if method is None:
            return None
        return {
            "status": method.status,
            "card_brand": method.card_brand,
            "card_last4": method.card_last4,
            "next_payment_at": method.next_payment_at,
        }
```

Agrega los campos a `Meta.fields`:

```python
        fields = ["id", "name", "slug", "legal_name", "tax_identifier", "status",
                  "created_at", "updated_at", "subscription",
                  "billing_exempt", "billing_exempt_reason", "payment_method"]
```

Agrega el serializer de escritura:

```python
class CompanyBillingSerializer(serializers.Serializer):
    billing_exempt = serializers.BooleanField()
    billing_exempt_reason = serializers.CharField(
        required=False, allow_blank=True, max_length=240,
    )

    def validate(self, attrs):
        if attrs["billing_exempt"] and not attrs.get("billing_exempt_reason", "").strip():
            raise serializers.ValidationError({
                "billing_exempt_reason": "Indica el motivo de la cortesía.",
            })
        return attrs
```

- [ ] **Step 5: Implementar la acción PATCH en la consola SaaS**

En `backend/apps/billing/views.py`, importa el serializer:

```python
from .serializers import CompanyBillingSerializer
```

Dentro de `SaasCompanyViewSet`:

```python
    @action(detail=True, methods=["patch"], url_path="billing")
    def billing_settings(self, request, pk=None):
        serializer = CompanyBillingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        company = self.get_object()
        previous = company.billing_exempt
        company.billing_exempt = serializer.validated_data["billing_exempt"]
        company.billing_exempt_reason = (
            serializer.validated_data.get("billing_exempt_reason", "").strip()
            if company.billing_exempt else ""
        )
        company.save(update_fields=[
            "billing_exempt", "billing_exempt_reason", "updated_at",
        ])
        record_event(
            company=company, actor=request.user, action="company.billing_exempt_changed",
            instance=company,
            metadata={"previous": previous, "current": company.billing_exempt,
                      "reason": company.billing_exempt_reason},
        )
        return Response(SaasCompanySerializer(company).data)
```

- [ ] **Step 6: Ajustar el mensaje de creación SaaS**

En `backend/apps/billing/views.py`, dentro de `SaasCompanyViewSet.create`, cambia el `detail` a:

```python
            "detail": (
                "Empresa creada. Comparte estas credenciales con el cliente. "
                "Al ingresar por primera vez deberá registrar su método de pago."
            ),
```

- [ ] **Step 7: Ejecutar las pruebas**

```bash
cd backend
DJANGO_TESTING=true python manage.py test apps.mobile.tests.test_bootstrap_billing apps.billing.tests.test_saas_billing -v 2
```

Esperado: 4 pruebas OK.

- [ ] **Step 8: Checkpoint de Fase 1 — regresión completa del backend**

```bash
cd backend
DJANGO_TESTING=true python manage.py test -v 1
```

Esperado: todas las apps OK. Guarda la salida (cantidad de pruebas y resultado) y repórtala a Carlos antes de pasar a la Fase 2.

---

# Fase 2 — Panel web

### Task 10: Tipos, API de cobro y fábricas de prueba

**Files:**
- Modify: `web/src/api/types.ts`
- Create: `web/src/api/billing.ts`
- Modify: `web/src/api/runtime.ts`
- Modify: `web/src/api/queryKeys.ts`
- Modify: `web/src/test/factories.ts`
- Modify: `web/src/features/saas/SaasCompaniesPage.test.tsx` (fixture con campos nuevos)

**Interfaces:**
- Produce: `BillingSnapshot` y `Bootstrap.billing`.
- Produce: `billingApi.snapshot/checkout/refresh/cancel`, `queryKeys.billing(companyId)`.
- Produce en `SaasCompany`: `billing_exempt`, `billing_exempt_reason`, `payment_method`.

- [ ] **Step 1: Agregar los tipos**

En `web/src/api/types.ts`, antes de `export type Bootstrap`:

```ts
export type BillingSnapshot = {
  requires_payment_method: boolean;
  exempt: boolean;
  plan: {
    code: string;
    name: string;
    price: string;
    currency: string;
    billing_period: string;
  } | null;
  subscription_status: string | null;
  trial_ends_at: ISODateTime | null;
  next_charge_at: ISODateTime | null;
  card_last4: string | null;
  payment_method_status: string | null;
  days_remaining: number | null;
};
```

Agrega a `Bootstrap`:

```ts
  billing: BillingSnapshot;
```

En `SaasCompany`:

```ts
  billing_exempt: boolean;
  billing_exempt_reason: string;
  payment_method: {
    status: string;
    card_brand: string;
    card_last4: string;
    next_payment_at: ISODateTime | null;
  } | null;
```

- [ ] **Step 2: Crear la capa API**

`web/src/api/billing.ts`:

```ts
import type { ApiClient } from './client';
import type { BillingSnapshot } from './types';

export function createBillingApi(client: ApiClient) {
  return {
    snapshot: () => client.get<BillingSnapshot>('/api/v1/billing/payment-method/'),
    checkout: () =>
      client.post<{ checkout_url: string; reference: string }>(
        '/api/v1/billing/payment-method/checkout/',
      ),
    refresh: () =>
      client.post<BillingSnapshot>('/api/v1/billing/payment-method/refresh/'),
    cancel: () =>
      client.post<BillingSnapshot>('/api/v1/billing/payment-method/cancel/'),
  };
}
```

En `web/src/api/runtime.ts`:

```ts
import { createBillingApi } from './billing';
```

```ts
export const billingApi = createBillingApi(apiClient);
```

En `web/src/api/queryKeys.ts`, dentro de `queryKeys`:

```ts
  billing: (companyId: UUID) => ['billing', companyId] as const,
```

- [ ] **Step 3: Actualizar las fábricas**

En `web/src/test/factories.ts`, dentro del objeto que devuelve `makeBootstrap`, antes de `...overrides`:

```ts
    billing: {
      requires_payment_method: false,
      exempt: true,
      plan: {
        code: 'pro',
        name: 'Pro',
        price: '19990.00',
        currency: 'CLP',
        billing_period: 'monthly',
      },
      subscription_status: 'trialing',
      trial_ends_at: '2026-12-11T12:00:00Z',
      next_charge_at: '2026-12-11T12:00:00Z',
      card_last4: null,
      payment_method_status: null,
      days_remaining: 14,
    },
```

En `web/src/features/saas/SaasCompaniesPage.test.tsx`, agrega al `companyFixture`:

```ts
  billing_exempt: false,
  billing_exempt_reason: '',
  payment_method: null,
```

- [ ] **Step 4: Compilar y correr pruebas existentes**

```bash
cd web
npm run build
npm test -- --run --maxWorkers=4
```

Esperado: build OK y pruebas existentes OK (puede fallar el typecheck de fixtures que falten; corrígelos agregando los campos nuevos).

---

### Task 11: Guard de cobro

**Files:**
- Modify: `web/src/app/guards.tsx`
- Modify: `web/src/app/guards.test.tsx`

**Interfaces:**
- Consume: `useAuth().bootstrap.billing` (`BillingSnapshot` de la Task 10).
- Produce: `RequirePaymentMethod` (redirige a `/facturacion`). La ruta y el envoltorio se registran en la Task 12, cuando `BillingPage` ya existe.

- [ ] **Step 1: Escribir la prueba que falla**

En `web/src/app/guards.test.tsx`, agrega `makeBootstrap` al import de fábricas y `RequirePaymentMethod` al import de `./guards`:

```tsx
import { makeAuthValue, makeBootstrap } from '../test/factories';
import {
  RequireAuthenticated,
  RequirePaymentMethod,
  RequirePermission,
  RequireReady,
  RequireSaasAdmin,
} from './guards';
```

Al final del archivo, un helper propio y dos pruebas:

```tsx
function renderBillingGuard(bootstrap: ReturnType<typeof makeBootstrap>) {
  render(
    <AuthContext.Provider value={makeAuthValue({ bootstrap })}>
      <MemoryRouter initialEntries={['/agenda']}>
        <Routes>
          <Route
            path="/agenda"
            element={
              <RequirePaymentMethod>
                <p>Contenido privado</p>
              </RequirePaymentMethod>
            }
          />
          <Route path="/facturacion" element={<p>Registro de pago</p>} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  );
}

describe('RequirePaymentMethod', () => {
  test('sin método de pago redirige a facturación', () => {
    const base = makeBootstrap();
    renderBillingGuard({
      ...base,
      billing: { ...base.billing, requires_payment_method: true },
    });
    expect(screen.getByText('Registro de pago')).toBeInTheDocument();
    expect(screen.queryByText('Contenido privado')).not.toBeInTheDocument();
  });

  test('con método de pago o cortesía deja pasar', () => {
    const base = makeBootstrap();
    renderBillingGuard({
      ...base,
      billing: { ...base.billing, requires_payment_method: false, exempt: true },
    });
    expect(screen.getByText('Contenido privado')).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Correr la prueba para verla fallar**

```bash
cd web
npm test -- --run src/app/guards.test.tsx
```

Esperado: FAIL — `RequirePaymentMethod` no existe todavía.

- [ ] **Step 3: Agregar la guardia**

En `web/src/app/guards.tsx`:

```tsx
export function RequirePaymentMethod({ children }: { children: ReactNode }) {
  const { status, bootstrap } = useAuth();
  if (status === 'loading') return <FullPageLoading />;
  if (bootstrap?.billing?.requires_payment_method) {
    return <Navigate to="/facturacion" replace />;
  }
  return <>{children}</>;
}
```

- [ ] **Step 4: Correr la prueba para verla pasar**

```bash
cd web
npm test -- --run src/app/guards.test.tsx
```

Esperado: PASS — 9 pruebas de guardias.

- [ ] **Step 5: Verificar el build**

```bash
cd web
npm run build
```

Esperado: OK. La guardia todavía no se usa; se conecta en la Task 12.

---

### Task 12: Página de facturación y ruta protegida

**Files:**
- Create: `web/src/features/billing/BillingPage.tsx`
- Create: `web/src/features/billing/BillingPage.test.tsx`
- Modify: `web/src/app/router.tsx`

**Interfaces:**
- Consume: `billingApi`, `queryKeys.billing`, `useAuth` (`bootstrap`, `refreshBootstrap`, `logout`), `useQuery`, `useMutation`, `RequirePaymentMethod`.
- Produce: componente `BillingPage` que muestra plan, estado, próximo cobro, tarjeta y acciones de activar/refrescar/cancelar.
- Produce: ruta `/facturacion` fuera de `AppLayout`, accesible sin método, y layout raíz envuelto con `RequirePaymentMethod`.

- [ ] **Step 1: Crear la página**

`web/src/features/billing/BillingPage.tsx`:

```tsx
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';

import { ApiError } from '../../api/client';
import { queryKeys } from '../../api/queryKeys';
import { billingApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Skeleton } from '../../components/ui/Skeleton';

function money(value: string, currency: string) {
  const amount = Number(value);
  return new Intl.NumberFormat('es-CL', {
    style: 'currency', currency, maximumFractionDigits: 0,
  }).format(Number.isFinite(amount) ? amount : 0);
}

function formatDate(value: string | null) {
  if (!value) return '—';
  return new Intl.DateTimeFormat('es-CL', {
    day: '2-digit', month: 'long', year: 'numeric',
  }).format(new Date(value));
}

const STATUS_LABEL: Record<string, string> = {
  trialing: 'En prueba',
  active: 'Activa',
  past_due: 'Pago pendiente',
  expired: 'Vencida',
  canceled: 'Cancelada',
};

export function BillingPage() {
  const { bootstrap, refreshBootstrap, logout } = useAuth();
  const queryClient = useQueryClient();
  const companyId = bootstrap?.company.id ?? '';
  const [checkoutUrl, setCheckoutUrl] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const query = useQuery({
    queryKey: queryKeys.billing(companyId),
    queryFn: () => billingApi.snapshot(),
    enabled: Boolean(companyId),
  });

  const checkout = useMutation({
    mutationFn: () => billingApi.checkout(),
    onSuccess: (data) => {
      setCheckoutUrl(data.checkout_url);
      setNotice('Abre Mercado Pago y registra tu tarjeta.');
    },
  });

  const refresh = useMutation({
    mutationFn: () => billingApi.refresh(),
    onSuccess: async (data) => {
      queryClient.setQueryData(queryKeys.billing(companyId), data);
      await refreshBootstrap();
      if (!data.requires_payment_method) {
        setConfirming(false);
        setNotice('Método de pago registrado. Ya puedes usar el panel.');
      }
    },
  });

  const cancel = useMutation({
    mutationFn: () => billingApi.cancel(),
    onSuccess: async (data) => {
      queryClient.setQueryData(queryKeys.billing(companyId), data);
      await refreshBootstrap();
      setNotice('Suscripción cancelada. Mantiene acceso hasta el fin del período.');
    },
  });

  useEffect(() => {
    if (!bootstrap?.billing?.requires_payment_method) return;
    const returned = new URLSearchParams(window.location.search).get('retorno');
    if (!returned) return;
    setConfirming(true);
    window.history.replaceState({}, '', '/facturacion');
    refresh.mutate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!confirming) return;
    let attempts = 0;
    const timer = window.setInterval(() => {
      attempts += 1;
      refresh.mutate(undefined, {
        onSettled: () => {
          if (attempts >= 12) setConfirming(false);
        },
      });
    }, 5000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [confirming]);

  if (query.isLoading || !bootstrap) {
    return <main className="mx-auto max-w-3xl p-8"><Skeleton rows={6} /></main>;
  }

  if (query.isError) {
    return (
      <main className="mx-auto max-w-3xl p-8">
        <ErrorBanner message={
          query.error instanceof ApiError
            ? query.error.message : 'No se pudo cargar la facturación.'
        } />
      </main>
    );
  }

  const data = query.data!;
  const error = checkout.error ?? refresh.error ?? cancel.error;
  const canManage = bootstrap.permissions.includes('subscription.manage');

  return (
    <main className="min-h-screen bg-surface px-4 py-10">
      <div className="mx-auto max-w-3xl space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-muted">
              {bootstrap.company.display_name}
            </p>
            <h1 className="text-2xl font-bold text-ink">Facturación</h1>
          </div>
          <div className="flex gap-2">
            {!data.requires_payment_method ? (
              <Button variant="secondary" onClick={() => { window.location.href = '/'; }}>
                Volver al panel
              </Button>
            ) : null}
            <Button variant="secondary" onClick={() => logout()}>Salir</Button>
          </div>
        </header>

        {error ? (
          <ErrorBanner message={
            error instanceof ApiError ? error.message
              : 'No se pudo completar la operación.'
          } />
        ) : null}
        {notice ? (
          <p className="rounded-lg border border-line bg-panel px-4 py-3 text-sm text-ink">
            {notice}
          </p>
        ) : null}

        {data.requires_payment_method ? (
          <section className="rounded-xl border border-brand/40 bg-brand-soft p-6">
            <h2 className="text-lg font-semibold text-ink">
              Registra un método de pago para continuar
            </h2>
            <p className="mt-2 text-sm text-muted">
              Tu plan {data.plan?.name ?? ''} se cobrará{' '}
              {data.plan ? money(data.plan.price, data.plan.currency) : ''} al finalizar
              el período de prueba. Sin tarjeta no puedes usar el panel ni la app.
            </p>
            <p className="mt-2 text-xs text-muted">
              La página pública de reservas sigue funcionando mientras regularizas el cobro.
            </p>
            {checkoutUrl ? (
              <a
                className="mt-4 inline-block rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white"
                href={checkoutUrl}
              >
                Continuar en Mercado Pago
              </a>
            ) : (
              <Button className="mt-4" onClick={() => checkout.mutate()} disabled={!canManage || checkout.isPending}>
                Registrar método de pago
              </Button>
            )}
            {!canManage ? (
              <p className="mt-2 text-xs text-muted">
                Solo el propietario o un administrador puede registrar la tarjeta.
              </p>
            ) : null}
            {confirming ? (
              <p className="mt-3 text-sm font-medium text-brand">Confirmando con Mercado Pago…</p>
            ) : null}
            <Button
              className="mt-3"
              variant="secondary"
              onClick={() => { setConfirming(true); refresh.mutate(); }}
              disabled={refresh.isPending}
            >
              Ya registré mi tarjeta
            </Button>
          </section>
        ) : null}

        <section className="rounded-xl border border-line bg-panel p-6">
          <h2 className="text-lg font-semibold text-ink">Suscripción</h2>
          <dl className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase text-muted">Plan</dt>
              <dd className="text-sm font-medium text-ink">
                {data.plan?.name ?? 'Sin plan'}
                {data.plan ? ` · ${money(data.plan.price, data.plan.currency)}` : ''}
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase text-muted">Estado</dt>
              <dd className="text-sm font-medium text-ink">
                {STATUS_LABEL[data.subscription_status ?? ''] ?? data.subscription_status ?? '—'}
                {data.days_remaining !== null ? ` · ${data.days_remaining} días` : ''}
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase text-muted">Próximo cobro</dt>
              <dd className="text-sm font-medium text-ink">{formatDate(data.next_charge_at)}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase text-muted">Método de pago</dt>
              <dd className="text-sm font-medium text-ink">
                {data.card_last4 ? `Tarjeta terminada en ${data.card_last4}` : 'Sin tarjeta'}
              </dd>
            </div>
          </dl>
          {data.payment_method_status === 'paused' ? (
            <p className="mt-4 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
              Mercado Pago pausó el cobro. Actualiza la tarjeta para evitar el bloqueo.
            </p>
          ) : null}
          {!data.requires_payment_method && canManage && data.payment_method_status !== 'cancelled' ? (
            <Button
              className="mt-5"
              variant="secondary"
              onClick={() => cancel.mutate()}
              disabled={cancel.isPending}
            >
              Cancelar suscripción
            </Button>
          ) : null}
        </section>
      </div>
    </main>
  );
}
```

- [ ] **Step 2: Crear la prueba de la página**

`web/src/features/billing/BillingPage.test.tsx`:

```tsx
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, test } from 'vitest';

import type { BillingSnapshot } from '../../api/types';
import { AuthContext } from '../../auth/AuthProvider';
import { makeAuthValue, makeBootstrap } from '../../test/factories';
import { server } from '../../test/server';
import { BillingPage } from './BillingPage';

const required: BillingSnapshot = {
  requires_payment_method: true,
  exempt: false,
  plan: { code: 'pro', name: 'Pro', price: '19990.00', currency: 'CLP', billing_period: 'monthly' },
  subscription_status: 'trialing',
  trial_ends_at: '2026-12-11T12:00:00Z',
  next_charge_at: '2026-12-11T12:00:00Z',
  card_last4: null,
  payment_method_status: null,
  days_remaining: 14,
};

function renderPage(billing = required) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const auth = makeAuthValue({ bootstrap: makeBootstrap({ billing }) });
  render(
    <AuthContext.Provider value={auth}>
      <QueryClientProvider client={queryClient}>
        <BillingPage />
      </QueryClientProvider>
    </AuthContext.Provider>,
  );
}

describe('BillingPage', () => {
  test('pide registrar el método y muestra el enlace de Mercado Pago', async () => {
    server.use(
      http.get('http://api.test/api/v1/billing/payment-method/', () => HttpResponse.json(required)),
      http.post('http://api.test/api/v1/billing/payment-method/checkout/', () =>
        HttpResponse.json({ checkout_url: 'https://mp/checkout/1', reference: '1' }, { status: 201 }),
      ),
    );
    renderPage();
    expect(await screen.findByText(/Registra un método de pago/i)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /Registrar método de pago/i }));
    const link = await screen.findByRole('link', { name: /Continuar en Mercado Pago/i });
    expect(link).toHaveAttribute('href', 'https://mp/checkout/1');
  });

  test('muestra tarjeta y próximo cobro cuando está activo', async () => {
    const active: BillingSnapshot = {
      ...required, requires_payment_method: false, subscription_status: 'active',
      card_last4: '4242', payment_method_status: 'authorized',
    };
    server.use(
      http.get('http://api.test/api/v1/billing/payment-method/', () => HttpResponse.json(active)),
    );
    renderPage(active);
    expect(await screen.findByText(/Tarjeta terminada en 4242/i)).toBeInTheDocument();
    expect(screen.getByText(/11 de diciembre de 2026/i)).toBeInTheDocument();
  });
});
```

- [ ] **Step 3: Ejecutar la prueba**

```bash
cd web
npm test -- --run src/features/billing/BillingPage.test.tsx
```

Esperado: 2 pruebas OK.

- [ ] **Step 4: Registrar la ruta y envolver el layout**

En `web/src/app/router.tsx`, importa `RequirePaymentMethod` y `BillingPage`:

```tsx
import { BillingPage } from '../features/billing/BillingPage';
```

Agrega antes de la ruta `/`:

```tsx
  {
    path: '/facturacion',
    element: (
      <RequireAuthenticated>
        <RequireReady>
          <ForcePasswordChange>
            <BillingPage />
          </ForcePasswordChange>
        </RequireReady>
      </RequireAuthenticated>
    ),
  },
```

Y envuelve el layout raíz:

```tsx
          <ForcePasswordChange>
            <RequirePaymentMethod>
              <AppLayout />
            </RequirePaymentMethod>
          </ForcePasswordChange>
```

- [ ] **Step 5: Build**

```bash
cd web
npm run build
```

Esperado: OK.

---

### Task 13: Enlace en la barra lateral y aviso de gracia

**Files:**
- Modify: `web/src/app/AppLayout.tsx`
- Modify: `web/src/app/AppLayout.test.tsx`

**Interfaces:**
- Consume: `can('subscription.read')`, `bootstrap.billing.subscription_status`.
- Produce: enlace "Facturación" en la barra lateral y banner cuando `past_due`.

- [ ] **Step 1: Agregar la prueba**

En `web/src/app/AppLayout.test.tsx`, agrega `makeBootstrap` al import de factories
(hoy solo importa `makeAuthValue` y `makeCompany`):

```tsx
import { makeAuthValue, makeBootstrap, makeCompany } from '../test/factories';
```

Dentro del primer test, después del assert de "Cambiar contraseña":

```tsx
    expect(screen.getByRole('link', { name: 'Facturación' })).toHaveAttribute(
      'href',
      '/facturacion',
    );
```

Agrega un test nuevo:

```tsx
  test('muestra aviso de pago pendiente', () => {
    const bootstrap = makeBootstrap({
      billing: {
        ...makeBootstrap().billing,
        requires_payment_method: false,
        subscription_status: 'past_due',
        card_last4: '4242',
      },
    });
    renderLayout(makeAuthValue({ bootstrap }));
    expect(screen.getByText(/pago pendiente/i)).toBeInTheDocument();
  });
```

- [ ] **Step 2: Implementar el enlace**

En `web/src/app/AppLayout.tsx`, después del `NavLink` de "Cambiar contraseña":

```tsx
          <NavLink
            to="/facturacion"
            className="mt-1 block px-1 text-xs font-semibold text-brand hover:underline"
          >
            Facturación
          </NavLink>
```

Muéstralo solo si `can('subscription.read')`; para eso el bloque debe ir dentro de un condicional:

```tsx
          {can('subscription.read') ? (
            <NavLink
              to="/facturacion"
              className="mt-1 block px-1 text-xs font-semibold text-brand hover:underline"
            >
              Facturación
            </NavLink>
          ) : null}
```

- [ ] **Step 3: Implementar el banner**

Localiza el `<Outlet />` dentro de `AppLayout` y coloca antes:

```tsx
        {bootstrap?.billing?.subscription_status === 'past_due' ? (
          <div className="border-b border-amber-300 bg-amber-50 px-4 py-2 text-center text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
            Tu suscripción tiene un pago pendiente. Tienes 7 días de gracia;{' '}
            <NavLink className="font-semibold underline" to="/facturacion">
              revisa tu método de pago
            </NavLink>
            .
          </div>
        ) : null}
```

`NavLink` ya está importado en el archivo.

- [ ] **Step 4: Ejecutar las pruebas y lint**

```bash
cd web
npm test -- --run src/app/AppLayout.test.tsx
npm run lint
```

Esperado: pruebas OK y lint sin errores nuevos.

---

### Task 14: Verificación visual de la Fase 2

**Files:**
- No se modifican archivos; solo verificación.

- [ ] **Step 1: Preparar una empresa de prueba no exenta**

Con el backend y el panel detenidos o en ejecución, ejecuta:

```bash
cd backend
python manage.py shell -c "from apps.tenancy.models import Company; c=Company.objects.get(slug='demo'); c.billing_exempt=False; c.billing_exempt_reason=''; c.save(); print(c.slug, c.billing_exempt)"
```

Si `demo` no existe, usa el slug de una empresa con suscripción abierta y plan de precio mayor que cero:

```bash
cd backend
python manage.py shell -c "from apps.billing.models import Subscription; print(list(Subscription.objects.filter(ended_at__isnull=True).values_list('company__slug', 'plan__price')))"
```

- [ ] **Step 2: Levantar backend y panel**

```bash
cd backend
DJANGO_TESTING=false python manage.py runserver 8000
```

En otra terminal:

```bash
cd web
npm run dev
```

- [ ] **Step 3: Recorrido en navegador (claro y oscuro)**

1. Entra a `http://127.0.0.1:5173/login` con el propietario de la empresa de prueba.
2. Verifica que el panel redirige a `/facturacion` y muestra "Registra un método de pago para continuar".
3. Pulsa "Registrar método de pago", abre el enlace "Continuar en Mercado Pago" (FakeGateway) y confirma que vuelve a `/facturacion?retorno=1`.
4. Espera la confirmación o pulsa "Ya registré mi tarjeta"; verifica que aparece "Tarjeta terminada en 4242", el próximo cobro y que "Volver al panel" funciona.
5. Fuerza un estado `past_due` en Django shell:

```bash
cd backend
python manage.py shell -c "from apps.billing.models import Subscription; s=Subscription.objects.filter(company__slug='demo', ended_at__isnull=True).first(); s.status='past_due'; s.save(update_fields=['status']); print(s.status)"
```

6. Recarga el panel y verifica el banner ámbar.
7. Repite los pasos 2-4 en tema oscuro con el botón "Tema oscuro".
8. Restaura el estado:

```bash
cd backend
python manage.py shell -c "from apps.billing.models import Subscription; s=Subscription.objects.filter(company__slug='demo', ended_at__isnull=True).first(); s.status='active'; s.save(update_fields=['status']); print(s.status)"
```

- [ ] **Step 4: Checkpoint de Fase 2**

```bash
cd web
npm test -- --run --maxWorkers=4
npm run build
npm run lint
```

Esperado: todo OK. Reporta a Carlos con captura o descripción de claro/oscuro y espera OK.

---

# Fase 3 — App Flutter

### Task 15: Bootstrap, estado y dependencia `url_launcher`

**Files:**
- Modify: `mobile/pubspec.yaml`
- Modify: `mobile/lib/data/models.dart`
- Modify: `mobile/lib/state/app_state.dart`
- Create: `mobile/test/bootstrap_billing_test.dart`

**Interfaces:**
- Produce: `Bootstrap.billing: Map<String, dynamic>` y getters `requiresPaymentMethod`, `cardLast4`, `nextChargeAt`, `billingPlanName`, `billingAmount`, `billingCurrency`, `billingStatus`.
- Produce: `AppState.billingCheckout() -> Future<String?>`, `AppState.refreshBilling() -> Future<void>`, `AppState.cancelBilling() -> Future<void>`.

- [ ] **Step 1: Agregar la dependencia**

En `mobile/pubspec.yaml`, bajo `dependencies`:

```yaml
  url_launcher: ^6.3.1
```

```bash
cd mobile
flutter pub get
```

- [ ] **Step 2: Escribir la prueba que falla**

`mobile/test/bootstrap_billing_test.dart`:

```dart
import 'package:flutter_test/flutter_test.dart';

import 'package:agenda_mobile/data/models.dart';

void main() {
  test('Bootstrap interpreta el bloque de cobro', () {
    final bootstrap = Bootstrap.fromJson({
      'user': {'email': 'owner@example.com'},
      'company': {'name': 'Estudio'},
      'membership': {'role': 'owner'},
      'permissions': <String>[],
      'features': <String, dynamic>{},
      'modules': <String, dynamic>{},
      'billing_state': 'usable',
      'branches': <dynamic>[],
      'sync_resources': <dynamic>[],
      'server_time': '2026-11-27T12:00:00Z',
      'billing': {
        'requires_payment_method': true,
        'card_last4': null,
        'next_charge_at': '2026-12-11T12:00:00Z',
        'plan': {'name': 'Pro', 'price': '19990.00', 'currency': 'CLP'},
      },
    });

    expect(bootstrap.requiresPaymentMethod, isTrue);
    expect(bootstrap.cardLast4, isNull);
    expect(bootstrap.billingPlanName, 'Pro');
    expect(bootstrap.billingAmount, '19990.00');
    expect(bootstrap.toJson()['billing'], isA<Map<String, dynamic>>());
  });
}
```

- [ ] **Step 3: Ejecutar y verificar que falla**

```bash
cd mobile
flutter test test/bootstrap_billing_test.dart
```

Esperado: FAIL porque `requiresPaymentMethod` no existe.

- [ ] **Step 4: Extender el modelo**

En `mobile/lib/data/models.dart`, agrega al constructor de `Bootstrap`:

```dart
    this.billing = const {},
```

Agrega el campo:

```dart
  final Map<String, dynamic> billing;
```

Agrega los getters después de `mustChangePassword`:

```dart
  bool get requiresPaymentMethod => billing['requires_payment_method'] == true;
  String? get cardLast4 {
    final value = (billing['card_last4'] ?? '').toString();
    return value.isEmpty ? null : value;
  }
  String? get billingPlanName {
    final plan = billing['plan'];
    return plan is Map ? plan['name']?.toString() : null;
  }
  String? get billingAmount {
    final plan = billing['plan'];
    return plan is Map ? plan['price']?.toString() : null;
  }
  String? get billingCurrency {
    final plan = billing['plan'];
    return plan is Map ? plan['currency']?.toString() : null;
  }
  DateTime? get nextChargeAt =>
      DateTime.tryParse((billing['next_charge_at'] ?? '').toString());
  String? get billingStatus =>
      (billing['subscription_status'] ?? '').toString().isEmpty
          ? null
          : billing['subscription_status'].toString();
```

En `Bootstrap.fromJson`, agrega:

```dart
      billing: json['billing'] is Map ? _map(json['billing']) : const {},
```

En `toJson`, agrega:

```dart
    'billing': billing,
```

- [ ] **Step 5: Agregar los métodos al estado**

En `mobile/lib/state/app_state.dart`, después de `refreshAll`:

```dart
  Future<String?> billingCheckout() async {
    try {
      final data = await api.postMap('/api/v1/billing/payment-method/checkout/');
      return data['checkout_url']?.toString();
    } on ApiException catch (error) {
      errorMessage = error.message;
      notifyListeners();
      return null;
    }
  }

  Future<void> refreshBilling() async {
    try {
      await _loadBootstrap();
    } on ApiException catch (error) {
      errorMessage = error.message;
      notifyListeners();
    }
  }

  Future<void> cancelBilling() async {
    try {
      await api.postMap('/api/v1/billing/payment-method/cancel/');
      await _loadBootstrap();
    } on ApiException catch (error) {
      errorMessage = error.message;
      notifyListeners();
    }
  }
```

- [ ] **Step 6: Ejecutar la prueba**

```bash
cd mobile
flutter test test/bootstrap_billing_test.dart
```

Esperado: 1 prueba OK.

- [ ] **Step 7: Regresión de modelos y estado**

```bash
cd mobile
flutter test test/models_test.dart test/app_state_test.dart test/app_state_restore_test.dart
```

Esperado: OK.

---

### Task 16: Pantalla bloqueante de activación

**Files:**
- Create: `mobile/lib/screens/billing_activation_screen.dart`
- Modify: `mobile/lib/app.dart`
- Create: `mobile/test/billing_activation_screen_test.dart`

**Interfaces:**
- Consume: `AppState.bootstrap`, `billingCheckout`, `refreshBilling`, `logout`.
- Produce: `BillingActivationScreen` y bloqueo en `_RootGate`.

- [ ] **Step 1: Implementar la pantalla**

`mobile/lib/screens/billing_activation_screen.dart`:

```dart
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/theme.dart';
import '../state/app_state.dart';
import '../widgets/common.dart';

class BillingActivationScreen extends StatefulWidget {
  const BillingActivationScreen({super.key});

  @override
  State<BillingActivationScreen> createState() => _BillingActivationScreenState();
}

class _BillingActivationScreenState extends State<BillingActivationScreen>
    with WidgetsBindingObserver {
  bool _confirming = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      context.read<AppState>().refreshBilling();
    }
  }

  Future<void> _openCheckout() async {
    final app = context.read<AppState>();
    final url = await app.billingCheckout();
    if (!mounted) return;
    if (url == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(app.errorMessage ?? 'No se pudo abrir Mercado Pago.')),
      );
      return;
    }
    final opened = await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
    if (!mounted) return;
    if (!opened) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('No se pudo abrir el navegador.')),
      );
      return;
    }
    setState(() => _confirming = true);
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final bootstrap = app.bootstrap;
    final amount = bootstrap?.billingAmount;
    final currency = bootstrap?.billingCurrency;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 460),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const AppLogo(),
                  const SizedBox(height: 24),
                  Text(
                    'Activa el cobro de tu plan',
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                  const SizedBox(height: 10),
                  Text(
                    'Para usar ${bootstrap?.companyName ?? 'tu empresa'} en la app '
                    'necesitamos un método de pago. El primer cobro se hará al '
                    'terminar la prueba del plan.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: context.palette.muted, height: 1.4),
                  ),
                  const SizedBox(height: 22),
                  SurfaceCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          bootstrap?.billingPlanName ?? 'Plan actual',
                          style: const TextStyle(fontWeight: FontWeight.w800),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          amount == null ? 'Precio pendiente' : '$amount $currency',
                          style: TextStyle(color: context.palette.muted, fontSize: 13),
                        ),
                        if (bootstrap?.nextChargeAt != null) ...[
                          const SizedBox(height: 8),
                          Text(
                            'Primer cobro: ${_date(bootstrap!.nextChargeAt!)}',
                            style: TextStyle(color: context.palette.muted, fontSize: 12),
                          ),
                        ],
                      ],
                    ),
                  ),
                  const SizedBox(height: 20),
                  FilledButton.icon(
                    onPressed: app.busy ? null : _openCheckout,
                    icon: const Icon(Icons.credit_card_rounded),
                    label: const Text('Registrar método de pago'),
                  ),
                  const SizedBox(height: 10),
                  OutlinedButton(
                    onPressed: () => app.refreshBilling(),
                    child: const Text('Ya registré mi tarjeta'),
                  ),
                  if (_confirming || app.busy) ...[
                    const SizedBox(height: 14),
                    const Center(child: CircularProgressIndicator(strokeWidth: 2)),
                    const SizedBox(height: 8),
                    const Center(child: Text('Confirmando con Mercado Pago…')),
                  ],
                  const SizedBox(height: 8),
                  TextButton(
                    onPressed: () => app.logout(),
                    child: const Text('Cerrar sesión'),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    'La página pública de reservas sigue disponible mientras regularizas el cobro.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: context.palette.muted, fontSize: 11),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  String _date(DateTime value) {
    const months = [
      'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
      'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
    ];
    return '${value.day} de ${months[value.month - 1]} de ${value.year}';
  }
}
```

- [ ] **Step 2: Bloquear el acceso en `_RootGate`**

En `mobile/lib/app.dart`, importa:

```dart
import 'screens/billing_activation_screen.dart';
```

Cambia el caso `AppStatus.ready`:

```dart
      AppStatus.ready => app.bootstrap?.mustChangePassword == true
          ? const ChangePasswordScreen()
          : app.bootstrap?.requiresPaymentMethod == true
              ? const BillingActivationScreen()
              : const HomeShell(),
```

- [ ] **Step 3: Escribir la prueba de la pantalla**

`mobile/test/billing_activation_screen_test.dart`:

```dart
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/billing_activation_screen.dart';
import 'package:agenda_mobile/state/app_state.dart';

Bootstrap _bootstrap() => Bootstrap.fromJson({
      'user': {'email': 'owner@example.com'},
      'company': {'name': 'Estudio Aurora'},
      'membership': {'role': 'owner'},
      'permissions': ['subscription.read', 'subscription.manage'],
      'features': <String, dynamic>{},
      'modules': <String, dynamic>{},
      'billing_state': 'usable',
      'branches': <dynamic>[],
      'sync_resources': <dynamic>[],
      'server_time': '2026-11-27T12:00:00Z',
      'billing': {
        'requires_payment_method': true,
        'plan': {'name': 'Pro', 'price': '19990.00', 'currency': 'CLP'},
        'next_charge_at': '2026-12-11T12:00:00Z',
      },
    });

void main() {
  testWidgets('muestra plan y botón de registro', (tester) async {
    final app = AppState();
    app.bootstrap = _bootstrap();
    await tester.pumpWidget(
      ChangeNotifierProvider<AppState>.value(
        value: app,
        child: const MaterialApp(home: BillingActivationScreen()),
      ),
    );
    expect(find.text('Activa el cobro de tu plan'), findsOneWidget);
    expect(find.text('Pro'), findsOneWidget);
    expect(find.textContaining('Primer cobro'), findsOneWidget);
    expect(find.text('Registrar método de pago'), findsOneWidget);
    expect(find.text('Cerrar sesión'), findsOneWidget);
  });
}
```

- [ ] **Step 4: Ejecutar la prueba y el análisis**

```bash
cd mobile
flutter test test/billing_activation_screen_test.dart
flutter analyze
```

Esperado: 1 prueba OK y analyze sin errores.

---

### Task 17: Sección Facturación en Perfil

**Files:**
- Modify: `mobile/lib/screens/profile_screen.dart`
- Modify: `mobile/test/profile_branding_test.dart` (si el layout esperado cambia)
- Create: `mobile/test/profile_billing_test.dart`

**Interfaces:**
- Consume: `bootstrap.billing`, `BillingActivationScreen`, `AppState.refreshBilling`.
- Produce: tarjeta de suscripción con próximo cobro, últimos 4 y acceso a la activación.

- [ ] **Step 1: Escribir la prueba**

`mobile/test/profile_billing_test.dart`:

```dart
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:agenda_mobile/core/theme.dart';
import 'package:agenda_mobile/data/api_client.dart';
import 'package:agenda_mobile/data/models.dart';
import 'package:agenda_mobile/screens/profile_screen.dart';
import 'package:agenda_mobile/state/app_state.dart';

void main() {
  testWidgets('muestra próximo cobro y tarjeta registrada', (tester) async {
    tester.view.physicalSize = const Size(900, 2400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final app = AppState(api: ApiClient(baseUrl: 'http://fake'))
      ..status = AppStatus.ready;
    app.bootstrap = Bootstrap.fromJson({
      'user': {'email': 'owner@example.com', 'first_name': 'Carlos'},
      'company': {'name': 'Estudio Aurora'},
      'membership': {'role': 'owner', 'role_display': 'Propietario'},
      'permissions': ['subscription.read', 'subscription.manage'],
      'features': <String, dynamic>{},
      'modules': <String, dynamic>{},
      'billing_state': 'usable',
      'subscription': {
        'plan': {'name': 'Pro'},
        'effective_status': 'active',
        'days_remaining': 20,
      },
      'branches': <dynamic>[],
      'sync_resources': <dynamic>[],
      'server_time': '2026-11-27T12:00:00Z',
      'billing': {
        'requires_payment_method': false,
        'card_last4': '4242',
        'next_charge_at': '2026-12-11T12:00:00Z',
        'subscription_status': 'active',
        'plan': {'name': 'Pro', 'price': '19990.00', 'currency': 'CLP'},
      },
    });
    await tester.pumpWidget(
      ChangeNotifierProvider<AppState>.value(
        value: app,
        child: MaterialApp(
          theme: buildAgendaTheme(),
          home: const ProfileScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('Tarjeta terminada en 4242'), findsOneWidget);
    expect(find.textContaining('Próximo cobro'), findsOneWidget);
  });
}
```

- [ ] **Step 2: Ejecutar y verificar que falla**

```bash
cd mobile
flutter test test/profile_billing_test.dart
```

Esperado: FAIL porque no existen los textos.

- [ ] **Step 3: Implementar los textos en la tarjeta de suscripción**

En `mobile/lib/screens/profile_screen.dart`, dentro del `Column` de la tarjeta "Suscripción" (después del `Text` de `_subscriptionLine`), agrega:

```dart
                          if (bootstrap.cardLast4 != null) ...[
                            const SizedBox(height: 6),
                            Text(
                              'Tarjeta terminada en ${bootstrap.cardLast4}',
                              style: TextStyle(
                                color: context.palette.muted,
                                fontSize: 12,
                              ),
                            ),
                          ],
                          if (bootstrap.nextChargeAt != null) ...[
                            const SizedBox(height: 3),
                            Text(
                              'Próximo cobro: ${_shortDate(bootstrap.nextChargeAt!)}',
                              style: TextStyle(
                                color: context.palette.muted,
                                fontSize: 12,
                              ),
                            ),
                          ],
                          if (bootstrap.requiresPaymentMethod) ...[
                            const SizedBox(height: 8),
                            OutlinedButton(
                              onPressed: () => Navigator.of(context).push(
                                MaterialPageRoute(
                                  builder: (_) => const BillingActivationScreen(),
                                ),
                              ),
                              child: const Text('Registrar método de pago'),
                            ),
                          ],
```

Agrega el import:

```dart
import 'billing_activation_screen.dart';
```

Y el helper al final de la clase `ProfileScreen`:

```dart
  static String _shortDate(DateTime value) {
    const months = [
      'ene', 'feb', 'mar', 'abr', 'may', 'jun',
      'jul', 'ago', 'sep', 'oct', 'nov', 'dic',
    ];
    return '${value.day} ${months[value.month - 1]} ${value.year}';
  }
```

- [ ] **Step 4: Ejecutar la prueba**

```bash
cd mobile
flutter test test/profile_billing_test.dart
flutter analyze
```

Esperado: OK.

- [ ] **Step 5: Checkpoint de Fase 3**

```bash
cd mobile
flutter analyze
flutter test
flutter build apk --release
```

Esperado: analyze limpio, toda la suite OK y APK compilado. Reporta a Carlos antes de la Fase 4. **No publiques el APK ni crees releases.**

---

# Fase 4 — Consola SaaS, despliegue y verificación integral

### Task 18: Consola SaaS con cobro y cortesía

**Files:**
- Modify: `web/src/api/saas.ts`
- Modify: `web/src/features/saas/SaasCompaniesPage.tsx`
- Modify: `web/src/features/saas/SaasEditCompanyDialog.tsx`
- Modify: `web/src/features/saas/SaasCompaniesPage.test.tsx`
- Modify: `web/src/features/saas/SaasCompanyCreatedDialog.tsx`

**Interfaces:**
- Consume: `SaasCompany.billing_exempt`, `payment_method`; `PATCH /api/v1/saas/companies/{id}/billing/`.
- Produce: `saasApi.updateBilling(id, {billing_exempt, billing_exempt_reason})`.

- [ ] **Step 1: Agregar la operación a la API**

En `web/src/api/saas.ts`:

```ts
    updateBilling: (
      id: string,
      input: { billing_exempt: boolean; billing_exempt_reason?: string },
    ) => client.patch<SaasCompany>(`/api/v1/saas/companies/${id}/billing/`, input),
```

- [ ] **Step 2: Ampliar el diálogo de edición**

En `web/src/features/saas/SaasEditCompanyDialog.tsx`:

Agrega estados:

```tsx
  const [exempt, setExempt] = useState(false);
  const [exemptReason, setExemptReason] = useState('');
```

En el `useEffect` que sincroniza el formulario:

```tsx
    setExempt(company.billing_exempt);
    setExemptReason(company.billing_exempt_reason);
```

En la mutación, agrega la petición:

```tsx
      if (company && (exempt !== company.billing_exempt
          || exemptReason !== company.billing_exempt_reason)) {
        requests.push(saasApi.updateBilling(company.id, {
          billing_exempt: exempt,
          billing_exempt_reason: exempt ? exemptReason : '',
        }));
      }
```

Después del bloque "Empresa activa":

```tsx
        <div>
          <label
            htmlFor="saas-company-exempt"
            className="flex items-center gap-3 text-sm font-medium text-ink"
          >
            <input
              id="saas-company-exempt"
              type="checkbox"
              className="h-4 w-4 accent-brand"
              checked={exempt}
              onChange={(event) => setExempt(event.target.checked)}
            />
            Marcar como cortesía (no cobrar)
          </label>
          <p className="mt-1 text-xs text-muted">
            La empresa podrá usar el panel sin registrar tarjeta.
          </p>
          {exempt ? (
            <Field label="Motivo de la cortesía" htmlFor="saas-company-exempt-reason">
              <input
                id="saas-company-exempt-reason"
                className="mt-1 w-full rounded-control border border-line bg-panel px-3 py-2 text-sm text-ink"
                value={exemptReason}
                onChange={(event) => setExemptReason(event.target.value)}
                maxLength={240}
              />
            </Field>
          ) : null}
        </div>
```

- [ ] **Step 3: Agregar columnas a la tabla**

En `web/src/features/saas/SaasCompaniesPage.tsx`, agrega dos `<th>` después de "Fin del período":

```tsx
                <th className="px-4 py-3">Cobro</th>
                <th className="px-4 py-3">Próximo cobro</th>
```

Y dos `<td>` en la misma posición del cuerpo:

```tsx
                  <td className="px-4 py-3">
                    {company.billing_exempt ? (
                      <Badge tone="scheduled">Cortesía</Badge>
                    ) : company.payment_method ? (
                      <Badge tone={company.payment_method.status === 'authorized' ? 'active' : 'scheduled'}>
                        {company.payment_method.card_last4
                          ? `•••• ${company.payment_method.card_last4}`
                          : company.payment_method.status}
                      </Badge>
                    ) : (
                      <Badge tone="inactive">Sin tarjeta</Badge>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    {company.billing_exempt
                      ? '—'
                      : company.payment_method?.next_payment_at?.slice(0, 10) ?? '—'}
                  </td>
```

`Badge` en este proyecto solo admite `scheduled | confirmed | completed | canceled | no_show | active | inactive`; no agregues tonos nuevos.

- [ ] **Step 4: Recordatorio al crear empresa**

El resultado de la creación se muestra en `web/src/features/saas/SaasCompanyCreatedDialog.tsx`. Agrega el recordatorio antes del párrafo final "Al primer ingreso se pedirá cambiar la clave…":

```tsx
      <p className="mt-4 rounded-lg border border-line bg-surface px-3 py-2 text-xs text-muted">
        Recuerda al cliente que, al ingresar por primera vez, deberá registrar un método
        de pago para usar el panel y la app. La página pública de reservas seguirá
        funcionando.
      </p>
```

- [ ] **Step 5: Actualizar la prueba de la consola**

En `web/src/features/saas/SaasCompaniesPage.test.tsx`, agrega un handler para el PATCH cuando pruebes la cortesía, y un test:

```tsx
  test('permite marcar cortesía desde el diálogo', async () => {
    useListHandlers([companyFixture]);
    let body: { billing_exempt?: boolean; billing_exempt_reason?: string } | null = null;
    server.use(
      http.patch(
        'http://api.test/api/v1/saas/companies/saas-company-1/billing/',
        async ({ request }) => {
          body = (await request.json()) as typeof body;
          return HttpResponse.json({ ...companyFixture, billing_exempt: true });
        },
      ),
    );
    renderPage();

    await screen.findByText('Estudio Aurora');
    await userEvent.click(screen.getByRole('button', { name: 'Editar' }));
    await userEvent.click(screen.getByLabelText('Marcar como cortesía (no cobrar)'));
    await userEvent.type(screen.getByLabelText('Motivo de la cortesía'), 'Cliente antiguo');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }));

    await waitFor(() =>
      expect(body).toEqual({
        billing_exempt: true,
        billing_exempt_reason: 'Cliente antiguo',
      }),
    );
  });
```

También agrega `billing_exempt: false`, `billing_exempt_reason: ''` y `payment_method: null` al `companyFixture` (Task 10 lo pide; si ya están, no los dupliques).

- [ ] **Step 6: Ejecutar pruebas, build y lint**

```bash
cd web
npm test -- --run src/features/saas/SaasCompaniesPage.test.tsx
npm run build
npm run lint
```

Esperado: OK.

---

### Task 19: Despliegue, variables de entorno y conciliación programada

**Files:**
- Modify: `backend/.env.example`
- Create: `.github/workflows/billing-reconcile.yml`
- Modify: `README.md`

**Interfaces:**
- Produce: workflow `billing-reconcile` cada 30 minutos y manual.
- Documenta: `BILLING_GATEWAY`, `MERCADOPAGO_*`, `BILLING_RECONCILE_TOKEN`, `BILLING_RECONCILE_INTERVAL_MINUTES`.

- [ ] **Step 1: Documentar variables**

En `backend/.env.example`, después de `AGENDA_WEB_BASE_URL`:

```dotenv
# Cobro de suscripciones: fake en desarrollo; mercadopago en producción
BILLING_GATEWAY=fake
MERCADOPAGO_ACCESS_TOKEN=
MERCADOPAGO_PUBLIC_KEY=
MERCADOPAGO_WEBHOOK_SECRET=
MERCADOPAGO_MODE=sandbox
# Token para el endpoint /api/v1/billing/reconcile/ (GitHub Actions)
BILLING_RECONCILE_TOKEN=
BILLING_RECONCILE_INTERVAL_MINUTES=15
# Solo con BILLING_GATEWAY=fake: base para el checkout simulado.
# En el emulador Android usa http://10.0.2.2:8000
BILLING_FAKE_BASE_URL=http://127.0.0.1:8000
```

- [ ] **Step 2: Crear el workflow**

`.github/workflows/billing-reconcile.yml`:

```yaml
name: Conciliar cobros

on:
  schedule:
    - cron: "*/30 * * * *"
  workflow_dispatch:

jobs:
  reconcile:
    runs-on: ubuntu-latest
    steps:
      - name: Disparar conciliación
        env:
          API_URL: ${{ secrets.AGENDA_API_URL }}
          RECONCILE_TOKEN: ${{ secrets.BILLING_RECONCILE_TOKEN }}
        run: |
          if [ -z "$API_URL" ] || [ -z "$RECONCILE_TOKEN" ]; then
            echo "Faltan los secretos AGENDA_API_URL o BILLING_RECONCILE_TOKEN."
            exit 1
          fi
          curl --fail-with-body --silent --show-error \
            -X POST "$API_URL/api/v1/billing/reconcile/" \
            -H "X-Billing-Token: $RECONCILE_TOKEN"
```

- [ ] **Step 3: Actualizar el README**

En la sección "Despliegue en Render", agrega:

```markdown
### Cobro con Mercado Pago

- En Render configura `BILLING_GATEWAY=mercadopago`, `MERCADOPAGO_ACCESS_TOKEN`,
  `MERCADOPAGO_PUBLIC_KEY`, `MERCADOPAGO_WEBHOOK_SECRET`, `MERCADOPAGO_MODE=production`
  y `BILLING_RECONCILE_TOKEN`.
- En Mercado Pago, registra la URL de webhook
  `https://<api>/api/v1/billing/mercadopago/webhook/` para los temas
  `subscription_preapproval` y `subscription_authorized_payment`.
- En GitHub configura los secretos `AGENDA_API_URL` (por ejemplo
  `https://agenda-demo-api.onrender.com`) y `BILLING_RECONCILE_TOKEN`.
  El workflow `.github/workflows/billing-reconcile.yml` concilia cada 30 minutos
  aunque Render esté en plan free; la primera petición puede tardar en despertar
  el servicio.
- Las empresas existentes quedan marcadas como cortesía por la migración; para
  empezar a cobrarles, desactiva la cortesía desde la consola SaaS.
- En desarrollo el registro de tarjeta se simula con el checkout falso
  (`/api/v1/billing/fake/checkout/<reference>/`), abierto desde el panel o la app.
  No existe un comando aparte: el estado de `FakeGateway` vive en memoria del proceso
  del servidor y un comando en otra terminal no lo vería.
```

- [ ] **Step 4: Verificar el YAML y las variables**

```bash
cd backend
grep -n "BILLING_\|MERCADOPAGO_" .env.example
cd ..
grep -n "billing/reconcile\|X-Billing-Token\|cron" .github/workflows/billing-reconcile.yml
```

Esperado: todas las variables presentes y el workflow apunta a la ruta y cabecera correctas. GitHub valida la sintaxis YAML al recibir el archivo.

---

### Task 20: Verificación integral y cierre

**Files:**
- No se modifican archivos.

- [ ] **Step 1: Backend completo**

```bash
cd backend
DJANGO_TESTING=true python manage.py test -v 1
python manage.py makemigrations --check --dry-run
```

Esperado: toda la suite OK y "No changes detected".

- [ ] **Step 2: Web completo**

```bash
cd web
npm test -- --run --maxWorkers=4
npm run build
npm run lint
```

Esperado: todo OK.

- [ ] **Step 3: Flutter completo**

```bash
cd mobile
flutter analyze
flutter test
flutter build apk --release
```

Esperado: analyze limpio, suite OK y APK generado.

- [ ] **Step 4: Recorrido manual final**

1. Con `BILLING_GATEWAY=fake`, crea una empresa desde la consola SaaS con un plan de precio mayor que cero.
2. Entra con ese usuario al panel web; verifica el bloqueo y el registro de tarjeta con el checkout falso.
3. Verifica que la app Flutter también bloquea antes del registro y desbloquea tras refrescar.
4. Comprueba que la página pública `/b/<slug>/` sigue respondiendo aunque la empresa no tenga tarjeta.
5. En la consola SaaS, activa cortesía con motivo y confirma que el panel se desbloquea sin tarjeta; desactívala y confirma que vuelve el bloqueo.
6. Ejecuta `python manage.py billing_reconcile` y revisa que no duplique pagos.

- [ ] **Step 5: Reporte final**

Entrega a Carlos:

- Resumen de archivos creados/modificados por fase.
- Resultado exacto de las suites (números de pruebas y fallos, si hubo).
- Resultado del build web y del APK.
- Riesgos abiertos: credenciales reales de Mercado Pago pendientes, SMTP real pendiente, workflow de GitHub pendiente de secretos, migración de cortesía aplicada a empresas existentes.
- Confirmación explícita de que **no se creó ningún commit, push ni release**.
