# Operación y preparación empresarial

## Importación de datos

`POST /api/v1/imports/<resource>/?preview=true` valida el archivo y devuelve una muestra sin escribir datos. Para confirmar, envía el mismo archivo a `POST /api/v1/imports/<resource>/`. El backend revalida durante la escritura y crea todas las filas en una transacción; si una fila falla, no se importa ninguna. Se admiten `.csv` UTF-8 y `.xlsx`, hasta 2 MB, 500 filas, 50 columnas y 20 MB descomprimidos. Los encabezados desconocidos se rechazan para evitar perder datos silenciosamente.

| Recurso | Permiso | Columnas requeridas |
|---|---|---|
| `customers` | `customers.write` | `first_name` |
| `services` | `catalog.write` | `name`, `duration_minutes`, `price` |
| `workers` | `workforce.write` | `first_name`, `branch_codes` |
| `branches` | propietario y `branches.manage` | `name`, `code` |

`branch_codes` acepta códigos existentes separados por `|` o `;`. La importación no crea usuarios ni contraseñas para los perfiles de trabajadores. Las altas respetan el tenant, los límites del plan y la auditoría.

## Salud y correo

Render debe comprobar `GET /health/`. Un `200` indica que la aplicación puede acceder a la base de datos; un `503` indica que la dependencia no está disponible. Este endpoint no sustituye métricas, alertas ni una comprobación sintética de los flujos de negocio.

El modo temporal sin correo se activa con `DJANGO_EMAIL_BACKEND=django.core.mail.backends.locmem.EmailBackend`. La API arranca en estado `degraded`, informa `email_delivery: disabled` en `/health/`, no encola notificaciones y bloquea registro y recuperación de contraseña con `503`. No se envían correos de verificación, reservas ni facturación; activa este modo solo temporalmente.

Para habilitar SMTP, cambia el backend a `django.core.mail.backends.smtp.EmailBackend` y proporciona `DJANGO_EMAIL_HOST`, `DJANGO_EMAIL_PORT`, `DJANGO_EMAIL_USE_TLS`, `DJANGO_EMAIL_HOST_USER`, `DJANGO_EMAIL_HOST_PASSWORD` y `DEFAULT_FROM_EMAIL` con credenciales y remitente verificado del proveedor. El plan gratuito de Render bloquea los puertos 25, 465 y 587, así que Gmail no sirve allí: usa un proveedor con puerto alternativo y TLS, como Brevo (`smtp-relay.brevo.com`, 2525) o Resend (`smtp.resend.com`, 2587). Al activarlo también se abre el registro público de empresas. Los enlaces de activación y de recuperación de contraseña usan `AGENDA_WEB_BASE_URL`, que debe apuntar al panel publicado. Mantén las credenciales en el gestor de secretos del hosting, nunca en el repositorio. Si Render no sincroniza automáticamente el Blueprint, actualiza esas variables manualmente en el servicio.

### Recordatorios de reserva

El flujo `Enviar recordatorios` de GitHub Actions llama a `POST /api/v1/notifications/send-reminders/` con la cabecera `X-Reminders-Token`. Necesita el mismo valor de `BOOKING_REMINDERS_TOKEN` en Render y en los secretos del repositorio; sin él, el endpoint responde `401`.

- Cada reserva recibe un solo recordatorio, unas 24 horas antes. GitHub puede saltarse ejecuciones programadas durante horas, así que cada ejecución también recupera las reservas atrasadas hasta 2 horas antes de la cita.
- No se recuerda una reserva creada con menos de 24 horas de anticipación. Si se reprograma, se vuelve a recordar para la fecha nueva.
- Un envío fallido se reintenta hasta 3 veces, con al menos 30 minutos entre intentos, y deja el flujo en rojo.
- Para mayor puntualidad, cualquier programador externo puede llamar al mismo endpoint; repetir la llamada no duplica correos.

## WhatsApp

La integración permanece apagada y no envía mensajes. La comprobación de preparación requiere `AGENDA_WHATSAPP_ENABLED=true`, proveedor `meta_cloud`, token, ID del número y nombre/idioma de una plantilla aprobada. Configurar estos valores no activa envíos: antes de implementar el adaptador de entrega también se debe registrar y respetar el consentimiento explícito, la revocación y las reglas de plantillas de Meta. No guardes tokens en la base de datos ni los envíes al navegador.

## Copias de seguridad y restauración

La configuración del proveedor debe ofrecer copias automáticas cifradas y recuperación a un punto en el tiempo para PostgreSQL. El plan gratuito de Render no debe tratarse como una estrategia de respaldo empresarial. Define con el negocio los objetivos RPO/RTO, retención y responsables; como punto de partida operativo, evalúa copias diarias con retención de 30 días y una restauración de prueba mensual.

Ejemplo de copia lógica desde un entorno autorizado con `pg_dump` instalado:

```powershell
pg_dump --format=custom --no-owner --file=agenda-backup.dump $env:DATABASE_URL
```

Almacena el archivo cifrado fuera del proveedor/base de datos original y conserva el registro de fecha, entorno y resultado. Logos públicos y archivos privados no están incluidos en `pg_dump`; respalda también los volúmenes configurados por `MEDIA_ROOT` y `PRIVATE_MEDIA_ROOT` o su almacenamiento de objetos.

Para verificar la recuperación, restaura en una base aislada y vacía, sin sobrescribir producción:

```powershell
pg_restore --no-owner --dbname=$env:RESTORE_DATABASE_URL agenda-backup.dump
```

Comprueba migraciones, recuentos de datos, relaciones, archivos asociados y los flujos de inicio de sesión, reservas e informes. Registra duración y hallazgos; no declares restaurable una copia hasta que esta prueba termine correctamente.

## Gobierno de acceso e incidentes

- Revisa membresías, grants y cuentas de administración al menos trimestralmente y al cerrar cada relación laboral.
- Concede el menor permiso necesario, conserva más de un propietario empresarial verificado y limita las cuentas superadmin a operadores nominativos con MFA en el proveedor de identidad/hosting.
- Revoca membresías y sesiones al terminar acceso; rota credenciales expuestas desde el gestor de secretos y revisa eventos de auditoría.
- Para un incidente, preserva logs, identifica el tenant afectado, suspende credenciales comprometidas y documenta alcance, acciones y recuperación. No copies información de clientes a tickets o herramientas externas no aprobadas.
