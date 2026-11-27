# Rediseño público y marco legal — Diseño

**Fecha:** 2026-11-27
**Estado:** aprobado por Carlos en conversación; pendiente de revisión del presente spec
**Alcance:** login, /precios y alta de plan en web; consentimiento de datos y cookies en web, reserva pública y app Flutter; páginas de términos, privacidad, cookies y reembolsos; guardias contra secretos en el frontend.

---

## 1. Objetivo

1. Rediseñar el acceso y la contratación pública con una dirección visual editorial oscura, más atractiva y detallada que la actual, sin agregar funciones de autenticación nuevas.
2. Incorporar consentimiento explícito del uso de datos en las cuatro superficies donde se recogen datos: alta autoservicio, reserva pública, alta desde consola SaaS y primer ingreso en la app.
3. Publicar términos de uso, política de privacidad, política de cookies y política de reembolsos, con la identidad del responsable editable desde la consola SaaS.
4. Ofrecer un centro de preferencias de cookies con categorías granulares (necesarias y preferencias), sin obligar a aceptar todo ni a rechazar todo.
5. Garantizar que ninguna clave secreta llegue al navegador, a la app o a recursos públicos, con pruebas que lo verifiquen.

### No objetivos

- Recuperación de contraseña desde el login (los endpoints existen, pero no se agrega pantalla en esta fase).
- Analítica, píxeles publicitarios, cookies de marketing o de terceros.
- Editor de texto rico o CMS: los textos legales viven en el repositorio.
- Re-consentimiento masivo en el panel web cuando cambien las versiones legales (sí se re-solicita en la app y en el alta; ver §7).
- Cambios en el cobro, en Mercado Pago o en el plan gratuito vigente.
- Publicación del APK o GitHub Release (sigue sin autorización).

---

## 2. Decisiones tomadas con Carlos

| Tema | Decisión |
|---|---|
| Superficies | Web pública (login y /precios), página pública de reservas, panel autenticado y app Flutter. |
| Consentimiento de datos | Alta autoservicio, reserva pública, alta desde consola SaaS y primer ingreso en app. |
| Cookies | Solo dos categorías: Necesarias (siempre activas) y Preferencias (opcionales). Sin estadísticas ni marketing. |
| Responsable legal | Editable desde la consola SaaS (modelo propio), no variables de entorno ni CMS de textos. |
| Reembolsos | Sin devoluciones voluntarias; solo cobros duplicados o erróneos. Cancelación detiene la renovación y el acceso dura hasta el fin del período. |
| Dirección visual | Editorial oscuro: login en dos paneles y /precios con hero oscuro, plan destacado, FAQ y pie legal. |
| Gestión de textos | Páginas React versionadas en el repositorio; identidad del responsable desde API pública. |
| Alta de plan | Diálogo ampliado en /precios (no página nueva). |

Marco legal: Chile. Ley 19.628 y Ley 21.096, con adecuación a la Ley 21.719 (exigible desde diciembre de 2026) y derechos del consumidor de la Ley 19.496. Fecha de vigencia de los documentos: 2026-11-27, versión 1.0.

---

## 3. Backend

### 3.1 App nueva `apps/legal`

Archivos:

- `backend/apps/legal/__init__.py`, `apps.py`
- `models.py`, `serializers.py`, `views.py`, `admin.py`, `versions.py`
- `migrations/0001_initial.py`
- `tests/` (modelos, API pública, API SaaS, consentimientos)

Registrar en `INSTALLED_APPS` y en `config/urls.py`.

### 3.2 `LegalProfile` (registro único)

| Campo | Tipo | Reglas |
|---|---|---|
| `legal_name` | CharField(180) | Obligatorio. Por defecto `"AGENDA"`. |
| `tax_id` | CharField(20, blank) | RUT u otro identificador tributario; se muestra tal cual. |
| `address` | CharField(240, blank) | Domicilio. |
| `contact_email` | EmailField(blank) | Correo para privacidad y reembolsos. |
| `phone` | CharField(32, blank) | Opcional. |
| `updated_at` | DateTimeField(auto_now) | Fecha de última edición. |

