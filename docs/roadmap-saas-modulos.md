# Hoja de ruta de módulos SaaS

## Propósito

Preparar AGENDA para su primera oferta comercial sin adelantar gastos de hosting ni base de datos. El segmento inicial es empresas de servicios que atienden por agenda y operan una o varias sucursales, con equipo y, cuando corresponda, inventario y ventas.

## Comparación del estado actual con el prompt

| Módulo | Estado | Alcance que queda por cerrar |
|---|---|---|
| Identidad y multiempresa | Base implementada | SSO/MFA y controles empresariales adicionales se priorizan tras validar demanda. La revisión de seguridad de producción queda para el lanzamiento. |
| SaaS y suscripciones | Integración y administración implementadas | Completar recuperación de cobros fallidos, prorrateo y documentos tributarios/fiscales según asesoría contable local. |
| Empresas y sucursales | Base implementada | Mejorar incorporación y visibilidad consolidada de grupos multi-sucursal. |
| Equipo y permisos | Base implementada | Cerrar flujos de ausencias/productividad y validar los permisos por perfil con empresas piloto. |
| Clientes (CRM) | Primera entrega completa | Mejoras posteriores: métricas CRM. |
| Servicios y agenda | Base funcional implementada | Continuar pruebas con empresas piloto: excepciones operativas por fecha, relación explícita entre trabajador y servicio y mejoras según uso observado. |
| Inventario | Base avanzada | Ya contempla devoluciones a proveedor, recetas/consumo, rotación y exportación. Faltan alertas por falta de movimiento, adjuntos de factura de proveedor, método de costo configurable y cierre de auditoría funcional. |
| Ventas, caja y gastos | Base implementada | Validar comprobantes, autorizaciones, anulaciones y cierres con el flujo contable que defina el segmento piloto. |
| Reportes y dashboards | Parcial | Métricas comparativas de períodos, consolidado multi-sucursal y reportes empresariales según las necesidades del piloto. |
| Notificaciones | Outbox y reintentos base implementados | Cerrar preferencias/canales y recordatorios. La entrega real requiere proveedor y scheduler configurados por el operador. |
| App móvil | Parcial | Completar flujos de equipo y decidir el perfil móvil de cliente después de validar qué necesita el equipo piloto. |
| Plataforma e infraestructura | Aplazada hasta la etapa final | Hosting, base de datos administrada, almacenamiento, caché, copias de seguridad y monitoreo se implementarán cuando se autorice el presupuesto de lanzamiento. |
| Seguridad y auditoría | Base implementada | Evaluar exportación de auditoría, SSO/MFA y revisión de seguridad para compradores empresariales. |

## Orden de ejecución

1. **Oferta y puesta en marcha:** comunicar el foco en empresas de servicios con agenda y sucursales; ayudar a configurar sucursal, servicio, equipo y horarios antes de compartir el portal público.
2. **Inventario y ventas:** alertas de productos sin movimiento, adjuntos de factura de proveedor, método de costo configurable y devolución de inventario/pago conciliada; luego auditar permisos y trazabilidad.
3. **Reportes y operación multi-sucursal:** comparación de períodos, indicadores accionables y consolidación de datos por empresa y sucursal.
4. **Facturación SaaS:** políticas para pagos fallidos, recuperación de deuda, prorrateo, historial de cambios de plan y documentos fiscales; validar cada decisión con la operación comercial y asesoría contable.
5. **Confianza empresarial:** exportación consultable de auditoría, SSO/MFA e integraciones sólo si las empresas piloto las requieren.
6. **Notificaciones y móvil:** cerrar preferencias, entrega de recordatorios y canales móviles tras configurar sus proveedores.
7. **Lanzamiento operativo:** infraestructura, migración de datos, seguridad y pruebas de restauración al final, cuando exista presupuesto y configuración autorizada.

La prioridad 7 queda explícitamente fuera de las entregas de código previas al lanzamiento: no provisionar servicios pagados ni elegir una base de datos administrada antes de que el propietario lo autorice.

## Reglas de cierre

