# Cobro de suscripciones con Mercado Pago — Diseño

**Fecha:** 2026-11-27
**Estado:** aprobado en conversación, pendiente de revisión del documento
**Ámbito:** backend Django/DRF, panel web (React), app Flutter y consola SaaS

---

## 1. Contexto

AGENDA ya modela planes, suscripciones, pagos y facturas internas (`apps/billing`), y bloquea
la API del tenant con HTTP 402 cuando la suscripción no está vigente. Sin embargo:

- No hay cobro automático: los pagos se registran a mano desde la consola SaaS
  (`record-payment`).
- No existe tarjeta registrada ni pasarela conectada.
- El registro de empresas (superadmin y autoservicio) crea la suscripción de inmediato, en
  prueba o activa según `trial_days` del plan.

El objetivo es que cada empresa pague sola la mensualidad de su plan mediante Mercado Pago, y
que no pueda operar el panel ni la app hasta registrar su método de pago.

## 2. Decisiones acordadas

| Tema | Decisión |
| --- | --- |
| Pasarela | Mercado Pago, suscripciones alojadas (preapproval) con redirección al checkout. |
| Datos de tarjeta | Nunca pasan por nuestros servidores; solo se guarda ID de suscripción, marca, últimos 4 dígitos y correo del pagador. |
| Bloqueo | Panel web y app móvil bloqueados hasta registrar tarjeta. La página pública de reservas sigue funcionando. |
| Primer cobro | Al terminar los días de prueba del plan (`trial_days`). Si el plan no tiene prueba o ya venció, se agenda de inmediato al autorizar la tarjeta. |
| Cobro rechazado | 7 días de gracia (constante existente `GRACE_DAYS = 7`), aviso visible, luego bloqueo. |
| Empresas de cortesía | Marca por empresa editable solo por superadmin: no pide tarjeta, no se cobra y no se bloquea por vencimiento; los límites del plan siguen aplicando. |
| Pruebas | Capa de pasarela con implementación simulada (`FakeGateway`) para desarrollo, CI y verificación local; la real se conecta con credenciales. |
| Conciliación | Webhooks de Mercado Pago + revisión programada vía GitHub Actions (gratis) + revisión al iniciar sesión, porque el cron de Render exige plan pagado. |

## 3. Objetivos y no objetivos

**Objetivos**

1. Registrar una suscripción recurrente en Mercado Pago desde el panel y desde la app.
2. Bloquear server-side (no solo en pantalla) el uso del tenant hasta que exista método
   autorizado, salvo cortesía o plan de precio 0.
3. Registrar cada cobro como `Payment` + `Invoice` internos, de forma idempotente.
4. Aplicar los 7 días de gracia ante rechazos y bloquear al agotarse.
5. Dar al superadmin visibilidad del estado de cobro y control de cortesía.
6. Funcionar completo en desarrollo y pruebas sin credenciales reales.

**No objetivos**

- Factura electrónica ante el SII (las `Invoice` siguen siendo internas).
- Prorrateo en cambios de plan a mitad de periodo (el nuevo monto aplica desde el siguiente
  cobro).
- Varios métodos de pago por empresa, reembolsos desde la interfaz, cobros manuales masivos.
- Gestión avanzada de tarjeta desde la app móvil (queda en el panel web).
- Secuencias de cobranza más allá de aviso en panel/app + correo.

## 4. Arquitectura

```
Panel web / App Flutter
        │  (1) POST checkout → URL del checkout hospedado
        ▼
Django (apps/billing)
        │  (2) crea preapproval vía PaymentGateway
        ▼
Mercado Pago ──(3) usuario autoriza tarjeta en su página──┐
        │                                                  │
        │  (4) webhook firmado                             │
        ▼                                                  │
Django actualiza BillingPaymentMethod, registra cobros      │
y recalcula el estado de la suscripción ◄──────────────────┘
```

### 4.1 Capa de pasarela (`apps/billing/gateway/`)

Interfaz interna con cuatro operaciones:

- `create_preapproval(company, plan, *, start_at, back_url, payer_email) -> {id, checkout_url}`
- `get_preapproval(reference) -> {status, next_payment_at, card_brand, card_last4, payer_email}`
- `cancel_preapproval(reference) -> None`
- `list_payments(reference, since) -> [ {id, status, amount, currency, paid_at, period} ]`

Implementaciones:

- `MercadoPagoGateway`: cliente HTTP delgado (`requests`) contra `api.mercadopago.com`, sin SDK.
  Token solo desde configuración del servidor. Montos CLP se envían como entero (CLP es moneda
  sin decimales).