- Se obtiene siempre con `LegalProfile.objects.get_or_create(pk=1)`. No se permiten múltiples filas (pk fija y `save()` que fuerza `pk=1`).
- No se crea fila con datos inventados: los campos distintos de `legal_name` nacen vacíos y Carlos los completa desde la consola SaaS. Las páginas públicas ocultan los campos vacíos y muestran un aviso discreto "Información de contacto pendiente" solo si faltan `contact_email` o `tax_id`. El README incluye el paso "completar datos legales" antes de publicar.
- Las versiones y la fecha viven en `versions.py`:
  ```python
  LEGAL_TERMS_VERSION = "1.0"
  LEGAL_PRIVACY_VERSION = "1.0"
  LEGAL_COOKIE_VERSION = "1.0"
  LEGAL_EFFECTIVE_DATE = "2026-11-27"
  ```

### 3.3 `LegalAcceptance` (evidencia)

| Campo | Tipo | Notas |
|---|---|---|
| `id` | UUID | |
| `kind` | CharField choices | `self_signup`, `saas_provisioning`, `public_booking`, `app_first_login`. |
| `company` | FK `tenancy.Company` PROTECT | Obligatorio; garantiza aislamiento por empresa. |
| `user` | FK `identity.User` SET_NULL, null | Presente en altas y app. |
| `booking` | FK `bookings.Booking` SET_NULL, null | Solo reserva pública. |
| `terms_version` | CharField(16) | Valor del servidor al aceptar. |
| `privacy_version` | CharField(16) | Valor del servidor al aceptar. |
| `accepted_at` | DateTimeField(auto_now_add) | |
| `ip_address` | GenericIPAddressField(null) | `REMOTE_ADDR`, sin confiar en cabeceras del cliente. |
| `user_agent` | CharField(240, blank) | Truncado. |

Índices: `(company, kind)` y `(user, kind)`. No hay endpoint de listado: la evidencia se consulta solo en admin/soporte o por pruebas. Registrar en Django admin en modo lectura.

### 3.4 Endpoints

| Ruta | Método | Permiso | Respuesta |
|---|---|---|---|
| `/api/v1/public/legal/` | GET | AllowAny | `{legal_name, tax_id, address, contact_email, phone, terms_version, privacy_version, cookie_version, effective_date, updated_at, complete}`. `complete` es verdadero si `legal_name`, `tax_id`, `address` y `contact_email` están completos. |
| `/api/v1/saas/legal/` | GET, PATCH | Solo superadmin (misma clase que protege `/api/v1/saas/`) | Perfil completo; PATCH parcial valida correo y largos. Registra `AuditEvent` con `action="legal.profile_updated"` vía `apps.audit.services.record_event` (sin empresa, actor = superadmin). |
| `/api/v1/legal/accept/` | POST | JWT + contexto de empresa | Idempotente por `(user, company, kind, terms_version, privacy_version)`. Devuelve `{accepted_at, terms_version, privacy_version}`. |

**Orden de rutas:** `api/v1/public/legal/` debe declararse antes de `api/v1/public/<slug:slug>/`, y `api/v1/saas/legal/` antes del `include(saas_router.urls)`, para que no las capturen los patrones con slug. Se agrega una prueba que invoca ambas rutas literales.

### 3.5 Consentimiento en los flujos existentes

1. **Alta autoservicio** (`CompanyRegistrationSerializer`): campo `consent = BooleanField()` obligatorio y verdadero. Error de campo: `"Debes aceptar los términos y la política de privacidad."` Al crear, guarda `LegalAcceptance(kind=self_signup)` con empresa, usuario, IP y user-agent. El request ya está disponible en el contexto del serializer; si no, se pasa explícitamente desde `CompanyRegistrationView`.
2. **Alta desde consola SaaS** (`SaasCompanyCreateSerializer`): campo `consent = BooleanField()` obligatorio y verdadero. Error: `"Debes declarar que cuentas con la autorización del cliente."` Guarda `kind=saas_provisioning` con la nueva empresa y el superadmin como usuario.
3. **Reserva pública** (`PublicBookingCreateSerializer`): campo `consent = BooleanField()` obligatorio y verdadero. Error: `"Debes aceptar los términos y la política de privacidad."` `PublicBookingCreateView` crea la aceptación dentro de la misma transacción que la reserva, con `kind=public_booking` y `booking=booking`. Reagendar y cancelar no piden un consentimiento nuevo: la aceptación original cubre la gestión de esa reserva.
4. **Primer ingreso en app:** el bootstrap agrega
   ```json
   "legal": {
     "accepted": false,
     "terms_version": "1.0",
     "privacy_version": "1.0",
     "accepted_at": null,
     "links": {
       "terms": "https://panel/legal/terminos",
       "privacy": "https://panel/legal/privacidad",
       "cookies": "https://panel/legal/cookies",
       "refunds": "https://panel/legal/reembolsos"
     }
   }
   ```
   `accepted` es verdadero si existe una aceptación `app_first_login` del usuario para la empresa activa con las versiones vigentes. Los enlaces se construyen con `settings.AGENDA_WEB_BASE_URL`.