- No duplicar módulos ya implementados; primero integrar y cubrir las brechas del prompt.
- Cada módulo debe funcionar de extremo a extremo y respetar permisos y aislamiento multiempresa.
- Mantener migraciones y compatibilidad entre web, API y móvil.
- No activar servicios externos de pago ni publicar cambios de infraestructura que generen costos sin configuración autorizada.
- No afirmar disponibilidad, cumplimiento, cifrado, certificaciones, SLA o resultados comerciales que no estén implementados y verificados.
- No publicar testimonios, logos ni métricas de clientes sin autorización y evidencia.
- Para nuevas funciones, documentar quién las necesita, el flujo completo, permisos, aislamiento, casos de error y pruebas antes de ampliar el alcance.
- Registrar aquí los cambios y dependencias externas a medida que avance cada módulo.

## Entregas

### CRM — primera entrega completa

- Hecho en esta entrega: fecha de nacimiento, dirección, etiquetas y profesional habitual en modelo, migración, API y formulario web; las etiquetas se limpian y se normalizan sin duplicados exactos por mayúsculas/minúsculas. La asignación del profesional valida que pertenezca a la empresa activa. La tabla muestra etiquetas y el historial combina reservas y ventas.
- Filtro por etiqueta implementado en web y ficha móvil con búsqueda, activación/desactivación, perfil CRM e historial.
- La API de historial aplica permisos de reservas/ventas, ámbito de sucursal de trabajador y las restricciones de funcionalidades del plan antes de incluir cada tipo de evento.
- Verificación: suite backend `apps.customers` (14 pruebas), suite web de clientes (7 pruebas) y pruebas Flutter de modelos (16 pruebas) aprobadas.
- Alcance que sigue pendiente respecto del prompt: catálogo de servicios contratados desde ficha.

### CRM — notas internas en la reserva

- El detalle de una reserva muestra las etiquetas y la nota interna del cliente (`Customer.notes`), y permite editarla ahí mismo. Verla exige `customers.read`; cambiarla, `customers.write`. El rol trabajador no la ve, porque por defecto solo tiene `customers.assigned.read`.
- La nota no aparece en el portal público. Los datos de salud van en la ficha médica, que exige consentimiento y permisos propios.

### CRM — resumen de visitas y ausencias

- El detalle de la reserva y el historial del cliente muestran cuántas visitas, ausencias y cancelaciones tiene. Sale de `booking_summary` en `/api/v1/customers/{id}/history/`, que cuenta todas las reservas visibles según permisos y sucursal, no solo las 50 de la lista.
- Al crear una reserva para un cliente existente se muestra lo mismo, junto con su nota y etiquetas, solo para leer.
- Una cita pasada sin cerrar cuenta como visita. Las cancelaciones incluyen las hechas por el equipo.

### CRM — clientes frecuentes

- Clientes → Frecuentes lista a los clientes activos con 3 o más visitas en los últimos 30, 90, 180 o 365 días, de más a menos visitas (`/api/v1/customers/frequent/?days=`). Cuenta igual que el resumen: sin canceladas ni ausencias, y las pasadas sin cerrar sí.
- Requiere `customers.read` y `bookings.read`, y no cuenta citas de sucursales denegadas.

### CRM — cumpleaños

- Clientes → Cumpleaños lista a los clientes activos que cumplen años hoy o en los próximos 7 o 30 días (`/api/v1/customers/birthdays/?days=`, de 0 a 60), con un saludo editable que se abre en WhatsApp. Quienes nacieron un 29 de febrero aparecen el 28 cuando el año no es bisiesto.
- La API entrega solo el día, sin el año de nacimiento. Deja fuera a quienes llevan la etiqueta «No contactar». Al abrir el saludo guarda la fecha (`customers 0005`) para no repetirlo.
- Requiere `customers.read`; anotar el saludo, `customers.write`. AGENDA no envía nada por su cuenta.

### CRM — clientes por recuperar y WhatsApp

- Clientes → Por recuperar lista a los clientes activos cuya última cita fue hace más de 30, 60, 90 o 180 días. Deja fuera a quienes tienen una cita más reciente o futura, compraron en ese período o llevan la etiqueta «No contactar». Las citas canceladas y las ausencias no cuentan como visita; las pasadas sin cerrar sí.
- El botón abre WhatsApp (`wa.me`) con un mensaje editable; el equipo lo envía desde su propio teléfono. AGENDA no envía nada y solo guarda la fecha en que se abrió (`customers 0004`), con auditoría.
- Requiere `customers.read` y `bookings.read`; anotar el contacto requiere `customers.write`. No muestra citas de sucursales denegadas.
- El detalle de una cita próxima ofrece «Avisar por WhatsApp» con servicio, fecha, sucursal y enlace para confirmar. Los teléfonos de nueve dígitos sin prefijo se consideran de Chile.
- Pendiente: el mensaje editado no se conserva al salir de la pantalla y la app móvil no incluye estas funciones.

