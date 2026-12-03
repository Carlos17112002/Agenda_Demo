# Inventario avanzado — Diseño

**Fecha:** 2026-11-30
**Estado:** Propuesta para revisión de Carlos
**Contexto:** Cierre de brechas funcionales frente al prompt maestro «Business Management SaaS» (secciones 7, 9, 10 y 11), sin cambiar el stack actual (Django 6 + DRF, React + Vite, Flutter).

---

## 1. Objetivo

Llevar el inventario actual a la profundidad del prompt maestro en cuatro entregas:

1. **Catálogo y precios** — variantes, marca, IVA por producto, stock mínimo/máximo y disponible.
2. **Trazabilidad** — lotes con vencimiento y números de serie.
3. **Compras y traspasos** — recepciones parciales, diferencias, cuentas por pagar y etapas de traspaso.
4. **Recetas y reservas** — insumos por servicio, stock reservado y consumo automático.

Cada entrega incluye backend, panel web, app Flutter y pruebas en las tres capas. No se toca la base tecnológica.

## 2. Decisiones tomadas con Carlos

| Decisión | Elección |
|---|---|
| Alcance | Los cuatro bloques, en el orden de arriba |
| IVA | Precios **con IVA incluido**; el comprobante desglosa base + IVA con la tasa del producto. Ningún precio existente cambia |
| Stock de recetas | Se **reserva al confirmar** la reserva, se **consume al completar**, se libera al cancelar o marcar inasistencia |
| Interfaz | Web y Flutter en **cada** entrega |

## 3. Reglas globales (no negociables)

- Aislamiento por empresa en toda lectura y escritura, en servidor. `company` nunca se acepta del cliente (`TenantScopedModel`, `request.tenant`).
- UUID como identificador público; `DecimalField` para dinero y cantidades; fechas con zona horaria.
- `InventoryMovement` sigue siendo un libro **inmutable**: sin edición ni borrado; correcciones por movimientos compensatorios.
- Toda operación que toca stock usa `transaction.atomic()` y `select_for_update()` sobre el saldo.
- El backend valida permisos (`inventory.read/write`, `purchases.read/write`, `bookings.read/write`, `services.read/write`) y el módulo del plan (`PlanFeature.Code.INVENTORY`).
- El stock disponible nunca se muestra negativo: las salidas validan `cantidad >= reservado + solicitado`.
- El sync móvil y el offline respetan el modelo por empresa ya existente.

## 4. Entrega 1 — Catálogo y precios

### 4.1 Modelo

`Product` (nuevos campos):

| Campo | Tipo | Nota |
|---|---|---|
| `brand` | CharField(120), blank | Marca |
| `tax_rate` | Decimal(5,2), default 19.00 | IVA incluido en el precio; 0–100 |
| `min_stock` | Decimal(14,3), null | Si es nulo se usa `reorder_point` para la alerta |
| `max_stock` | Decimal(14,3), null | Referencia de reposición |
| `track_batches` | Boolean, default False | Habilita lotes (entrega 2) |
| `track_serials` | Boolean, default False | Habilita series (entrega 2) |

`ProductVariant` (nueva, `TenantScopedModel`):

| Campo | Tipo | Regla |
|---|---|---|
| `product` | FK Product, PROTECT | Variante del producto |
| `name` | CharField(120) | Etiqueta legible, ej. «Rubio / M» |
| `attributes` | JSONField(default=dict) | `{"color": "Rubio", "talla": "M"}` |
| `sku` | CharField(64) | Único por empresa, distinto de cualquier SKU de producto |
| `barcode` | CharField(64), blank | Opcional |
| `price` | Decimal(14,2), null | Si es nulo hereda `product.price` |
| `cost` | Decimal(14,4), null | Si es nulo hereda `product.cost` |
| `active` | Boolean, default True | |

Validaciones: no se permiten dos variantes con el mismo `attributes` para un producto; un producto `kind=asset` no admite variantes; los precios de variante no pueden ser negativos.

`StockBalance` gana `variant` FK nullable y su unicidad pasa a dos restricciones condicionales: `(warehouse, product)` cuando `variant IS NULL` y `(warehouse, product, variant)` cuando no lo es. `InventoryMovement` gana `variant` FK nullable y `balance_after` se calcula por esa combinación product/variant.

`SaleLine` gana `variant` FK nullable y `variant_name` denormalizado (snapshot). `unit_price`/`unit_cost` se toman de la variante cuando existe.

### 4.2 Comportamiento

- Producto sin variantes: idéntico a hoy. Producto con variantes: las ventas, movimientos y compras eligen variante; el saldo del producto sin variante queda en cero y la UI lo explica.
- Venta: el precio y costo efectivos son `variant.price or product.price` y `variant.cost or product.cost`; el snapshot se guarda en la línea.
- Alerta de stock bajo: usa `min_stock` si está definido, si no `reorder_point`. El push móvil y el filtro `low_stock` usan la misma regla.
- IVA: `Sale` expone `tax_breakdown` calculado por línea (base = total / (1 + tasa), IVA = total − base) con el `tax_rate` del producto o variante; los totales de reservas y ventas no cambian.
- Sync móvil: nuevo recurso `product_variants`; `stock` incluye `variant_id`, `variant_name`, `min_stock`, `max_stock`, `reserved`, `available`.