Todos los rechazos son `400` con error en el campo `consent`, compatible con el manejo actual de `ApiError.fields`.

### 3.6 Migración

Una sola migración `0001_initial` con ambos modelos. `makemigrations --check --dry-run` debe ejecutarse **sin** `DJANGO_TESTING` para evitar el falso drift de almacenamiento de pruebas.

---

## 4. Web (React 18 + Vite + Tailwind)

### 4.1 API y tipos

- `PublicLegal` en `web/src/api/types.ts`: los campos del endpoint público.
- `publicAccountsApi.legal()` (o `publicApi`) usa la base `/api/v1`.
- `saasApi.getLegal()` y `saasApi.updateLegal(input)`.
- Claves TanStack: `queryKeys.publicLegal()` y `queryKeys.saasLegal()`.
- `registerCompany` incorpora `consent: boolean`; el tipo de error de campos ya soporta `consent`.

### 4.2 Páginas legales

Rutas públicas en `web/src/app/router.tsx`:

- `/legal/terminos`
- `/legal/privacidad`
- `/legal/cookies`
- `/legal/reembolsos`

Componentes:

- `web/src/features/legal/LegalLayout.tsx`: cabecera con marca AGENDA, navegación entre las cuatro políticas, contenido máximo `max-w-3xl`, bloque de identidad del responsable (`legal_name`, `tax_id`, `address`, `contact_email`, `phone`, fecha de vigencia y versión), enlace a /precios y /login, pie con "Preferencias de cookies".
- `LegalPage` por documento con índice de secciones y anclas. Estilos con tokens existentes (`text-ink`, `text-muted`, `border-line`, `bg-panel`) y ancho de lectura; sin `dark:` (el tema se resuelve por variables).
- Impresión: `@media print` oculta navegación, banner de cookies y pie; el contenido usa fondo blanco y texto negro.
- Mientras carga el perfil legal se muestra un esqueleto solo en el bloque de identidad; si falla, el texto legal se renderiza igual y el bloque muestra "No pudimos cargar los datos del responsable" con botón de reintento. Nunca se bloquea la lectura del documento.

Contenido mínimo (redactado en español, tuteo, frases claras):

1. **Términos de uso:** identificador del responsable; descripción del servicio (agenda, reservas, clientes, equipo, inventario, reportes); cuentas, veracidad y seguridad; planes, precios en CLP y facturación recurrente mediante Mercado Pago; días de prueba del plan; cancelación y acceso hasta el fin del período; uso aceptable; propiedad intelectual; disponibilidad y limitación de responsabilidad; modificaciones con aviso; legislación chilena y tribunales.
2. **Privacidad:** responsable y contacto; categorías de datos (cuenta, empresa, equipo, clientes y reservas que carga la empresa, metadatos de pago —marca, últimos cuatro dígitos y correo del pagador—, registros técnicos y evidencia de consentimiento); finalidades y bases legales (ejecución del contrato, consentimiento, interés legítimo de seguridad); encargados (Mercado Pago, Render y proveedor SMTP) y transferencias internacionales; conservación (cuenta activa; hasta 6 años para registros de facturación; eliminación o anonimización en un plazo de 90 días tras el cierre, salvo obligación legal); derechos de acceso, rectificación, cancelación, oposición y portabilidad, con el correo de contacto; medidas de seguridad; menores; cambios; sección "Si eres cliente de una empresa que usa AGENDA", donde la empresa es responsable y AGENDA encargada.
3. **Cookies:** qué son y que no se usan cookies publicitarias; tabla con nombres y duración (`agenda.web.refresh`, `agenda.web.session`, `agenda.consent.v1`, `agenda.web.theme`, `agenda.booking.notice.v1`, cookies técnicas del servidor cuando correspondan); cómo abrir el centro de preferencias; efecto de rechazar preferencias; control desde el navegador; versión del documento.
4. **Reembolsos:** cobros con Mercado Pago; sin devoluciones voluntarias; corrección de cobros duplicados o erróneos; cancelación detiene la renovación y mantiene el acceso hasta el fin del período; cómo solicitar (correo de contacto, nombre de la empresa, RUT y fecha del cobro; respuesta en hasta 10 días hábiles); los derechos de la Ley 19.496 no se limitan; contracargos.