- `FakeGateway`: estado en memoria/base de datos de prueba; permite simular autorización,
  rechazo, pausa y cancelación para tests y verificación local sin red.

Selección por variable de entorno `BILLING_GATEWAY` (`fake` por defecto en desarrollo y tests,
`mercadopago` en producción).

### 4.2 Modelo de datos (migración nueva)

**`Company` (2 campos nuevos)**

- `billing_exempt: bool = False`
- `billing_exempt_reason: str = ""`

**`BillingPaymentMethod` (nuevo)**

| Campo | Tipo | Notas |
| --- | --- | --- |
| `id` | UUID | PK |
| `company` | FK `Company` | `related_name="payment_methods"` |
| `provider` | char | `"mercadopago"` |
| `provider_reference` | char único | ID de preapproval |
| `status` | char | `pending`, `authorized`, `paused`, `cancelled` |
| `card_brand` | char vacío | p. ej. `visa` |
| `card_last4` | char(4) vacío | |
| `payer_email` | email vacío | |
| `next_payment_at` | datetime nulo | |
| `raw` | JSON | última respuesta relevante de la pasarela |
| `created_at` / `updated_at` | datetime | |

Método vigente = el registro más reciente con estado `authorized` o `paused` de la empresa
(`paused` sigue contando como método registrado; el bloqueo por cobro lo decide el estado de la
suscripción, no el método). Los anteriores quedan como historial.

**Reutilización**: cada cobro aprobado llama a `record_payment(..., method=Payment.Method.CARD,
reference=<id de pago MP>)`; la restricción única `(company, reference)` ya garantiza
idempotencia. `Invoice` se genera igual que hoy (numeración interna).

### 4.3 Regla de bloqueo (server-side)

Nuevo permiso excepcional `PaymentMethodRequired` (HTTP 402, código `payment_method_required`),
evaluado en `enforce_tenant_billing`:

```
si empresa.billing_exempt:                    permitir
si suscripción.plan.price == 0:               permitir
si existe método autorizado vigente:          permitir (siguen aplicando reglas actuales)
si permission empieza con "subscription.":    permitir (para poder pagar)
en otro caso:                                 PaymentMethodRequired
```

Autenticación y bootstrap nunca pasan por este gate. La página pública de reservas usa rutas
públicas y no se modifica.

Las reglas actuales de vencimiento y módulos del plan se mantienen intactas; la de método de
pago se suma antes de ellas.

### 4.4 Estado de la suscripción al registrar tarjeta

Al autorizarse la tarjeta:

- Si el plan tiene prueba vigente (`trial_ends_at > ahora`): la suscripción pasa a `ACTIVE` con
  `current_period_start = ahora` y `current_period_end = trial_ends_at`. Así el primer cobro
  (fin de prueba) extiende el periodo con la lógica existente de `record_payment`, y un rechazo
  entra en los 7 días de gracia de `effective_status`.
- Si no hay prueba o ya venció: `ACTIVE` con periodo estándar y cobro agendado por Mercado Pago
  de inmediato (con la demora mínima que impone la pasarela).

Al cancelar: se cancela la preapproval (no más cobros) y se marca `cancel_at_period_end`; el
acceso dura hasta `current_period_end`.

Si la suscripción ya expiró y la empresa quiere volver: el checkout crea una nueva suscripción
con el mismo plan (la restricción de suscripción abierta única lo permite porque la anterior
está cerrada) y una preapproval nueva.

### 4.5 Endpoints

**Empresa (tenant autenticado)**

| Método y ruta | Permiso | Función |
| --- | --- | --- |
| `GET /api/v1/billing/payment-method/` | `subscription.read` | Estado: método vigente, plan, precio, prueba, próximo cobro, días de gracia |
| `POST /api/v1/billing/payment-method/checkout/` | `subscription.manage` | Crea preapproval y devuelve `checkout_url` |
| `POST /api/v1/billing/payment-method/refresh/` | `subscription.read` | Consulta la pasarela y actualiza estado local (tras volver del checkout / al reanudar la app) |
| `POST /api/v1/billing/payment-method/cancel/` | `subscription.manage` | Cancela preapproval y suscripción a fin de periodo |

**Público**

| Método y ruta | Protección | Función |
| --- | --- | --- |
| `POST /api/v1/billing/mercadopago/webhook/` | Firma HMAC de Mercado Pago; sin autenticación | Procesa `subscription_preapproval` y `subscription_authorized_payment` |
| `POST /api/v1/billing/reconcile/` | Cabecera secreta `BILLING_RECONCILE_TOKEN` | Conciliación programada (GitHub Actions) |

**Consola SaaS**