### 4.3 API

- `POST/PATCH/DELETE /api/v1/inventory/products/{id}/variants/` (lista y detalle anidados; permiso `inventory.write`).
- `products` acepta filtros `brand`, `track_batches`, `track_serials`, `low_stock` y `has_variants`.
- `stock` devuelve `quantity`, `reserved`, `available`, `min_stock`, `max_stock`, `variant`.

### 4.4 Interfaz

- **Web** (`/inventario`): la página pasa de dos pestañas a secciones: Catálogo (productos y variantes con formulario), Existencias (tabla con disponible/reservado/mínimo/máximo y filtro de stock bajo), además de Objetos y Archivos actuales.
- **Flutter**: detalle de producto con variantes; hoja de movimiento elige variante; lista de stock muestra disponible y mínimo con el mismo criterio de alerta.

### 4.5 Pruebas

- Backend: SKU de variante único y sin colisión con producto; saldo por variante; venta de variante usa su precio y mueve el saldo correcto; producto sin variantes no se altera; `low_stock` respeta `min_stock`; aislamiento entre empresas; desglose de IVA.
- Web: formulario de variantes, tabla de existencias, filtro stock bajo.
- Flutter: modelo parsea variantes y stock con disponible; test de widget del selector de variante.

## 5. Entrega 2 — Lotes y números de serie

### 5.1 Modelo

`StockBatch` (`TenantScopedModel`): `warehouse`, `product`, `variant` (nullable), `lot_code` (64), `expires_on` (date, nullable), `quantity` (14,3), `unit_cost` (14,4), `active`. Único `(warehouse, product, variant, lot_code)`. La cantidad del lote nunca puede superar la del saldo product/variant y se actualiza en la misma transacción que el movimiento.

`StockSerial` (`TenantScopedModel`): `warehouse`, `product`, `variant` (nullable), `batch` (nullable), `serial` (120), `status` (`in_stock`, `sold`, `returned`, `scrapped`), `sale_line` (nullable). Único `(company, serial)`.

`InventoryMovement` gana `batch` y `serial` opcionales. `PurchaseLine` gana `lot_code`/`expires_on` opcionales para productos con lotes.

### 5.2 Comportamiento

- Producto con `track_batches`: toda entrada exige lote y fecha de vencimiento; toda salida consume por FEFO salvo selección explícita. Una venta puede repartirse en varios movimientos de lote.
- Producto con `track_serials`: cantidad entera; cada unidad se registra con su serie al entrar y al vender (la serie pasa a `sold` y queda ligada a la línea de venta). Anulación devuelve la serie a `in_stock`.
- Alertas de vencimiento: listado de lotes por vencer (30 días) y vencidos, en web y Flutter.
- Búsqueda por serie devuelve su estado, bodega y venta asociada.
- Traspaso y conteo de productos trazables operan por lote; series se mueven una a una.

### 5.3 API e interfaz

- Endpoints: `products/{id}/batches/`, `products/{id}/serials/`, `GET /inventory/serials/?q=`, `GET /inventory/batches/?expiring=30`.
- Ventas y movimientos aceptan `batch_id`/`serials` según el producto; la API responde `needs_batch`/`needs_serials` cuando faltan.
- Web y Flutter: pestaña Lotes (con vencimientos) y búsqueda de series; la venta guía la selección FEFO.

### 5.4 Pruebas

- Entrada/salida por lote mantiene la suma de lotes igual al saldo; FEFO elige el lote que vence antes; serie no puede repetirse ni venderse dos veces; anulación restaura serie y lote; aislamiento; tests de UI de selección.

## 6. Entrega 3 — Compras y traspasos

### 6.1 Compras

- `PurchaseOrder.Status`: `draft`, `ordered`, `partially_received`, `received`, `canceled`.
- `PurchaseLine.received_quantity` (14,3, default 0). La recepción acepta cantidades por línea (parciales o completa) y datos de lote cuando corresponde; cada recepción genera movimientos `purchase_receipt` y actualiza costo promedio y `Product.cost` con el último costo recibido.
- Recepción idempotente: una orden no puede recibir más de lo pedido ni repetir la misma recepción.
- Cuentas por pagar: `SupplierPayment` (`purchase`, `amount`, `method`, `paid_at`, `reference`, `actor`). La orden expone `total`, `paid_amount`, `balance_due`, `due_date` y `payment_status` (`pending`, `partial`, `paid`). No se borran pagos: se compensan con un pago negativo auditado.

### 6.2 Traspasos

- `Transfer.Status`: `draft`, `requested`, `approved`, `dispatched`, `received`, `canceled`.
- Transiciones: draft→requested (solicita), requested→approved (aprueba), approved→dispatched (despacha, sale stock), dispatched→received (entra stock), cualquiera no recibido→canceled.
- `TransferLine.received_quantity`: al recibir, la diferencia entre despachado y recibido se registra como `transfer_loss` en el destino con motivo obligatorio; nunca desaparece stock sin movimiento.
- El stock en tránsito se lee como líneas despachadas no recibidas (no hay saldo aparte).