Textos de consentimiento (visibles en la UI):

- Alta: "Acepto los términos de uso y la política de privacidad, y autorizo el tratamiento de mis datos para crear y administrar mi cuenta."
- Reserva: "Acepto los términos y la política de privacidad y autorizo a {empresa} a usar mis datos para gestionar esta reserva."
- Consola SaaS: "Declaro contar con la autorización del cliente para crear su empresa y tratar los datos de su cuenta."
- App: "He leído y acepto los términos de uso y la política de privacidad."

### 4.3 Centro de cookies

Archivos nuevos:

- `web/src/consent/consentStore.ts`: lectura/escritura de `localStorage["agenda.consent.v1"]` con forma `{version: "1.0", preferences: boolean, updated_at: string}`. Si la versión almacenada no coincide con `LEGAL_COOKIE_VERSION`, el consentimiento se considera inexistente y se vuelve a mostrar el banner. Expone `readConsent`, `writeConsent`, `clearOptionalConsent`.
- `web/src/consent/ConsentProvider.tsx`: contexto con `{consent, preferencesAllowed, bannerOpen, preferencesOpen, acceptAll, rejectOptional, savePreferences, openPreferences, closePreferences}`.
- `web/src/consent/CookieBanner.tsx`: tarjeta fija inferior (`role="region"`, `aria-label="Cookies y almacenamiento"`), no modal y sin oscurecer el contenido. Texto: "Usamos cookies necesarias para tu sesión y, si aceptas, preferencias como el tema. Sin publicidad ni seguimiento." Botones: "Solo necesarias" (secundario), "Aceptar todas" (primario) y "Preferencias" (enlace). En móvil los botones se apilan.
- `web/src/consent/CookiePreferencesDialog.tsx`: dos filas:
  - Necesarias: interruptor activo y deshabilitado; "Sesión, seguridad y funcionamiento de las reservas."
  - Preferencias: interruptor editable; "Recuerda tu tema elegido. Si lo desactivas, se usa el tema de la empresa en cada visita."
  Acciones: "Guardar preferencias", "Aceptar todas", "Solo necesarias"; enlace "Política de cookies"; texto con fecha/versión del consentimiento actual.
- El proveedor se monta sobre el router, de modo que está disponible en rutas públicas y en el panel.

Reglas de comportamiento:

- Sin consentimiento guardado o con versión distinta: banner visible al cargar.
- "Aceptar todas" guarda `preferences: true`; "Solo necesarias" guarda `preferences: false`; "Guardar preferencias" usa el valor del interruptor.
- Reabrir desde "Preferencias de cookies" no borra la elección; el diálogo refleja el estado actual.
- Al pasar de `preferences: true` a `false`, se elimina `agenda.web.theme` y no se vuelve a escribir.
- `ThemeProvider` consulta `preferencesAllowed` antes de leer o escribir `agenda.web.theme`. Si está desactivado, el tema es el de la empresa (`companyMode`) y el botón de tema solo cambia el valor en memoria durante la sesión de la pestaña.
- Comentario obligatorio en `consentStore.ts`: cualquier clave nueva de almacenamiento opcional debe registrarse aquí y en la tabla de la política de cookies.
- `agenda.web.refresh`, `agenda.web.session` y `agenda.consent.v1` son necesarias y no se eliminan al rechazar preferencias.

Puntos de acceso al centro: pie de login, /precios, páginas legales y pie del panel (`AppLayout`); en la consola SaaS, enlace "Legal" en la navegación y "Preferencias de cookies" en el pie del layout.

### 4.4 Login editorial oscuro

Reescribir `web/src/features/auth/LoginPage.tsx`:

- Contenedor `min-h-screen` de dos columnas desde `lg`: izquierda ≈ 52 % y derecha el resto.
- Panel izquierdo `LoginBrandPanel` (nuevo archivo en `features/auth/`), decorativo, con fondo fijo oscuro independiente del tema:
  - Gradiente carbón + halo radial con `--brand-primary` al 18–22 %.
  - Marca "AGENDA", titular "Tu agenda, en orden." y bajada "Reservas, clientes, equipo y cobros en un solo lugar."
  - Tres viñetas con iconos SVG inline: "Agenda y reservas sin choques", "Equipo, horarios y sucursales", "Reportes claros para decidir".
  - Tarjeta de ejemplo estática, `aria-hidden="true"`: "10:30 · Ana Pérez · Corte de pelo · Confirmada" con etiqueta de estado.
  - Texto inferior: "Acceso seguro · Datos protegidos".