| Método y ruta | Permiso | Función |
| --- | --- | --- |
| `PATCH /api/v1/saas/companies/{id}/billing/` | `IsSaasAdmin` | Activar/desactivar cortesía con motivo |

`GET /api/v1/saas/companies/` y el bootstrap añaden el bloque de facturación descrito abajo.

### 4.6 Bootstrap y `my-companies`

El bootstrap móvil y la respuesta usada por el panel incluyen:

```json
"billing": {
  "requires_payment_method": true,
  "exempt": false,
  "subscription_status": "trialing",
  "plan": {"code": "profesional", "name": "Profesional", "price": "19990", "currency": "CLP"},
  "trial_ends_at": "2026-12-04T00:00:00Z",
  "next_charge_at": null,
  "card_last4": null
}
```

`requires_payment_method` se calcula con la misma función que el gate, para que cliente y
servidor nunca discrepen.

### 4.7 Webhook

- Valida firma (`x-signature` + `x-request-id` + ID del evento) con el secreto configurado;
  firma inválida responde 401 sin efectos.
- `subscription_preapproval`: actualiza estado del método (`authorized`, `paused`, `cancelled`)
  y datos de tarjeta.
- `subscription_authorized_payment`: consulta el pago en la pasarela, y si está aprobado llama a
  `record_payment`; si está rechazado marca la suscripción en `PAST_DUE` y dispara el aviso.
- Responde 200 ante eventos ya procesados (idempotencia por referencia).
- Todo cambio relevante se audita (`billing.method_*`, `billing.payment_*`).

### 4.8 Conciliación

Comando `billing_reconcile` y endpoint equivalente:

1. Para cada método `authorized`/`paused`: consulta estado actual en la pasarela.
2. Registra cobros aprobados que falten (mismo camino idempotente del webhook).
3. Si detecta cobro rechazado: `PAST_DUE` + aviso.
4. Si el periodo terminó y pasó la gracia: `EXPIRED` (lo resuelve `effective_status`).

Se ejecuta: por webhook, por GitHub Actions cada 30 minutos (endpoint con secreto) y al iniciar
sesión de una empresa con método registrado (máximo una vez cada 15 minutos por empresa).

### 4.9 Correos

Con el módulo de notificaciones existente:

- Cobro aprobado → recibo (plan, monto, periodo, número de factura interna).
- Cobro rechazado → aviso con enlace a `/facturacion` y días de gracia restantes.
- Tarjeta registrada → confirmación breve.

Sin SMTP configurado quedan registrados sin salir, igual que el resto de correos actuales.

## 5. Experiencia

### 5.1 Panel web

- Ruta `/facturacion` con layout mínimo propio, accesible aunque la empresa esté bloqueada.
  Muestra plan, precio, prueba o próximo cobro, método vigente (marca y últimos 4), historial de
  pagos y facturas (API existente), botón "Registrar método de pago" / "Actualizar tarjeta" y
  "Cancelar suscripción" con confirmación.
- Al volver del checkout: estado "Confirmando…", consultas a `refresh` hasta ~60 s, luego
  "Ir al panel".
- Guard de rutas con orden: contraseña temporal → método de pago → panel. Bloqueada la empresa,
  toda ruta redirige a `/facturacion` (solo facturar o salir).
- Enlace "Facturación" en la barra lateral para dueños/gestores; banner con días de gracia si un
  cobro falla.
- Plan de precio 0 o cortesía: la página funciona como gestión, sin bloquear.

### 5.2 App Flutter

- Tras el bootstrap, si `requires_payment_method`, pantalla de activación bloqueante: plan,
  precio, fin de prueba, botón "Registrar método de pago" (abre el checkout con `url_launcher`)
  y cerrar sesión.
- Al reanudar la app después del checkout, llama a `refresh`; si quedó autorizado, continúa al
  inicio.
- En Perfil, sección "Facturación" con estado y próximo cobro. La gestión de tarjeta y
  cancelación quedan en el panel web.

### 5.3 Consola SaaS

- Tabla de empresas: columnas "Cobro" (tarjeta •••• / sin método / cortesía) y "Próximo cobro".
- Diálogo de edición de empresa: interruptor "Sin cobro (cortesía)" + motivo.
- Al crear empresa, el mensaje final recuerda que el cliente debe registrar método de pago al
  ingresar.

## 6. Seguridad

- Token de Mercado Pago solo en el backend; nunca en navegador ni app.
- Datos de tarjeta nunca tocados por nuestros servidores (checkout hospedado).
- Webhook con validación de firma; eventos desconocidos se ignoran y registran.
- Endpoints de empresa siempre con contexto de tenant; cortesía solo con `IsSaasAdmin`.
- Auditoría de: método registrado/actualizado/cancelado, cobro aprobado/rechazado, cortesía
  activada/desactivada, empresa creada (ya existe).