### Agenda — vista mensual

- Vista de calendario mensual con indicadores de reservas, hora local según zona horaria de sucursal y acceso al detalle de cada reserva; el día muestra tres reservas y cuenta las restantes.
- La consulta mensual usa el rango completo del mes y recorre todas las páginas de la API para no truncar meses con más de 50 reservas.
- Verificación: suite web de Agenda y fechas (13 pruebas) y compilación de producción correctas. El build conserva advertencias existentes de tamaño de bundle y comentarios de `zod` en dependencias.
- Citas recurrentes documentadas abajo.

### Agenda — cierres especiales de sucursal

- Modelo y migración para cierres por sucursal con rango de fecha/hora, motivo, aislamiento multiempresa y auditoría CRUD.
- La disponibilidad del personal, la creación y reprogramación de reservas y el portal público respetan el cierre; los turnos ya existentes se conservan para revisión del negocio.
- Panel web de Equipo para listar, crear y eliminar cierres. El rango se interpreta en la zona horaria de la sucursal.
- Verificación: 50 pruebas backend de workforce y agenda aprobadas; 2 pruebas web aprobadas; migraciones sin diferencias; build web y lint correctos.
- Advertencias de build no bloqueantes: bundle principal supera 500 kB y Rollup retira anotaciones de comentarios de `zod`.
- Los cierres especiales ya están entregados.

### Agenda — series recurrentes

- Alta transaccional de series semanales cada 1–4 semanas, entre 2 y 13 citas, con el mismo horario local y horizonte máximo de 90 días. Si un turno futuro entra en conflicto, se revierte toda la serie.
- Cada cita es una reserva independiente con código, estado, notificación y auditoría. Se pueden editar/reprogramar o cancelar citas individuales; también cancelar la ocurrencia seleccionada y las posteriores, conservando las anteriores.
- El formulario muestra repetición, cantidad y resultado; la ficha indica posición de la cita y permite cancelar desde esa ocurrencia. Los trabajadores solo operan sus propias series.
- Las series no se ofrecen desde el portal público; el alcance solicitado las integra a la gestión empresarial autenticada.
- Verificación: 55 pruebas backend de Workforce y Agenda, 31 pruebas web de Agenda, build y lint correctos; migraciones sincronizadas.

### Agenda — confirmación por enlace

- Los correos de reserva y recordatorio incluyen un enlace a la página de la reserva con el botón «Confirmar asistencia». Abrir el enlace no confirma por sí solo, porque los filtros de correo visitan los enlaces.
- La agenda web marca las citas «Sin confirmar», permite filtrarlas y copiar el enlace para enviarlo por otro medio.
- Pendiente: envío por WhatsApp (servicio externo con costo).

### Agenda — recursos compartidos

- `/api/v1/resources/` administra cabinas y equipos por sucursal con cantidad; los servicios declaran los que ocupan. Disponibilidad, alta, series, reprogramación, portal público y operaciones móviles respetan la capacidad. La migración `catalog 0002` crea el modelo; sin recursos asignados la agenda funciona igual que antes.
- La web administra recursos desde Servicios. La app móvil respeta los cupos, pero todavía no permite editar recursos.

### Planes de sesiones

- `/api/v1/session-packages/` administra los planes y `/api/v1/customer-packages/` los vende y muestra el saldo. La venta pasa por el flujo normal: entra en caja y reportes, y se anula solo si no hay citas usando el plan.
- Cada cita puede usar un plan del cliente que incluya el servicio, tenga sesiones y no venza antes de ese día; una serie descuenta una por cita o no crea ninguna. «No asistió» gasta la sesión, pero el equipo puede devolverla desde el detalle. Con la comisión ya calculada no se cambia el plan.
- La web crea planes desde Servicios, los vende y consulta desde Clientes («Planes») y los propone al agendar. Migraciones: `catalog 0003`, `sales 0006` y `bookings 0005`.
- Pendiente: la app móvil y el portal público no eligen planes (el equipo puede asociarlos después desde la web).

### Abonos y pagos de reservas