- Panel derecho con `bg-panel`, tarjeta sin borde pesado: barra de marca, "Panel del operador", h1 "Bienvenido de nuevo", subtítulo "Accede con tu cuenta de la empresa.", formulario actual (correo, contraseña, error, botón "Entrar" con estados de carga), enlace "¿Aún no tienes cuenta? Ver planes".
- Pie: enlaces a Términos, Privacidad, Reembolsos y "Preferencias de cookies" (abre el diálogo), más "© 2026 AGENDA".
- En móvil (`<lg`) se oculta el panel izquierdo y aparece una franja superior oscura con la marca y el titular; el formulario queda en tarjeta.
- No se agregan campos ni endpoints. Los redirects por `status` se mantienen tal como hoy.

### 4.5 /precios editorial oscuro

Reescribir `web/src/features/public/PublicPricingPage.tsx`:

- Header público compartido (`web/src/features/public/PublicHeader.tsx`) con marca y "Ya tengo cuenta" → /login.
- Hero en `section` con la clase nueva `.public-hero`: fondo oscuro fijo con dos halos rojos suaves, texto blanco. Eyebrow "PLANES", h1 "Agenda para tu negocio", descripción y tres sellos: "Mercado Pago", "Datos protegidos", "Sin permanencia".
- Grid de planes (`md:grid-cols-3` cuando hay tres): tarjeta `bg-panel`, nombre, descripción, precio y período, etiqueta de días de prueba, características como lista con check, botón "Contratar" que abre el diálogo. La tarjeta central recibe borde de marca y cinta "Recomendado" solo si hay exactamente tres planes; con otra cantidad no se destaca ninguna.
- Debajo: acordeón nativo (`<details>`) con cuatro preguntas y respuestas reales:
  - "¿Cómo funciona la prueba?" — cada plan indica sus días; al terminar comienza el cobro del período elegido.
  - "¿Cuándo se cobra?" — el primer cobro ocurre al finalizar la prueba, mediante Mercado Pago.
  - "¿Puedo cancelar?" — sí; la suscripción no se renueva y el acceso continúa hasta el fin del período pagado.
  - "¿Necesito tarjeta para empezar?" — no para crear la cuenta; sí para usar el panel y la app, y la reserva pública sigue funcionando.
- Pie público compartido (`web/src/features/public/PublicFooter.tsx`) con enlaces legales y cookies, "© 2026 AGENDA" y "Hecho en Chile". También se usa en login y en las páginas legales.
- Estados existentes conservados: error de carga, esqueleto, sin planes.

Clases nuevas en `web/src/styles.css` dentro de `@layer components`:

```css
.public-hero {
  background:
    radial-gradient(600px 260px at 15% 0%, color-mix(in srgb, var(--brand-primary) 22%, transparent), transparent 70%),
    radial-gradient(500px 240px at 90% 10%, color-mix(in srgb, var(--brand-primary) 14%, transparent), transparent 70%),
    linear-gradient(135deg, #0b1120 0%, #111827 55%, #1f2937 100%);
  color: #f8fafc;
}
.login-brand-panel { /* mismo tratamiento, versión vertical */ }
```

No se usan imágenes generadas ni recursos externos.

### 4.6 Diálogo de alta ampliado

Modificar `web/src/features/public/SignupDialog.tsx`:

- Diálogo más ancho (`max-w-2xl`), con scroll interno en móvil y sin perder el foco atrapado del componente `Dialog`.
- Secciones:
  1. Encabezado "Contratar plan {nombre}" y descripción "Crea la cuenta de tu empresa. Te enviaremos un correo para activarla."
  2. Tarjeta resumen del plan: precio y período, días de prueba y características (`featureSummary`), con nota "Cobro con Mercado Pago. Puedes cancelar cuando quieras."
  3. Campos: empresa, tu nombre, correo, contraseña (mínimo 12). Se conservan las validaciones actuales.
  4. Consentimiento: casilla no premarcada `id="signup-consent"` con el texto de alta y enlaces a `/legal/terminos` y `/legal/privacidad` (`target="_blank"`, `rel="noreferrer noopener"`). Error de zod y error de servidor en el campo `consent`.
  5. Nota de seguridad: "Tu contraseña se guarda cifrada. AGENDA nunca ve los datos de tu tarjeta: el cobro lo procesa Mercado Pago."
  6. Botón "Crear cuenta" con estado de carga.
  7. Pie compacto "Cómo sigue": "1. Activa tu cuenta desde el correo · 2. Ingresa al panel · 3. Registra tu método de pago".