- Conciliación protegida por secreto independiente del token de pago.

## 7. Casos borde

| Caso | Comportamiento |
| --- | --- |
| Checkout abandonado | Empresa sigue bloqueada; puede reintentar |
| Webhook duplicado | Idempotente por `(company, reference)` |
| Firma inválida | 401, sin efectos, registro de intento |
| Pasarela caída al consultar | Último estado conocido; botón reintentar; conciliación corrige |
| Plan precio 0 | Sin bloqueo ni tarjeta |
| Empresa de cortesía | Sin bloqueo ni cobro; límites del plan aplican |
| Prueba vence sin tarjeta | La empresa sigue bloqueada (nunca tuvo método) |
| Primer cobro rechazado tras prueba | `PAST_DUE`, gracia 7 días, aviso, luego bloqueo |
| Cancela suscripción | Sin más cobros; acceso hasta fin de periodo |
| Reingreso tras expirar | Checkout crea suscripción nueva con el mismo plan |
| Cambio de plan con suscripción activa | Se actualiza monto de la preapproval; aplica al siguiente cobro |
| Migración con empresas existentes | La migración de datos marca `billing_exempt=True` a todas las empresas actuales (motivo "cobro activado posteriormente"); Carlos las desmarca cuando corresponda |

## 8. Pruebas

**Backend (pytest + `FakeGateway`)**

- Matriz del gate: con/sin método, prueba vigente/vencida, precio 0, cortesía, gracia de 7 días,
  suscripción expirada.
- Checkout: crea preapproval con monto, moneda y fecha de inicio correctos (prueba 0/vigente/vencida).
- Webhook: firma válida, firma inválida, duplicados, autorización, pausa, cancelación, cobro
  aprobado y rechazado.
- Idempotencia de `record_payment` con referencia repetida.
- Aislamiento: endpoints de facturación de una empresa no exponen datos de otra; cortesía
  rechazada para no superadmin.
- Bootstrap devuelve `billing` correcto.

**Web (Vitest)**

- Guard: bloqueo redirige a `/facturacion`; cortesía y plan 0 no redirigen.
- Página: estados sin método, pendiente, confirmando, autorizado, gracia, cancelada.
- Banner de gracia y enlace en la barra lateral.

**Flutter**

- Pantalla de activación bloqueante y transición tras `refresh` autorizado.

**Verificación manual**

- Navegador claro/oscuro con `FakeGateway` y comando `billing_simulate`.
- Con credenciales de prueba de Mercado Pago: checkout sandbox completo y webhook real.

## 9. Despliegue

Variables nuevas en Render:

- `BILLING_GATEWAY` (`fake` local; `mercadopago` producción)
- `MERCADOPAGO_ACCESS_TOKEN`, `MERCADOPAGO_PUBLIC_KEY`, `MERCADOPAGO_WEBHOOK_SECRET`
- `MERCADOPAGO_MODE` (`sandbox` / `production`)
- `BILLING_RECONCILE_TOKEN`

Webhook: `https://agenda-demo-api.onrender.com/api/v1/billing/mercadopago/webhook/`.

Conciliación: workflow de GitHub Actions cada 30 minutos con el secreto; sin costo y sin depender
del plan pagado de Render.

Requisito externo: cuenta de Mercado Pago de empresa (RUT, cuenta bancaria) para pasar a
`production`.

## 10. Fases de implementación

1. **Backend**: migración, `BillingPaymentMethod`, cortesía, capa de pasarela (`FakeGateway` +
   Mercado Pago), gate, endpoints, webhook, conciliación, pruebas.
2. **Panel web**: página `/facturacion`, guard, banner, enlace lateral, pruebas.
3. **App Flutter**: pantalla de activación, sección en Perfil, pruebas.
4. **Consola SaaS, correos, despliegue y verificación integral** (semilla de variables, workflow
   de conciliación, navegador claro/oscuro).

## 11. Riesgos y pendientes

- Verificar contra la documentación vigente de Mercado Pago: firma del webhook, nombres de
  eventos y campos de preapproval al momento de implementar.
- SMTP real pendiente: los correos de cobro no saldrán hasta configurarlo.
- Render gratis duerme; los webhooks se reintentan y la conciliación cubre huecos, pero el aviso
  puede demorar hasta 30 minutos.
- Las `Invoice` son internas; no reemplazan boleta/factura electrónica del SII.