- El detalle de una reserva muestra lo pagado y lo que falta, y permite registrar un abono o el resto con efectivo, tarjeta, transferencia u otro medio (`/api/v1/bookings/{id}/payments/`). Ver exige `sales.read`; registrar y quitar, `sales.write`.
- Cada reserva tiene una sola venta activa (`Sale.booking`, migración `sales 0007`). Es un borrador («Con abono» en Ventas) mientras falte dinero y se completa con el último pago. Los informes de ventas la cuentan recién entonces; la caja suma cada pago en efectivo el día en que se recibe.
- Se cobra el precio acordado al reservar. No se puede pagar de más, ni mezclar pagos con un plan de sesiones.
- «Quitar» devuelve un pago; si era el último, anula la venta. No se puede quitar efectivo de una caja ya cerrada.
- Al cancelar una reserva, o si el cliente no asiste, el abono sigue anotado hasta que el equipo lo quite (porque lo devolvió) o elija «Conservar abono» (`payments/keep/`): la venta se cierra por lo recibido y cuenta como ingreso.
- Pendiente: pago en línea, devolver efectivo de una caja cerrada y mostrar los pagos en la app móvil.

### Propinas

- El detalle de una reserva permite anotar propinas para quien la atiende (`/api/v1/bookings/{id}/tips/`, migración `sales 0008`), también si la cubre un plan. Ver exige `sales.read`; anotar y quitar, `sales.write`. No se aceptan en reservas canceladas o con inasistencia.
- No son ventas ni entran en la caja, los informes o las comisiones: el efectivo se entrega al trabajador en el momento y lo demás queda «Por entregar».
- Comisiones muestra el total por trabajador en un período (`/api/v1/reports/tips-summary/`, con `commissions.read`).
- Las que no son en efectivo se marcan como entregadas por trabajador y período (`/api/v1/tips/deliveries/`, con `commissions.manage`, migración `sales 0009`). Si el monto cambió desde que se mostró, no se guarda. La entrega se puede deshacer y mientras exista no se pueden quitar sus propinas. No mueve dinero de la caja.
- Pendiente: que cada trabajador vea las suyas y anotarlas en la app móvil.

### Caja en la web

- La sección Caja abre y cierra la caja de cada sucursal con `/api/v1/cash-sessions/`: muestra monto inicial, ventas y gastos en efectivo, el esperado y la diferencia con lo contado, más el historial de cajas cerradas. Ver exige `cash.read`; abrir y cerrar, `cash.manage`.
- La API suma los pagos ya cargados de cada caja, sin una consulta por fila.
- «Gastos» registra los pagos hechos con el efectivo de una caja abierta (categoría, monto, descripción y boleta) y permite anularlos antes del cierre. Ver exige `expenses.read`; registrar y anular, `expenses.write`, que recepción no tiene por defecto. El detalle de una caja cerrada muestra sus gastos.
- «Otros gastos» registra los pagados con tarjeta, transferencia u otro medio, con sucursal y fecha (hoy o anterior). No necesitan una caja abierta ni cambian el efectivo esperado, y se pueden anular. La lista usa `/api/v1/expenses/?exclude_method=cash`. Requiere los mismos permisos de gastos.
- Pendiente: abrir o cerrar cajas desde la app móvil.

### Inventario — recetas de servicios y consumo automático

- Cada servicio admite insumos por sucursal, bodega, producto y variante, con cantidades decimales y administración web en la ficha de Servicios. La API exige permisos `inventory.read`/`inventory.write`, valida tenant y compatibilidad de sucursal/bodega, e impide configurar productos inactivos, objetos o productos con series individuales.
- Al crear una reserva se guarda una copia de la receta efectiva; cambios posteriores no modifican reservas existentes. Al completar, el stock se consume en una transacción con movimientos inmutables de tipo `service_consumption`, asignación FEFO para lotes y auditoría. La falta de stock rechaza la finalización y revierte todos los movimientos; las repeticiones son idempotentes.
- Se añadió migración `inventory 0009`, administración de recetas y snapshots, e historial trazable en el libro de movimientos.
- Verificación: 3 pruebas nuevas de API de recetas y 2 de ciclo de reserva/consumo; cobertura backend combinada con Agenda: 25 pruebas aprobadas. Pruebas web de API y Servicios: 8 aprobadas; build correcto con advertencias de bundle y anotaciones de `zod` ya conocidas. ESLint termina sin errores y deja 2 advertencias preexistentes en `AuthProvider` y `ConsentProvider`; migraciones sincronizadas.