- Al enviar se incluye `consent: true` en `registerCompany`.
- Estado de éxito: título "Revisa tu correo", correo destino, los tres pasos y "Reenviar enlace" con el mismo comportamiento actual.
- El esquema zod exige `consent` verdadero con mensaje "Debes aceptar los términos y la política de privacidad."

### 4.7 Consola SaaS: sección Legal

- Nueva ruta hija `/saas/legal` con `SaasLegalPage` y pestaña "Legal" en `SaasAdminLayout`.
- Formulario: nombre legal, RUT, domicilio, correo de contacto, teléfono. Guarda con PATCH; muestra "Guardado" y `updated_at`.
- Checklist de completitud (nombre legal, RUT, domicilio, correo) con enlaces a las páginas públicas para previsualizar.
- Aviso ámbar si el perfil está incompleto: "Completa estos datos antes de publicar la plataforma."
- El alta de empresa (`SaasCompanyFormDialog`) incorpora la casilla de declaración de autorización, obligatoria, y envía `consent: true`; el diálogo de empresa creada recuerda que el cliente deberá registrar un método de pago.

---

## 5. Página pública de reservas (Django)

Archivos: `backend/templates/public/booking.html`, `backend/static/public/booking.js`, `backend/static/public/booking.css`, `backend/apps/bookings/public_page.py`.

1. `PublicBookingPageView` agrega al contexto `web_base_url = settings.AGENDA_WEB_BASE_URL` y lo expone en `<main data-web-base-url="...">`.
2. En el formulario de contacto, antes de "Confirmar reserva":
   ```html
   <label class="consent">
     <input type="checkbox" id="booking-consent" required>
     <span>Acepto los <a href="{web}/legal/terminos" target="_blank" rel="noopener noreferrer">términos</a>
     y la <a href="{web}/legal/privacidad" target="_blank" rel="noopener noreferrer">política de privacidad</a>
     y autorizo a {{ branding.display_name }} a usar mis datos para gestionar esta reserva.</span>
   </label>
   ```
   Los enlaces se construyen con `web_base_url`; el texto escapa la marca.
3. `booking.js` envía `consent: checkbox.checked` en el POST. Si el servidor responde 400 por `consent`, muestra el mensaje en el bloque de error existente y enfoca la casilla.
4. Pie: "Reservas en línea · {empresa}" más enlaces Términos · Privacidad · Cookies · Reembolsos · "Preferencias de cookies" (este último abre la política de cookies en la web, no un modal local).
5. Aviso de cookies compacto, cerrable, sobre el pie: "Usamos solo cookies necesarias para procesar tu reserva. Sin publicidad ni seguimiento." Botón "Entendido" y enlace "Política de cookies". Al pulsar "Entendido" guarda `localStorage["agenda.booking.notice.v1"] = "1"`; si ya existe, no se muestra. Este aviso no ofrece toggles porque en esta página no hay almacenamiento opcional; la política explica esa diferencia.
6. Estilos nuevos en `booking.css`: `.consent`, `.cookie-notice`, `.footer-links`; respetan `data-theme` y usan los colores de marca existentes.

---

## 6. Flutter

Archivos: `mobile/lib/state/app_state.dart`, `mobile/lib/data/models.dart`, `mobile/lib/screens/legal_consent_screen.dart` (nuevo), `mobile/lib/screens/privacy_screen.dart` (nuevo), `mobile/lib/screens/profile_screen.dart`, `mobile/lib/app.dart`, `mobile/lib/data/api_client.dart`.

