from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import F, Q, Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError

from apps.audit.services import record_event

from .models import (
    InventoryMovement, Product, PurchaseLine, PurchaseOrder, ServiceRecipeItem,
    ServiceRecipeSnapshot, StockBalance, StockBatch, StockSerial, Stocktake, StocktakeLine,
    Supplier, SupplierPayment, SupplierReturn, SupplierReturnLine, Transfer, TransferLine, Warehouse,
)


class InventoryError(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "La operación de inventario no es válida."
    default_code = "inventory_conflict"


class InsufficientStock(InventoryError):
    default_detail = "No hay stock suficiente para completar la operación."
    default_code = "insufficient_stock"


class InvalidInventoryState(InventoryError):
    default_detail = "El documento no permite esta acción en su estado actual."
    default_code = "invalid_inventory_state"


class NeedsBatch(InventoryError):
    default_detail = "El producto exige lote y fecha de vencimiento."
    default_code = "needs_batch"


class NeedsSerials(InventoryError):
    default_detail = "El producto exige números de serie."
    default_code = "needs_serials"


def ensure_company(value, company, field):
    if value is None or value.company_id != company.id:
        raise ValidationError({field: "El recurso debe pertenecer a la empresa activa."})
    return value


def _decimal(value):
    return Decimal(str(value))


def ensure_variant(variant, product, company):
    if variant is None:
        return None
    ensure_company(variant, company, "variant")
    if variant.product_id != product.id:
        raise ValidationError({"variant": "La variante no pertenece al producto."})
    if not variant.active:
        raise ValidationError({"variant": "La variante está inactiva."})
    return variant


def _locked_balance(company, warehouse, product, variant=None):
    balance, _ = StockBalance.objects.get_or_create(
        company=company, warehouse=warehouse, product=product, variant=variant,
        defaults={"quantity": Decimal("0"), "average_cost": Decimal("0")},
    )
    return StockBalance.objects.select_for_update().get(pk=balance.pk)


def _lock_batch(batch, company, warehouse, product, variant=None):
    locked = StockBatch.objects.select_for_update().get(pk=batch.pk)
    ensure_company(locked, company, "batch")
    if locked.warehouse_id != warehouse.id or locked.product_id != product.id:
        raise ValidationError({"batch": "El lote no corresponde a la bodega y producto."})
    if (locked.variant_id or None) != (variant.id if variant is not None else None):
        raise ValidationError({"batch": "El lote no corresponde a la variante."})
    return locked


def _fefo_batches(company, warehouse, product, variant, quantity):
    """Pick stock from the soonest-expiring lots first, then oldest."""
    batches = list(
        StockBatch.objects.select_for_update().filter(
            company=company, warehouse=warehouse, product=product, variant=variant,
            quantity__gt=0, active=True,
        ).order_by(F("expires_on").asc(nulls_last=True), "created_at", "id")
    )
    allocations, remaining = [], quantity
    for batch in batches:
        if remaining <= 0:
            break
        take = min(batch.quantity, remaining)
        allocations.append((batch, take))
        remaining -= take
    if remaining > 0:
        label = f"{product.name} · {variant.name}" if variant is not None else product.name
        raise InsufficientStock(f"No hay lotes suficientes de {label} en {warehouse.name}.")
    return allocations


def _clean_serials(serials):
    if not serials:
        return []
    cleaned = [str(value).strip() for value in serials if str(value).strip()]
    if len(cleaned) != len(set(cleaned)):
        raise ValidationError({"serials": "No repitas números de serie."})
    return cleaned


def record_movement(*, company, warehouse, product, kind, direction, quantity, unit_cost=None,
                    reference_type="", reference_id="", note="", actor=None, variant=None,
                    batch=None, serial=None):
    """Apply one ledger entry and update the weighted-average balance atomically."""
    if kind not in InventoryMovement.Kind.values:
        raise ValidationError({"kind": "Tipo de movimiento inválido."})
    if direction not in InventoryMovement.Direction.values:
        raise ValidationError({"direction": "Dirección de movimiento inválida."})
    quantity = _decimal(quantity)
    if quantity <= 0:
        raise ValidationError({"quantity": "La cantidad debe ser mayor que cero."})
    ensure_company(warehouse, company, "warehouse")
    ensure_company(product, company, "product")
    if product.kind != Product.Kind.STOCK:
        raise ValidationError({"product": "Los objetos no manejan stock."})
    variant = ensure_variant(variant, product, company)

    if serial is not None:
        ensure_company(serial, company, "serial")
        if serial.product_id != product.id or serial.warehouse_id != warehouse.id:
            raise ValidationError({"serial": "La serie no corresponde a la bodega y producto."})
        if direction == InventoryMovement.Direction.OUT and (
            serial.status != StockSerial.Status.IN_STOCK
        ):
            raise InsufficientStock(f"La serie {serial.serial} no está disponible.")
        quantity = Decimal("1")
        batch = serial.batch
    if serial is not None:
        pass
    elif batch is not None:
        ensure_company(batch, company, "batch")
        if batch.warehouse_id != warehouse.id or batch.product_id != product.id:
            raise ValidationError({"batch": "El lote no corresponde a la bodega y producto."})
    elif direction == InventoryMovement.Direction.OUT:
        if product.track_batches:
            raise ValidationError({"batch": "El producto exige lote o consumo FEFO."})
        if product.track_serials:
            raise ValidationError({"serials": "El producto exige números de serie."})
    else:
        if product.track_batches:
            raise NeedsBatch("El producto exige lote y fecha de vencimiento.")
        if product.track_serials:
            raise NeedsSerials("El producto exige números de serie.")

    with transaction.atomic():
        if serial is not None:
            serial = StockSerial.objects.select_for_update().get(pk=serial.pk)
            if direction == InventoryMovement.Direction.OUT and (
                serial.status != StockSerial.Status.IN_STOCK
            ):
                raise InsufficientStock(f"La serie {serial.serial} no está disponible.")
        if batch is not None:
            batch = _lock_batch(batch, company, warehouse, product, variant)
            if direction == InventoryMovement.Direction.OUT and batch.quantity < quantity:
                raise InsufficientStock(
                    f"El lote {batch.lot_code} no tiene cantidad suficiente."
                )
        balance = _locked_balance(company, warehouse, product, variant)
        if direction == InventoryMovement.Direction.IN:
            fallback = (variant.cost if variant is not None and variant.cost is not None
                        else product.cost)
            incoming_cost = _decimal(unit_cost) if unit_cost is not None else (balance.average_cost or fallback)
            if incoming_cost < 0:
                raise ValidationError({"unit_cost": "El costo no puede ser negativo."})
            new_quantity = balance.quantity + quantity
            weighted = (balance.quantity * balance.average_cost) + (quantity * incoming_cost)
            new_average = (weighted / new_quantity).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            movement_cost = incoming_cost.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        else:
            if balance.quantity < quantity:
                label = f"{product.name} · {variant.name}" if variant is not None else product.name
                raise InsufficientStock(
                    f"No hay stock suficiente de {label} en {warehouse.name}."
                )
            new_quantity = balance.quantity - quantity
            new_average = balance.average_cost
            movement_cost = balance.average_cost

        balance.quantity = new_quantity
        balance.average_cost = new_average
        balance.save(update_fields=["quantity", "average_cost", "updated_at"])

        movement = InventoryMovement.objects.create(
            company=company, warehouse=warehouse, product=product, variant=variant,
            kind=kind, direction=direction, quantity=quantity, unit_cost=movement_cost,
            balance_after=new_quantity, reference_type=reference_type,
            reference_id=str(reference_id or ""), note=note[:240], batch=batch,
            serial=serial, actor=actor if getattr(actor, "is_authenticated", False) else None,
        )
        if batch is not None:
            delta = quantity if direction == InventoryMovement.Direction.IN else -quantity
            StockBatch.objects.filter(pk=batch.pk).update(
                quantity=F("quantity") + delta, updated_at=timezone.now(),
            )
    return movement


def record_intake(*, company, warehouse, product, kind, direction=InventoryMovement.Direction.IN,
                  quantity, unit_cost=None, reference_type="", reference_id="", note="",
                  actor=None, variant=None, lot_code="", expires_on=None, serials=None):
    """Register an entry with its lot metadata or one serial per unit."""
    quantity = _decimal(quantity)
    if quantity <= 0:
        raise ValidationError({"quantity": "La cantidad debe ser mayor que cero."})
    serials = _clean_serials(serials)
    if product.track_batches and (not lot_code or expires_on is None):
        raise NeedsBatch("El producto exige lote y fecha de vencimiento.")
    if product.track_serials:
        if not serials:
            raise NeedsSerials("El producto exige números de serie.")
        if quantity != int(quantity) or int(quantity) != len(serials):
            raise ValidationError({"serials": "Registra una serie por unidad."})

    with transaction.atomic():
        if product.track_batches:
            code = str(lot_code).strip()
            batch = (StockBatch.objects.select_for_update()
                     .filter(company=company, warehouse=warehouse, product=product,
                             variant=variant, lot_code=code).first())
            if batch is None:
                batch = StockBatch.objects.create(
                    company=company, warehouse=warehouse, product=product, variant=variant,
                    lot_code=code, expires_on=expires_on, quantity=Decimal("0"),
                    unit_cost=_decimal(unit_cost) if unit_cost is not None else product.cost,
                )
            return [record_movement(
                company=company, warehouse=warehouse, product=product, variant=variant,
                kind=kind, direction=direction, quantity=quantity, unit_cost=unit_cost,
                reference_type=reference_type, reference_id=reference_id, note=note,
                actor=actor, batch=batch,
            )]
        if product.track_serials:
            existing = set(StockSerial.objects.filter(company=company, serial__in=serials)
                           .values_list("serial", flat=True))
            duplicated = [value for value in serials if value in existing]
            if duplicated:
                raise ValidationError({"serials": f"La serie {duplicated[0]} ya existe."})
            movements = []
            for value in serials:
                serial = StockSerial.objects.create(
                    company=company, product=product, variant=variant,
                    warehouse=warehouse, serial=value,
                )
                movements.append(record_movement(
                    company=company, warehouse=warehouse, product=product, variant=variant,
                    kind=kind, direction=direction, quantity=1, unit_cost=unit_cost,
                    reference_type=reference_type, reference_id=reference_id, note=note,
                    actor=actor, serial=serial,
                ))
            return movements
        return [record_movement(
            company=company, warehouse=warehouse, product=product, variant=variant,
            kind=kind, direction=direction, quantity=quantity, unit_cost=unit_cost,
            reference_type=reference_type, reference_id=reference_id, note=note, actor=actor,
        )]


def record_consumption(*, company, warehouse, product, kind, quantity, unit_cost=None,
                       reference_type="", reference_id="", note="", actor=None, variant=None,
                       batch=None, serials=None,
                       serial_status=StockSerial.Status.SOLD):
    """Register an exit by serials or by explicit/FEFO batches."""
    quantity = _decimal(quantity)
    if quantity <= 0:
        raise ValidationError({"quantity": "La cantidad debe ser mayor que cero."})
    serials = _clean_serials(serials)

    with transaction.atomic():
        if product.track_serials:
            if not serials:
                raise NeedsSerials("El producto exige números de serie.")
            if quantity != int(quantity) or int(quantity) != len(serials):
                raise ValidationError({"serials": "Registra una serie por unidad."})
            locked = {
                serial.serial: serial
                for serial in StockSerial.objects.select_for_update()
                .filter(company=company, serial__in=serials)
            }
            missing = [
                value for value in serials
                if value not in locked
                or locked[value].status != StockSerial.Status.IN_STOCK
                or locked[value].product_id != product.id
                or locked[value].warehouse_id != warehouse.id
            ]
            if missing:
                raise InsufficientStock(f"La serie {missing[0]} no está disponible.")
            movements = []
            for value in serials:
                serial = locked[value]
                movements.append(record_movement(
                    company=company, warehouse=warehouse, product=product, variant=variant,
                    kind=kind, direction=InventoryMovement.Direction.OUT, quantity=1,
                    unit_cost=unit_cost, reference_type=reference_type,
                    reference_id=reference_id, note=note, actor=actor, serial=serial,
                ))
                serial.status = serial_status
                serial.save(update_fields=["status", "updated_at"])
            return movements
        if product.track_batches:
            if batch is not None:
                allocations = [(batch, quantity)]
            else:
                allocations = _fefo_batches(company, warehouse, product, variant, quantity)
            return [record_movement(
                company=company, warehouse=warehouse, product=product, variant=variant,
                kind=kind, direction=InventoryMovement.Direction.OUT, quantity=take,
                unit_cost=unit_cost, reference_type=reference_type,
                reference_id=reference_id, note=note, actor=actor, batch=batch_line,
            ) for batch_line, take in allocations]
        return [record_movement(
            company=company, warehouse=warehouse, product=product, variant=variant,
            kind=kind, direction=InventoryMovement.Direction.OUT, quantity=quantity,
            unit_cost=unit_cost, reference_type=reference_type,
            reference_id=reference_id, note=note, actor=actor,
        )]


def snapshot_service_recipe(*, booking):
    """Capture the configured branch recipe so later edits do not change this booking."""
    recipe = ServiceRecipeItem.objects.filter(
        company=booking.company, service=booking.service,
    ).filter(
        (Q(branch=booking.branch) | Q(branch__isnull=True))
        & (Q(warehouse__branch=booking.branch) | Q(warehouse__branch__isnull=True))
    ).select_related("product", "variant", "warehouse")
    snapshots = [
        ServiceRecipeSnapshot(
            company=booking.company, booking=booking, recipe_item_id=item.id,
            warehouse=item.warehouse, product=item.product, variant=item.variant,
            product_name=item.product.name, product_sku=item.product.sku,
            unit=item.product.unit, quantity=item.quantity,
        )
        for item in recipe
    ]
    return ServiceRecipeSnapshot.objects.bulk_create(snapshots)


def consume_booking_recipe(*, booking, actor=None):
    """Consume each snapshotted recipe line once when a booking is completed."""
    with transaction.atomic():
        snapshots = list(
            ServiceRecipeSnapshot.objects.select_for_update(of=("self",))
            .select_related("warehouse", "product", "variant")
            .filter(company=booking.company, booking=booking)
            .order_by("created_at", "id")
        )
        consumed = []
        for snapshot in snapshots:
            if snapshot.consumed_at is not None:
                continue
            ensure_company(snapshot.warehouse, booking.company, "warehouse")
            ensure_company(snapshot.product, booking.company, "product")
            movements = record_consumption(
                company=booking.company, warehouse=snapshot.warehouse,
                product=snapshot.product, variant=snapshot.variant,
                kind=InventoryMovement.Kind.SERVICE_CONSUMPTION,
                quantity=snapshot.quantity, reference_type="booking",
                reference_id=booking.id,
                note=f"Consumo automático por {booking.service_name} · reserva {booking.public_code}",
                actor=actor,
            )
            snapshot.consumed_at = timezone.now()
            snapshot.movement_ids = [str(movement.id) for movement in movements]
            snapshot.save(update_fields=["consumed_at", "movement_ids", "updated_at"])
            record_event(
                company=booking.company, actor=actor, action="inventory.service_consumed",
                instance=snapshot,
                metadata={"booking_id": str(booking.id), "warehouse_id": str(snapshot.warehouse_id),
                          "product_id": str(snapshot.product_id), "quantity": str(snapshot.quantity),
                          "movement_ids": snapshot.movement_ids},
            )
            consumed.extend(movements)
    return consumed


def create_manual_movement(*, company, warehouse, product, kind, quantity, unit_cost=None,
                           note="", actor=None, variant=None, lot_code="", expires_on=None,
                           serials=None):
    outbound_kinds = {
        InventoryMovement.Kind.EXIT, InventoryMovement.Kind.INTERNAL_CONSUMPTION,
        InventoryMovement.Kind.LOSS, InventoryMovement.Kind.EXPIRED,
        InventoryMovement.Kind.DAMAGED,
    }
    if kind not in {InventoryMovement.Kind.ENTRY, *outbound_kinds}:
        raise ValidationError({"kind": "Tipo de movimiento manual no admitido."})
    ensure_company(warehouse, company, "warehouse")
    ensure_company(product, company, "product")
    if not warehouse.active:
        raise ValidationError({"warehouse": "La bodega está inactiva."})
    if not product.active:
        raise ValidationError({"product": "El producto está inactivo."})
    direction = (InventoryMovement.Direction.IN if kind == InventoryMovement.Kind.ENTRY
                 else InventoryMovement.Direction.OUT)
    with transaction.atomic():
        if direction == InventoryMovement.Direction.IN:
            movements = record_intake(
                company=company, warehouse=warehouse, product=product, variant=variant,
                kind=kind, direction=direction, quantity=quantity, unit_cost=unit_cost,
                reference_type="manual", note=note, actor=actor,
                lot_code=lot_code, expires_on=expires_on, serials=serials,
            )
        else:
            movements = record_consumption(
                company=company, warehouse=warehouse, product=product, variant=variant,
                kind=kind, quantity=quantity, note=note, reference_type="manual",
                actor=actor, serials=serials,
                serial_status=StockSerial.Status.SCRAPPED,
            )
        movement = movements[0]
        record_event(
            company=company, actor=actor, action=f"inventory.{kind}", instance=movement,
            metadata={"warehouse_id": str(warehouse.id), "product_id": str(product.id),
                      "variant_id": str(variant.id) if variant else None,
                      "quantity": str(movement.quantity), "direction": direction,
                      "lot_code": lot_code or None,
                      "serials": len(movements) if serials else 0},
        )
    return movement


def _normalize_purchase_lines(lines, company):
    if not lines:
        raise ValidationError({"lines": "Agrega al menos una línea."})
    seen, normalized = set(), []
    for raw in lines:
        product = ensure_company(raw["product"], company, "product")
        if not product.active:
            raise ValidationError({"lines": f"El producto {product.sku} está inactivo."})
        if product.kind != Product.Kind.STOCK:
            raise ValidationError({"lines": f"El objeto {product.sku} no maneja stock."})
        variant = ensure_variant(raw.get("variant"), product, company)
        quantity = _decimal(raw["quantity"])
        unit_cost = _decimal(raw.get("unit_cost", 0))
        if quantity <= 0:
            raise ValidationError({"lines": "Las cantidades deben ser mayores que cero."})
        if unit_cost < 0:
            raise ValidationError({"lines": "Los costos no pueden ser negativos."})
        key = (product.pk, variant.pk if variant is not None else None)
        if key in seen:
            raise ValidationError({"lines": "No repitas productos o variantes en las líneas."})
        seen.add(key)
        normalized.append({
            "product": product, "variant": variant, "quantity": quantity, "unit_cost": unit_cost,
            "lot_code": str(raw.get("lot_code") or "").strip(),
            "expires_on": raw.get("expires_on") or None,
        })
    return normalized


def create_purchase_order(*, company, supplier, warehouse, lines, expected_at=None,
                          due_date=None, notes="", actor=None):
    ensure_company(supplier, company, "supplier")
    ensure_company(warehouse, company, "warehouse")
    if not supplier.active:
        raise ValidationError({"supplier": "El proveedor está inactivo."})
    if not warehouse.active:
        raise ValidationError({"warehouse": "La bodega está inactiva."})
    normalized = _normalize_purchase_lines(lines, company)
    total = sum((line["quantity"] * line["unit_cost"] for line in normalized), Decimal("0"))

    with transaction.atomic():
        order = PurchaseOrder.objects.create(
            company=company, supplier=supplier, warehouse=warehouse,
            expected_at=expected_at, due_date=due_date, notes=notes,
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
        )
        PurchaseLine.objects.bulk_create([
            PurchaseLine(company=company, purchase=order, **line) for line in normalized
        ])
        record_event(company=company, actor=actor, action="purchase_order.created", instance=order,
                     metadata={"lines": len(normalized), "total": str(total)})
    return order


def update_purchase_order(*, order, actor=None, **changes):
    with transaction.atomic():
        current = PurchaseOrder.objects.select_for_update().get(pk=order.pk)
        if current.status != PurchaseOrder.Status.DRAFT:
            raise InvalidInventoryState("Solo se puede editar una orden en borrador.")
        supplier = changes.get("supplier", current.supplier)
        warehouse = changes.get("warehouse", current.warehouse)
        ensure_company(supplier, current.company, "supplier")
        ensure_company(warehouse, current.company, "warehouse")
        if not supplier.active:
            raise ValidationError({"supplier": "El proveedor está inactivo."})
        if not warehouse.active:
            raise ValidationError({"warehouse": "La bodega está inactiva."})
        for field in ("supplier", "warehouse", "expected_at", "due_date", "notes"):
            if field in changes:
                setattr(current, field, changes[field])
        current.save()
        record_event(company=current.company, actor=actor, action="purchase_order.updated",
                     instance=current, metadata={"fields": sorted(changes)})
    return current


def submit_purchase_order(*, order, actor=None):
    with transaction.atomic():
        current = PurchaseOrder.objects.select_for_update().get(pk=order.pk)
        if current.status == PurchaseOrder.Status.ORDERED:
            return current
        if current.status != PurchaseOrder.Status.DRAFT:
            raise InvalidInventoryState("Solo se puede pedir una orden en borrador.")
        if not current.lines.exists():
            raise InventoryError("La orden no tiene líneas.")
        current.status = PurchaseOrder.Status.ORDERED
        current.ordered_at = timezone.now()
        current.save(update_fields=["status", "ordered_at", "updated_at"])
        record_event(company=current.company, actor=actor, action="purchase_order.submitted", instance=current)
    return current


def receive_purchase_order(*, order, actor=None, receipt_lines=None, note="",
                           serials_by_line=None):
    receipt_lines = receipt_lines or []
    serials_by_line = serials_by_line or {}
    with transaction.atomic():
        current = (PurchaseOrder.objects.select_for_update(of=("self",))
                   .select_related("company", "supplier", "warehouse").get(pk=order.pk))
        if current.status == PurchaseOrder.Status.RECEIVED:
            return current
        if current.status not in {PurchaseOrder.Status.ORDERED,
                                  PurchaseOrder.Status.PARTIALLY_RECEIVED}:
            raise InvalidInventoryState(
                "Solo se puede recibir una orden pedida o parcialmente recibida."
            )
        lines = {
            line.id: line
            for line in current.lines.select_related("product", "variant")
            .select_for_update(of=("self",)).order_by("product_id")
        }
        if not lines:
            raise InventoryError("La orden no tiene líneas.")

        if receipt_lines:
            requested = {}
            for raw in receipt_lines:
                line = raw["line"]
                ensure_company(line, current.company, "line")
                if line.purchase_id != current.id:
                    raise ValidationError({"lines": "La línea no pertenece a la orden."})
                if line.id in requested:
                    raise ValidationError({"lines": "No repitas la misma línea en la recepción."})
                pending = line.quantity - line.received_quantity
                if raw["quantity"] > pending:
                    raise ValidationError(
                        {"lines": f"No puedes recibir más de lo pedido en {line.product.sku}."}
                    )
                requested[line.id] = raw
            targets = [(lines[line_id], raw) for line_id, raw in requested.items()]
        else:
            targets = [
                (line, {"quantity": line.quantity - line.received_quantity})
                for line in lines.values() if line.quantity > line.received_quantity
            ]
        if not targets:
            raise ValidationError({"lines": "No quedan cantidades pendientes por recibir."})

        for line, raw in targets:
            quantity = _decimal(raw["quantity"])
            record_intake(
                company=current.company, warehouse=current.warehouse, product=line.product,
                variant=line.variant,
                kind=InventoryMovement.Kind.PURCHASE_RECEIPT,
                direction=InventoryMovement.Direction.IN, quantity=quantity,
                unit_cost=line.unit_cost, reference_type="purchase_order",
                reference_id=current.id,
                note=note or f"Recepción {current.number}", actor=actor,
                lot_code=str(raw.get("lot_code") or line.lot_code or "").strip(),
                expires_on=raw.get("expires_on") or line.expires_on,
                serials=(raw.get("serials") or serials_by_line.get(str(line.id))
                         or serials_by_line.get(line.id)),
            )
            line.received_quantity = line.received_quantity + quantity
            line.save(update_fields=["received_quantity", "updated_at"])
            if line.variant_id is None and line.product.cost != line.unit_cost:
                line.product.cost = line.unit_cost
                line.product.save(update_fields=["cost", "updated_at"])

        complete = all(line.received_quantity >= line.quantity for line in lines.values())
        current.status = (PurchaseOrder.Status.RECEIVED if complete
                          else PurchaseOrder.Status.PARTIALLY_RECEIVED)
        if complete:
            current.received_at = timezone.now()
            current.save(update_fields=["status", "received_at", "updated_at"])
            action = "purchase_order.received"
        else:
            current.save(update_fields=["status", "updated_at"])
            action = "purchase_order.partially_received"
        record_event(company=current.company, actor=actor, action=action, instance=current,
                     metadata={"total": str(current.total)})
    return current


def return_purchase_order(*, order, lines, reason, actor=None):
    reason = str(reason or "").strip()
    if not reason:
        raise ValidationError({"reason": "Indica el motivo de la devolución."})
    if not lines:
        raise ValidationError({"lines": "Agrega al menos una línea devuelta."})
    with transaction.atomic():
        current = PurchaseOrder.objects.select_for_update(of=("self",)).select_related(
            "company", "supplier", "warehouse",
        ).get(pk=order.pk)
        if current.status in {PurchaseOrder.Status.DRAFT, PurchaseOrder.Status.ORDERED}:
            raise InvalidInventoryState("Solo se puede devolver inventario que ya fue recibido.")
        purchase_lines = {
            line.id: line for line in current.lines.select_related("product", "variant")
            .select_for_update(of=("self",)).order_by("product_id")
        }
        seen, normalized = set(), []
        for raw in lines:
            line = raw["purchase_line"]
            ensure_company(line, current.company, "purchase_line")
            if line.purchase_id != current.id or line.id in seen:
                raise ValidationError({"lines": "Las líneas deben ser únicas y pertenecer a esta orden."})
            seen.add(line.id)
            line = purchase_lines[line.id]
            quantity = _decimal(raw["quantity"])
            if quantity <= 0 or quantity > line.returnable_quantity:
                raise ValidationError({"quantity": f"La cantidad supera lo recibido disponible de {line.product.sku}."})
            batch = raw.get("batch")
            if line.product.track_batches:
                if batch is None or batch.company_id != current.company_id:
                    raise ValidationError({"batch": f"Selecciona el lote recibido de {line.product.sku}."})
                if batch.product_id != line.product_id or batch.warehouse_id != current.warehouse_id:
                    raise ValidationError({"batch": "El lote no pertenece al producto/bodega de la compra."})
                received = InventoryMovement.objects.filter(
                    company=current.company, kind=InventoryMovement.Kind.PURCHASE_RECEIPT,
                    reference_type="purchase_order", reference_id=str(current.id),
                    product=line.product, variant=line.variant, batch=batch,
                ).aggregate(total=Sum("quantity"))["total"] or Decimal("0")
                returned = SupplierReturnLine.objects.filter(
                    company=current.company, purchase_line=line, batch=batch,
                ).aggregate(total=Sum("quantity"))["total"] or Decimal("0")
                if returned + quantity > received:
                    raise ValidationError({"quantity": "La cantidad supera lo recibido de ese lote."})
            elif batch is not None:
                raise ValidationError({"batch": "Este producto no tiene seguimiento por lote."})
            serials = [str(item).strip() for item in raw.get("serials", []) if str(item).strip()]
            if line.product.track_serials:
                if quantity != int(quantity) or len(serials) != int(quantity):
                    raise ValidationError({"serials": "Indica una serie por unidad devuelta."})
                if len(serials) != len(set(serials)):
                    raise ValidationError({"serials": "No repitas números de serie."})
                valid_serials = StockSerial.objects.filter(
                    company=current.company, product=line.product, variant=line.variant,
                    warehouse=current.warehouse, status=StockSerial.Status.IN_STOCK,
                    serial__in=serials,
                    movements__kind=InventoryMovement.Kind.PURCHASE_RECEIPT,
                    movements__reference_type="purchase_order",
                    movements__reference_id=str(current.id),
                ).distinct().count()
                if valid_serials != len(serials):
                    raise ValidationError({"serials": "Las series deben pertenecer a esta recepción y seguir en stock."})
            elif serials:
                raise ValidationError({"serials": "El producto no usa números de serie."})
            normalized.append((line, quantity, batch, serials))

        document = SupplierReturn.objects.create(
            company=current.company, purchase=current, reason=reason[:240], created_by=actor,
        )
        movement_ids = []
        for line, quantity, batch, serials in normalized:
            SupplierReturnLine.objects.create(
                company=current.company, supplier_return=document, purchase_line=line,
                batch=batch, quantity=quantity, serials=serials,
            )
            movements = record_consumption(
                company=current.company, warehouse=current.warehouse, product=line.product,
                variant=line.variant, batch=batch, kind=InventoryMovement.Kind.SUPPLIER_RETURN,
                quantity=quantity, unit_cost=line.unit_cost, reference_type="supplier_return",
                reference_id=document.id, note=reason, actor=actor, serials=serials or None,
                serial_status=StockSerial.Status.RETURNED,
            )
            movement_ids.extend(str(movement.id) for movement in movements)
        record_event(
            company=current.company, actor=actor, action="inventory.supplier_return", instance=document,
            metadata={"purchase_id": str(current.id), "reason": reason,
                      "movement_ids": movement_ids},
        )
    return document


def cancel_purchase_order(*, order, actor=None, reason=""):
    with transaction.atomic():
        current = PurchaseOrder.objects.select_for_update().get(pk=order.pk)
        if current.status == PurchaseOrder.Status.CANCELED:
            return current
        if current.status == PurchaseOrder.Status.RECEIVED:
            raise InvalidInventoryState("Una orden recibida no se cancela; registra una devolución.")
        current.status = PurchaseOrder.Status.CANCELED
        current.canceled_at = timezone.now()
        current.save(update_fields=["status", "canceled_at", "updated_at"])
        record_event(company=current.company, actor=actor, action="purchase_order.canceled",
                     instance=current, metadata={"reason": reason})
    return current


def record_supplier_payment(*, purchase, amount, method=SupplierPayment.Method.TRANSFER,
                            paid_at=None, reference="", actor=None):
    with transaction.atomic():
        current = PurchaseOrder.objects.select_for_update().get(pk=purchase.pk)
        if current.status == PurchaseOrder.Status.CANCELED:
            raise InvalidInventoryState("No se registran pagos en una orden cancelada.")
        amount = _decimal(amount)
        if amount == 0:
            raise ValidationError({"amount": "El monto no puede ser cero."})
        payment = SupplierPayment.objects.create(
            company=current.company, purchase=current, amount=amount, method=method,
            paid_at=paid_at or timezone.now(), reference=reference,
            actor=actor if getattr(actor, "is_authenticated", False) else None,
        )
        record_event(
            company=current.company, actor=actor,
            action="purchase_order.payment_registered", instance=current,
            metadata={"payment_id": str(payment.id), "amount": str(amount)},
        )
    return payment


def _normalize_transfer_lines(lines, company):
    if not lines:
        raise ValidationError({"lines": "Agrega al menos una línea."})
    seen, normalized = set(), []
    for raw in lines:
        product = ensure_company(raw["product"], company, "product")
        if product.kind != Product.Kind.STOCK:
            raise ValidationError({"lines": f"El objeto {product.sku} no maneja stock."})
        variant = ensure_variant(raw.get("variant"), product, company)
        quantity = _decimal(raw["quantity"])
        if quantity <= 0:
            raise ValidationError({"lines": "Las cantidades deben ser mayores que cero."})
        serials = _clean_serials(raw.get("serials"))
        if product.track_serials:
            if not serials:
                raise NeedsSerials("El producto exige números de serie.")
            if quantity != int(quantity) or int(quantity) != len(serials):
                raise ValidationError({"lines": "Registra una serie por unidad."})
        key = (product.pk, variant.pk if variant is not None else None)
        if key in seen:
            raise ValidationError({"lines": "No repitas productos o variantes en las líneas."})
        seen.add(key)
        normalized.append({
            "product": product, "variant": variant, "quantity": quantity, "serials": serials,
        })
    return normalized


def create_transfer(*, company, from_warehouse, to_warehouse, lines, notes="", actor=None):
    ensure_company(from_warehouse, company, "from_warehouse")
    ensure_company(to_warehouse, company, "to_warehouse")
    if from_warehouse.pk == to_warehouse.pk:
        raise ValidationError({"to_warehouse": "La bodega de destino debe ser distinta del origen."})
    if not from_warehouse.active or not to_warehouse.active:
        raise ValidationError({"warehouse": "Las bodegas deben estar activas."})
    normalized = _normalize_transfer_lines(lines, company)

    with transaction.atomic():
        transfer = Transfer.objects.create(
            company=company, from_warehouse=from_warehouse, to_warehouse=to_warehouse,
            notes=notes, created_by=actor if getattr(actor, "is_authenticated", False) else None,
        )
        TransferLine.objects.bulk_create([
            TransferLine(company=company, transfer=transfer, **line) for line in normalized
        ])
        record_event(company=company, actor=actor, action="transfer.created", instance=transfer,
                     metadata={"lines": len(normalized)})
    return transfer


def request_transfer(*, transfer, actor=None):
    with transaction.atomic():
        current = Transfer.objects.select_for_update().get(pk=transfer.pk)
        if current.status == Transfer.Status.REQUESTED:
            return current
        if current.status != Transfer.Status.DRAFT:
            raise InvalidInventoryState("Solo se puede solicitar una transferencia en borrador.")
        if not current.lines.exists():
            raise InventoryError("La transferencia no tiene líneas.")
        current.status = Transfer.Status.REQUESTED
        current.requested_at = timezone.now()
        current.save(update_fields=["status", "requested_at", "updated_at"])
        record_event(company=current.company, actor=actor, action="transfer.requested",
                     instance=current)
    return current


def approve_transfer(*, transfer, actor=None):
    with transaction.atomic():
        current = Transfer.objects.select_for_update().get(pk=transfer.pk)
        if current.status == Transfer.Status.APPROVED:
            return current
        if current.status != Transfer.Status.REQUESTED:
            raise InvalidInventoryState("Solo se puede aprobar una transferencia solicitada.")
        current.status = Transfer.Status.APPROVED
        current.approved_at = timezone.now()
        current.save(update_fields=["status", "approved_at", "updated_at"])
        record_event(company=current.company, actor=actor, action="transfer.approved",
                     instance=current)
    return current


def dispatch_transfer(*, transfer, actor=None):
    with transaction.atomic():
        current = (Transfer.objects.select_for_update(of=("self",))
                   .select_related("company", "from_warehouse", "to_warehouse").get(pk=transfer.pk))
        if current.status == Transfer.Status.DISPATCHED:
            return current
        if current.status != Transfer.Status.APPROVED:
            raise InvalidInventoryState("Solo se puede despachar una transferencia aprobada.")
        if not current.from_warehouse.active or not current.to_warehouse.active:
            raise InvalidInventoryState("Las bodegas deben estar activas para despachar.")
        lines = list(current.lines.select_related("product", "variant").order_by("product_id"))
        if not lines:
            raise InventoryError("La transferencia no tiene líneas.")
        for line in lines:
            if line.product.track_serials:
                movements = record_consumption(
                    company=current.company, warehouse=current.from_warehouse,
                    product=line.product, variant=line.variant,
                    kind=InventoryMovement.Kind.TRANSFER_OUT, quantity=line.quantity,
                    reference_type="transfer", reference_id=current.id,
                    note=f"Despacho {current.number}", actor=actor,
                    serials=line.serials, serial_status=StockSerial.Status.IN_TRANSIT,
                )
            elif line.product.track_batches:
                movements = record_consumption(
                    company=current.company, warehouse=current.from_warehouse,
                    product=line.product, variant=line.variant,
                    kind=InventoryMovement.Kind.TRANSFER_OUT, quantity=line.quantity,
                    reference_type="transfer", reference_id=current.id,
                    note=f"Despacho {current.number}", actor=actor,
                )
            else:
                movements = [record_movement(
                    company=current.company, warehouse=current.from_warehouse,
                    product=line.product, variant=line.variant,
                    kind=InventoryMovement.Kind.TRANSFER_OUT,
                    direction=InventoryMovement.Direction.OUT, quantity=line.quantity,
                    reference_type="transfer", reference_id=current.id,
                    note=f"Despacho {current.number}", actor=actor,
                )]
            line.unit_cost = movements[0].unit_cost
            line.save(update_fields=["unit_cost", "updated_at"])
        current.status = Transfer.Status.DISPATCHED
        current.dispatched_at = timezone.now()
        current.save(update_fields=["status", "dispatched_at", "updated_at"])
        record_event(company=current.company, actor=actor, action="transfer.dispatched", instance=current)
    return current


def receive_transfer(*, transfer, actor=None, received_lines=None, reason=""):
    received_lines = received_lines or {}
    reason = str(reason or "").strip()
    with transaction.atomic():
        current = (Transfer.objects.select_for_update(of=("self",))
                   .select_related("company", "from_warehouse", "to_warehouse").get(pk=transfer.pk))
        if current.status == Transfer.Status.RECEIVED:
            return current
        if current.status != Transfer.Status.DISPATCHED:
            raise InvalidInventoryState("Solo se puede recibir una transferencia despachada.")
        lines = list(current.lines.select_related("product", "variant").order_by("product_id"))
        if not lines:
            raise InventoryError("La transferencia no tiene líneas.")

        received, received_serials = {}, {}
        for line in lines:
            raw = (received_lines.get(str(line.id)) or received_lines.get(line.id)
                   or {})
            if line.product.track_serials:
                dispatched = [str(value) for value in (line.serials or [])]
                if raw.get("serials") is None:
                    values = dispatched
                else:
                    values = _clean_serials(raw["serials"])
                    if not set(values).issubset(set(dispatched)):
                        raise ValidationError(
                            {"lines": f"La serie no pertenece al despacho de {line.product.sku}."}
                        )
                received_serials[line.id] = values
                received[line.id] = Decimal(len(values))
            else:
                quantity = (_decimal(raw["received_quantity"])
                            if raw.get("received_quantity") is not None else line.quantity)
                if quantity < 0 or quantity > line.quantity:
                    raise ValidationError(
                        {"lines": f"La cantidad recibida de {line.product.sku} está fuera de rango."}
                    )
                received[line.id] = quantity

        difference = sum((line.quantity - received[line.id] for line in lines), Decimal("0"))
        if difference > 0 and not reason:
            raise ValidationError({"reason": "Indica el motivo de la diferencia."})

        _move_transfer_stock(
            current, warehouse=current.to_warehouse, kind=InventoryMovement.Kind.TRANSFER_IN,
            note=f"Recepción {current.number}", actor=actor,
            serial_status=StockSerial.Status.IN_STOCK,
        )
        for line in lines:
            missing = line.quantity - received[line.id]
            if missing > 0:
                note = f"Pérdida en tránsito {current.number}: {reason}"[:240]
                if line.product.track_serials:
                    for value in (set(map(str, line.serials or []))
                                  - set(received_serials[line.id])):
                        serial = (StockSerial.objects.select_for_update()
                                  .filter(company=current.company, warehouse=current.to_warehouse,
                                          product=line.product, serial=value,
                                          status=StockSerial.Status.IN_STOCK).first())
                        if serial is None:
                            continue
                        record_movement(
                            company=current.company, warehouse=current.to_warehouse,
                            product=line.product, variant=line.variant,
                            kind=InventoryMovement.Kind.TRANSFER_LOSS,
                            direction=InventoryMovement.Direction.OUT, quantity=Decimal("1"),
                            unit_cost=serial.batch.unit_cost if serial.batch else None,
                            reference_type="transfer", reference_id=current.id,
                            note=note, actor=actor, serial=serial,
                        )
                        serial.status = StockSerial.Status.SCRAPPED
                        serial.save(update_fields=["status", "updated_at"])
                elif line.product.track_batches:
                    record_consumption(
                        company=current.company, warehouse=current.to_warehouse,
                        product=line.product, variant=line.variant,
                        kind=InventoryMovement.Kind.TRANSFER_LOSS, quantity=missing,
                        reference_type="transfer", reference_id=current.id,
                        note=note, actor=actor,
                    )
                else:
                    record_movement(
                        company=current.company, warehouse=current.to_warehouse,
                        product=line.product, variant=line.variant,
                        kind=InventoryMovement.Kind.TRANSFER_LOSS,
                        direction=InventoryMovement.Direction.OUT, quantity=missing,
                        reference_type="transfer", reference_id=current.id,
                        note=note, actor=actor,
                    )
            line.received_quantity = received[line.id]
            line.save(update_fields=["received_quantity", "updated_at"])

        current.status = Transfer.Status.RECEIVED
        current.completed_at = timezone.now()
        current.save(update_fields=["status", "completed_at", "updated_at"])
        record_event(company=current.company, actor=actor, action="transfer.received",
                     instance=current, metadata={"lost": str(difference)})
    return current


def cancel_transfer(*, transfer, actor=None, reason=""):
    with transaction.atomic():
        current = (Transfer.objects.select_for_update(of=("self",))
                   .select_related("company", "from_warehouse", "to_warehouse").get(pk=transfer.pk))
        if current.status == Transfer.Status.CANCELED:
            return current
        if current.status == Transfer.Status.RECEIVED:
            raise InvalidInventoryState("Una transferencia recibida no se cancela.")
        if current.status == Transfer.Status.DISPATCHED:
            _move_transfer_stock(
                current, warehouse=current.from_warehouse,
                kind=InventoryMovement.Kind.TRANSFER_IN,
                note=f"Devolución por cancelación {current.number}", actor=actor,
                serial_status=StockSerial.Status.IN_STOCK,
            )
        current.status = Transfer.Status.CANCELED
        current.canceled_at = timezone.now()
        current.save(update_fields=["status", "canceled_at", "updated_at"])
        record_event(company=current.company, actor=actor, action="transfer.canceled",
                     instance=current, metadata={"reason": reason})
    return current


def _move_transfer_stock(transfer, *, warehouse, kind, note, actor, serial_status):
    """Re-enter what the dispatch actually consumed into the target warehouse."""
    movements = list(
        InventoryMovement.objects.filter(
            company=transfer.company, kind=InventoryMovement.Kind.TRANSFER_OUT,
            reference_type="transfer", reference_id=str(transfer.id),
        ).select_related("product", "variant", "batch", "serial").order_by("created_at", "id")
    )
    for movement in movements:
        if movement.serial_id is not None:
            serial = StockSerial.objects.select_for_update().get(pk=movement.serial_id)
            target_batch = None
            if serial.batch_id is not None:
                origin = StockBatch.objects.get(pk=serial.batch_id)
                target_batch, _ = StockBatch.objects.get_or_create(
                    company=transfer.company, warehouse=warehouse,
                    product=movement.product, variant=movement.variant,
                    lot_code=origin.lot_code,
                    defaults={"expires_on": origin.expires_on,
                              "unit_cost": origin.unit_cost, "quantity": Decimal("0")},
                )
            serial.batch = target_batch
            serial.warehouse = warehouse
            serial.status = serial_status
            serial.save(update_fields=["batch", "warehouse", "status", "updated_at"])
            record_movement(
                company=transfer.company, warehouse=warehouse, product=movement.product,
                variant=movement.variant, kind=kind, direction=InventoryMovement.Direction.IN,
                quantity=Decimal("1"), unit_cost=movement.unit_cost,
                reference_type="transfer", reference_id=transfer.id, note=note, actor=actor,
                serial=serial,
            )
        elif movement.batch_id is not None:
            origin = StockBatch.objects.get(pk=movement.batch_id)
            record_intake(
                company=transfer.company, warehouse=warehouse, product=movement.product,
                variant=movement.variant, kind=kind, quantity=movement.quantity,
                unit_cost=movement.unit_cost, reference_type="transfer",
                reference_id=transfer.id, note=note, actor=actor,
                lot_code=origin.lot_code, expires_on=origin.expires_on,
            )
        else:
            record_movement(
                company=transfer.company, warehouse=warehouse, product=movement.product,
                variant=movement.variant, kind=kind, direction=InventoryMovement.Direction.IN,
                quantity=movement.quantity, unit_cost=movement.unit_cost,
                reference_type="transfer", reference_id=transfer.id, note=note, actor=actor,
            )


def _normalize_stocktake_lines(lines, company):
    if not lines:
        raise ValidationError({"lines": "Agrega al menos una línea."})
    seen, normalized = set(), []
    for raw in lines:
        product = ensure_company(raw["product"], company, "product")
        if product.kind != Product.Kind.STOCK:
            raise ValidationError({"lines": f"El objeto {product.sku} no maneja stock."})
        variant = ensure_variant(raw.get("variant"), product, company)
        batch = raw.get("batch") or None
        if batch is not None:
            ensure_company(batch, company, "batch")
            if batch.product_id != product.id or batch.warehouse.company_id != company.id:
                raise ValidationError({"lines": "El lote no corresponde al producto."})
        serials = _clean_serials(raw.get("serials"))
        if product.track_serials:
            if not serials:
                raise NeedsSerials("El producto exige números de serie.")
            counted = Decimal(len(serials))
        else:
            counted = _decimal(raw["counted_quantity"])
        if counted < 0:
            raise ValidationError({"lines": "Las cantidades contadas no pueden ser negativas."})
        key = (product.pk, variant.pk if variant is not None else None,
               batch.pk if batch is not None else None)
        if key in seen:
            raise ValidationError({"lines": "No repitas productos, variantes o lotes en las líneas."})
        seen.add(key)
        normalized.append({
            "product": product, "variant": variant, "counted_quantity": counted,
            "batch": batch, "serials": serials,
        })
    return normalized


def create_stocktake(*, company, warehouse, lines, notes="", actor=None):
    ensure_company(warehouse, company, "warehouse")
    if not warehouse.active:
        raise ValidationError({"warehouse": "La bodega está inactiva."})
    normalized = _normalize_stocktake_lines(lines, company)

    with transaction.atomic():
        stocktake = Stocktake.objects.create(
            company=company, warehouse=warehouse, notes=notes,
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
        )
        StocktakeLine.objects.bulk_create([
            StocktakeLine(company=company, stocktake=stocktake, **line) for line in normalized
        ])
        record_event(company=company, actor=actor, action="stocktake.created", instance=stocktake,
                     metadata={"lines": len(normalized)})
    return stocktake


def complete_stocktake(*, stocktake, actor=None):
    with transaction.atomic():
        current = (Stocktake.objects.select_for_update(of=("self",))
                   .select_related("company", "warehouse").get(pk=stocktake.pk))
        if current.status == Stocktake.Status.COMPLETED:
            return current
        if current.status != Stocktake.Status.DRAFT:
            raise InvalidInventoryState("Solo se puede conciliar un conteo en borrador.")
        lines = list(current.lines.select_related("product", "variant").order_by("product_id"))
        if not lines:
            raise InventoryError("El conteo no tiene líneas.")
        adjustments = 0
        for line in lines:
            if line.product.track_serials:
                in_stock = list(
                    StockSerial.objects.select_for_update().filter(
                        company=current.company, warehouse=current.warehouse,
                        product=line.product, variant=line.variant,
                        status=StockSerial.Status.IN_STOCK,
                    )
                )
                expected = Decimal(len(in_stock))
                difference = line.counted_quantity - expected
                line.expected_quantity = expected
                line.difference = difference
                line.save(update_fields=["expected_quantity", "difference", "updated_at"])
                counted = set(line.serials)
                missing = [serial for serial in in_stock if serial.serial not in counted]
                if not missing:
                    continue
                adjustments += 1
                for serial in missing:
                    record_movement(
                        company=current.company, warehouse=current.warehouse,
                        product=line.product, variant=line.variant,
                        kind=InventoryMovement.Kind.STOCKTAKE,
                        direction=InventoryMovement.Direction.OUT, quantity=1,
                        unit_cost=serial.batch.unit_cost if serial.batch_id else None,
                        reference_type="stocktake", reference_id=current.id,
                        note=f"Conteo {current.number}", actor=actor, serial=serial,
                    )
                    serial.status = StockSerial.Status.SCRAPPED
                    serial.save(update_fields=["status", "updated_at"])
                continue
            if line.batch_id is not None:
                batch = _lock_batch(
                    line.batch, current.company, current.warehouse, line.product, line.variant,
                )
                expected = batch.quantity
                difference = line.counted_quantity - expected
                line.expected_quantity = expected
                line.difference = difference
                line.save(update_fields=["expected_quantity", "difference", "updated_at"])
                if difference == 0:
                    continue
                adjustments += 1
                record_movement(
                    company=current.company, warehouse=current.warehouse, product=line.product,
                    variant=line.variant, kind=InventoryMovement.Kind.STOCKTAKE,
                    direction=(InventoryMovement.Direction.IN if difference > 0
                               else InventoryMovement.Direction.OUT),
                    quantity=abs(difference), unit_cost=batch.unit_cost,
                    reference_type="stocktake", reference_id=current.id,
                    note=f"Conteo {current.number}", actor=actor, batch=batch,
                )
                continue
            balance = _locked_balance(
                current.company, current.warehouse, line.product, line.variant,
            )
            expected = balance.quantity
            difference = line.counted_quantity - expected
            line.expected_quantity = expected
            line.difference = difference
            line.save(update_fields=["expected_quantity", "difference", "updated_at"])
            if difference == 0:
                continue
            adjustments += 1
            record_movement(
                company=current.company, warehouse=current.warehouse, product=line.product,
                variant=line.variant,
                kind=InventoryMovement.Kind.STOCKTAKE,
                direction=(InventoryMovement.Direction.IN if difference > 0
                           else InventoryMovement.Direction.OUT),
                quantity=abs(difference), unit_cost=balance.average_cost,
                reference_type="stocktake", reference_id=current.id,
                note=f"Conteo {current.number}", actor=actor,
            )
        current.status = Stocktake.Status.COMPLETED
        current.completed_at = timezone.now()
        current.save(update_fields=["status", "completed_at", "updated_at"])
        record_event(company=current.company, actor=actor, action="stocktake.completed",
                     instance=current, metadata={"adjustments": adjustments})
    return current


def cancel_stocktake(*, stocktake, actor=None, reason=""):
    with transaction.atomic():
        current = Stocktake.objects.select_for_update().get(pk=stocktake.pk)
        if current.status == Stocktake.Status.CANCELED:
            return current
        if current.status == Stocktake.Status.COMPLETED:
            raise InvalidInventoryState("Un conteo conciliado no se cancela.")
        current.status = Stocktake.Status.CANCELED
        current.canceled_at = timezone.now()
        current.save(update_fields=["status", "canceled_at", "updated_at"])
        record_event(company=current.company, actor=actor, action="stocktake.canceled",
                     instance=current, metadata={"reason": reason})
    return current