### Inventario — rotación, valorización y exportación

- Se agregó `/api/v1/inventory/stock/rotation/` con fechas configurables, filtro por bodega, aislamiento por empresa y permiso `inventory.read`. Incluye entradas/salidas para reconstruir stock de apertura, consumo por ventas y servicios, promedio entre stock inicial y final, rotación por producto y días estimados de cobertura. La valorización usa el costo promedio vigente.
- Los totales se agrupan por unidad de medida para no sumar cantidades incompatibles. La pestaña web permite filtrar período y bodega, consultar stock y consumo, paginar el detalle y descargar CSV, Excel y PDF; las exportaciones tabulares protegen texto frente a fórmulas.
- Verificación: 3 pruebas backend de rotación/exportación, 14 pruebas web de API y pantalla, build correcto y ESLint sin errores (2 advertencias preexistentes); migraciones sincronizadas.
- Brechas pendientes: alertas para productos sin movimiento, archivo de factura de proveedor, método de costo configurable y auditoría completa del módulo.

### Inventario — salidas tipificadas y mermas

- La API de movimientos admite consumo interno, pérdida/merma, vencimiento y daño además de las entradas/salidas manuales existentes. Para estas salidas tipificadas exige motivo y respeta el saldo disponible mediante el mismo libro inmutable de movimientos.
- La pestaña de existencias permite registrar consumo o merma con producto, bodega, cantidad y motivo; invalida las existencias al confirmar. El consumo interno se incluye en la rotación.
- Se implementó devolución parcial de cliente desde una venta completada: cada documento enlaza la venta y líneas originales, no permite superar lo vendido y genera entradas inmutables con referencia propia. Valida lotes y series vendidos; los lotes vuelven a su lote de origen y las series regresan a estado disponible. La acción requiere `sales.write` y el detalle de venta expone el historial de devoluciones. La migración `0012` crea los documentos/líneas de devolución y el nuevo tipo `customer_return`.
- La devolución es de inventario; los reembolsos monetarios se mantienen en el flujo de pagos/anulación existente y no se ejecutan automáticamente con esta operación.
- La devolución a proveedor con trazabilidad de líneas, lotes y series está implementada en la migración `inventory 0013` y el flujo web de Compras. Pendiente: alertas para productos sin movimiento, archivo de factura de proveedor, método de costo configurable y auditoría completa del módulo.
- Verificación: suite backend `apps.sales` (52 pruebas) aprobada; pruebas específicas de devolución parcial, series y lotes aprobadas; prueba del cliente web API aprobada; chequeo Django y migraciones sincronizadas. Build web se vuelve a ejecutar con el cliente incorporado.

### Inventario — categorías y subcategorías

- Las categorías admiten una categoría padre; los productos reciben la ruta legible (por ejemplo, `Cuidado personal / Capilar`). El catálogo web permite crear jerarquías de dos niveles y asignarlas al producto.
- La API valida pertenencia al tenant, padre activo, unicidad y ausencia de ciclos; no permite desactivar una categoría que aún tenga subcategorías o productos activos. La migración `inventory 0010` agrega el vínculo autorreferente.
- Verificación: prueba backend de jerarquía, aislamiento tenant, ruta de producto y ciclo; 10 pruebas web de catálogo/API; build correcto; `makemigrations --check` limpio.

### Comercialización y primera configuración

- Segmento inicial: empresas de servicios que atienden por agenda y trabajan con equipo y sucursales; inventario/ventas son módulos opcionales según su operación y plan. La comunicación no promete ser una solución universal para cualquier industria.
- La página pública explica reservas/clientes, equipo/sucursales e inventario/ventas, enlaza a los planes y ofrece contacto únicamente cuando existe un correo público configurado. No se inventan casos de éxito ni garantías.
- Tras activar la cuenta, la guía del panel comprueba sucursal, servicio, trabajador y horario, y facilita abrir el enlace público de reservas. La guía aparece en la primera sección permitida al propietario y respeta las funciones y permisos del plan.
- Validar con pilotos si esta configuración cubre el camino real desde registro hasta primera reserva; ajustar etiquetas y pasos según observación antes de agregar tours o automatizaciones más complejas.