1. `Bootstrap` expone `legalAccepted`, `legalTermsVersion`, `legalPrivacyVersion`, `legalAcceptedAt` y `legalLinks` (mapa de URLs) desde `bootstrap["legal"]`.
2. `AppState.acceptLegal()` hace `POST /api/v1/legal/accept/` con el token actual y vuelve a cargar el bootstrap (o actualiza el estado local) para reflejar la aceptación. Expone `legalAccepted` y `refreshBootstrap()` si ya existe.
3. `_RootGate` en `app.dart`: cuando el estado es `ready` y `legalAccepted` es falso, muestra `LegalConsentScreen` en lugar del shell. Orden: cambio de clave obligatorio → activación de cobro existente → consentimiento legal → app. La pantalla tiene:
   - Título "Antes de continuar", explicación breve del tratamiento de datos.
   - Casilla obligatoria "He leído y acepto los términos de uso y la política de privacidad." con enlaces que abren el navegador (`url_launcher`, `LaunchMode.externalApplication`).
   - Casilla informativa no editable: "La app guarda tu sesión y una copia local de los datos para funcionar sin conexión."
   - Botón "Aceptar y continuar" deshabilitado hasta marcar la casilla; error visible si el POST falla, con reintento.
   - Enlace "Cerrar sesión" para salir sin aceptar.
4. `ProfileScreen` agrega "Privacidad" → `PrivacyScreen`: estado del consentimiento (fecha y versiones), enlaces a las cuatro políticas, explicación de qué se guarda localmente (sesión cifrada, caché por empresa, cola offline), y botón "Revisar consentimiento" para volver a mostrar la pantalla si la versión cambió.
5. No hay toggles de cookies: la app no usa cookies ni rastreadores. La política de cookies lo explica.
6. Pruebas: widget test del gate (no acepta → no entra; acepta → POST y entra), test del modelo `Bootstrap` con el bloque `legal`, y prueba de `PrivacyScreen` con enlaces.

---

## 7. Versiones y re-consentimiento

- Versiones vigentes: términos 1.0, privacidad 1.0, cookies 1.0; vigencia 2026-11-27.
- Alta web y reserva guardan las versiones del servidor en la evidencia.
- La app vuelve a pedir consentimiento si `accepted` es falso para las versiones vigentes.
- El banner de cookies reaparece si la versión almacenada difiere de `LEGAL_COOKIE_VERSION`.
- Al cambiar materialmente los documentos se actualizan las constantes de backend y la fecha visible de las páginas; no se implementa re-consentimiento masivo del panel web en esta fase.

---

## 8. Secretos y variables públicas

Inventario actual verificado:

- Públicas: `VITE_API_BASE_URL` y `VITE_MOBILE_APK_URL`. Ninguna otra variable `VITE_` existe en `.env`, `.env.example`, `.env.e2e`, `.env.e2e.example`, `.env.production.example` ni `.env.test`.
- Secretas (solo backend): `SECRET_KEY`, `DATABASE_URL` (futuro), `MERCADOPAGO_ACCESS_TOKEN`, `MERCADOPAGO_PUBLIC_KEY`, `MERCADOPAGO_WEBHOOK_SECRET`, `BILLING_RECONCILE_TOKEN`, credenciales SMTP.

Guardias nuevas:

1. `web/src/test/secrets.test.ts`: recorre `src/` y los archivos `.env*` de `web/` y falla si encuentra claves que coincidan con `VITE_[A-Z0-9_]*(SECRET|TOKEN|PASSWORD|PRIVATE|KEY)`, con lista blanca explícita `VITE_API_BASE_URL` y `VITE_MOBILE_APK_URL`. El mensaje indica el archivo y la variable.
2. `backend/apps/legal/tests/test_public_payload.py`: recorre `/api/v1/public/legal/`, `/api/v1/public/plans/`, el payload público de empresa y el HTML de `/b/<slug>/`; falla si aparece el valor de `settings.MERCADOPAGO_ACCESS_TOKEN`, `MERCADOPAGO_WEBHOOK_SECRET` o las claves `access_token`, `client_secret`, `webhook_secret`.
3. `README.md`: sección "Variables públicas y secretos" con la regla "todo lo que empieza con VITE_ es público", la lista anterior y la prohibición de poner tokens en Flutter; sección "Datos legales" con el paso de completar el perfil desde la consola.

El consentimiento en el navegador guarda solo categorías, versión y fecha; nunca correo, IP ni datos de pago. La IP y el user-agent quedan únicamente en la base de datos como evidencia.

---

## 9. Accesibilidad y experiencia

- Contraste AA en claro y oscuro; el hero y el panel de login usan texto blanco sobre fondos oscuros verificados.
- Foco visible en casillas, botones y enlaces; el diálogo de preferencias atrapa el foco y se cierra con Escape (componente `Dialog` existente).
- Banner de cookies anunciado como región, sin robar foco al cargar.
- Formularios con etiquetas asociadas (`id`/`htmlFor`) y errores enlazados; el error de consentimiento se anuncia.
- `prefers-reduced-motion`: sin animaciones nuevas; las transiciones existentes siguen la regla global.
- Todo el texto en español, tuteo, sin emojis.