### 6.3 API e interfaz

- `POST purchases/{id}/receive/` con líneas y lotes; `POST purchases/{id}/payments/`; `GET purchases/?payment_status=`.
- `POST transfers/{id}/request|approve|dispatch|receive|cancel`.
- Web y Flutter: compras (crear, recibir parcial, pagar, saldo pendiente) y traspasos (etapas con aprobación y recepción con diferencia).

### 6.4 Pruebas

- Recepción parcial acumula y cierra; no se puede recibir de más; pagos parciales calculan saldo; traspaso no puede saltarse etapas; diferencia de recepción genera el movimiento exacto; aislamiento y permisos (`purchases.write`).

## 7. Entrega 4 — Recetas, reservas y en atención

### 7.1 Modelo

`ServiceRecipe` (`TenantScopedModel`): `service` (uno por servicio), `active`. `ServiceRecipeItem`: `recipe`, `product`, `variant` (nullable), `quantity` (14,3), `timing` (`on_start`, `on_complete`), `warehouse` (nullable → bodega por defecto de la sucursal).

`StockReservation` (`TenantScopedModel`): `booking`, `warehouse`, `product`, `variant` (nullable), `quantity`, `status` (`active`, `consumed`, `released`), `consumed_at`, `released_at`.

`Branch.default_warehouse` (FK Warehouse, nullable): bodega donde se reserva y consume si la receta no fija una. Si no existe, se usa la primera bodega activa de la sucursal.

`Booking.Status` gana `in_progress` («En atención»). Transiciones válidas: scheduled/confirmed→in_progress→completed; in_progress→no_show (con liberación) y cancelaciones según las reglas actuales.

### 7.2 Comportamiento

- Al **confirmar** una reserva con servicio que tiene receta, se crean reservas de stock y `reserved` sube de forma transaccional. Si no hay disponible suficiente, la confirmación falla con 409 y mensaje claro. El alta pública solo deja la reserva en estado `scheduled`, así que no falla por stock; la confirmación es la que exige disponibilidad.
- Al pasar a **en atención** se consumen los ítems `on_start` (movimiento `recipe_consumption` y reserva `consumed`).
- Al **completar** se consumen los `on_complete`.
- Cancelación, inasistencia o reprogramación liberan reservas activas.
- El disponible mostrado es `quantity − reserved`. Las salidas manuales y ventas no pueden tomar stock reservado.
- El consumo usa costo promedio vigente y queda en el libro de movimientos con referencia a la reserva y la reserva de agenda.

### 7.3 API e interfaz

- `GET/PUT /api/v1/services/{id}/recipe/` (permiso `services.write`, módulo inventario).
- `POST bookings/{id}/start/` (nuevo estado), `complete`/`no_show` ya existen y ahora disparan consumo/liberación.
- Web: editor de receta por servicio; agenda muestra «Iniciar atención»; existencias muestran reservado.
- Flutter: receta en detalle de servicio; acción «En atención» en la reserva; stock con reservado y consumo visible en movimientos.

### 7.4 Pruebas

- Receta reserva al confirmar y falla sin stock; consumo en inicio y al completar; liberación al cancelar; reprogramar mantiene/ajusta la reserva; ventas no consumen stock reservado; transiciones inválidas rechazadas; aislamiento; tests de UI.

## 8. Compatibilidad y migraciones

- Todas las columnas nuevas sobre datos existentes son nulas o con default: productos actuales quedan sin variantes, sin lotes, con IVA 19 y sin receta.
- `reorder_point` se mantiene; `min_stock` es opcional y tiene prioridad cuando existe.
- Las restricciones únicas nuevas se crean con índices condicionales compatibles con SQLite (local) y PostgreSQL (Render).
- El sync móvil agrega recursos nuevos sin romper los actuales; la app tolera respuestas sin los campos nuevos.

## 9. Fuera de alcance de esta fase

- App de clientes, RLS de PostgreSQL, Docker Compose, OpenAPI y demás brechas de infraestructura.
- Comisiones, cupones, gift cards, paquetes y membresías (fases posteriores de la hoja de ruta).
- Consumo en «cierre»: el flujo actual no tiene un paso de cierre distinto de completar; se documenta y queda para cuando exista un cierre de atención o venta ligada.

## 10. Criterios de aceptación de la fase

1. Un producto puede tener variantes y venderse por variante sin alterar productos existentes.
2. El stock muestra disponible, reservado, mínimo y máximo, y la alerta usa la misma regla en web, app y push.
3. Los productos con lotes o series no permiten movimientos sin trazabilidad.
4. Una compra se puede recibir en partes y su saldo por pagar es correcto.
5. Un traspaso recorre sus etapas y cualquier diferencia queda registrada.
6. Confirmar una reserva reserva insumos; iniciar y completar consumen según configuración; cancelar libera.
7. Suites verdes: backend completo, web (vitest + build + lint), Flutter (tests + analyze), con pruebas de aislamiento por tenant en cada entrega.