---

## 10. Pruebas

**Backend** (`cd backend && DJANGO_TESTING=true python manage.py test`):

- Modelo único de `LegalProfile` y valores por defecto.
- GET público devuelve campos y `complete` correcto, sin datos secretos.
- PATCH SaaS exige superadmin, valida correo y registra auditoría.
- Alta sin `consent` → 400 con error en `consent`; con `consent` → crea aceptación con empresa y versiones.
- Alta SaaS sin declaración → 400; con declaración → aceptación.
- Reserva pública sin `consent` → 400 y no crea reserva; con `consent` → crea reserva y aceptación enlazada.
- POST `/legal/accept/` idempotente, solo autenticado y con contexto de empresa.
- Bootstrap incluye `legal` y `accepted` cambia tras aceptar.
- Orden de rutas literales (`public/legal/` y `saas/legal/`) no capturadas por slugs.
- Migraciones sin drift (sin `DJANGO_TESTING`).

**Web** (`npm test -- --run`, `npm run build`, `npm run lint`):

- Banner: aparece sin consentimiento, aceptar todas, solo necesarias, preferencias, persiste, reabre, versión distinta vuelve a mostrarlo.
- Preferencias desactivadas: `agenda.web.theme` no se escribe y se limpia al rechazar.
- Alta: sin consentimiento no envía; con consentimiento envía `consent: true`; error de servidor en `consent` se muestra; estado de éxito.
- Páginas legales: renderizan secciones, identidad desde API y enlaces; estado de error no bloquea el texto.
- Login: enlaces legales y de cookies presentes; formulario y redirects intactos.
- /precios: planes, destacado solo con tres, FAQ, enlaces.
- Consola SaaS: guardar perfil legal, validaciones, checklist, casilla de declaración en alta.
- Guardia de secretos en verde.
- `@axe-core/playwright` sobre /login, /precios y /privacidad sin violaciones críticas.

**Playwright** (E2E dirigido): login, /precios → diálogo → consentimiento → confirmación simulada, páginas legales, banner y preferencias.

**Flutter** (`flutter analyze`, `flutter test`):

- Bootstrap parsea `legal` y enlaces.
- Gate bloquea hasta aceptar; aceptar hace POST y entra; error permite reintentar.
- Perfil → Privacidad muestra estado y enlaces.
- Regresión de la suite existente.

**Verificación manual:** servidores backend y Vite en 5173; recorrido en navegador claro y oscuro (DOM y textos si las capturas no están disponibles), reserva pública con y sin consentimiento, consola SaaS legal, y app si el entorno lo permite.

---

## 11. Fases de implementación

1. **Backend legal:** app, modelos, migración, endpoints, consentimiento en alta/reserva/SaaS, bootstrap, pruebas y checkpoint.
2. **Web legal y cookies:** API/tipos, páginas, pie común, proveedor, banner, preferencias, enlace en panel, pruebas y checkpoint.
3. **Rediseño público:** login, /precios, diálogo ampliado, sección Legal de la consola SaaS, pruebas, build, lint y revisión visual; checkpoint.
4. **Reserva y app:** casilla y enlaces en booking, aviso de cookies, consentimiento y Privacidad en Flutter, pruebas; checkpoint.
5. **Cierre:** guardias de secretos, README, verificación integral backend/web/Flutter, revisión en navegador y checkpoint final.

Cada fase termina con pruebas ejecutadas y un resumen a Carlos. No se crean commits ni push sin autorización explícita.

---

## 12. Riesgos y supuestos

- La redacción legal es funcional y debe revisarla un abogado antes de operar comercialmente; el spec define estructura y afirmaciones, no asesoría jurídica.
- El perfil legal nace incompleto (RUT, domicilio y correo vacíos) y Carlos lo completa desde la consola; hasta entonces las páginas muestran el aviso de contacto pendiente.
- La página de reservas no puede ofrecer toggles de cookies porque no usa almacenamiento opcional; se informa con transparencia y se enlaza el centro de la web.
- Los textos legales requieren despliegue para cambiar; la identidad no.
- La app no usa cookies; su consentimiento cubre tratamiento de datos y se explica el almacenamiento local necesario.
- Si las capturas del navegador siguen no disponibles, la verificación visual se apoya en DOM, textos renderizados y pruebas automatizadas.
