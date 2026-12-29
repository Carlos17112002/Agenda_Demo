from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.services import record_event
from apps.inventory.models import (
    CustomerReturn,
    CustomerReturnLine,
    InventoryMovement,
    StockSerial,
)
from apps.inventory.services import (
    NeedsSerials,
    ensure_variant,
    record_consumption,
    record_movement,
)

from .errors import InvalidCashState, InvalidSaleState, SalesError
from .models import (
    BookingCommission,
    CashSession,
    CommissionRate,
    CommissionReversal,
    CustomerPackage,
    Expense,
    PaymentRecord,
    Sale,
    SaleLine,
)
from .packages import issue_customer_packages, revoke_customer_packages


def _decimal(value):
    return Decimal(str(value))


def accrue_booking_commission(*, booking, actor=None):
    rate = CommissionRate.objects.select_for_update().filter(
        company=booking.company, worker=booking.worker, service=booking.service, active=True,
    ).first()
    if rate is None:
        return None
    # A prepaid session is worth what the customer paid for it, not the list price.
    base = booking.customer_package.session_value if booking.customer_package_id else booking.price
    amount = (base * rate.percentage / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP,
    )
    commission, created = BookingCommission.objects.get_or_create(
        company=booking.company,
        booking=booking,
        defaults={
            "worker": booking.worker, "service": booking.service, "branch": booking.branch,
            "percentage": rate.percentage, "base_amount": base, "amount": amount,
        },
    )
    if created:
        record_event(
            company=booking.company, actor=actor, action="commission.accrued",
            instance=commission,
            metadata={"booking_id": str(booking.id), "amount": str(amount)},
        )
    return commission


def reverse_booking_commission(*, commission, reason, amount=None, actor=None):
    reason = str(reason or "").strip()
    if not reason:
        raise ValidationError({"reason": "Indica el motivo del reverso."})
    with transaction.atomic():
        current = BookingCommission.objects.select_for_update().get(pk=commission.pk)
        already_reversed = sum(
            current.reversals.values_list("amount", flat=True), Decimal("0"),
        )
        remaining = current.amount - already_reversed
        amount = remaining if amount is None else _decimal(amount)
        if amount <= 0 or amount > remaining:
            raise ValidationError({"amount": f"El monto debe ser mayor que cero y no superar {remaining:.2f}."})
        reversal = CommissionReversal.objects.create(
            company=current.company, commission=current, amount=amount,
            reason=reason[:240],
            actor=actor if getattr(actor, "is_authenticated", False) else None,
        )
        record_event(
            company=current.company, actor=actor, action="commission.reversed",
            instance=reversal,
            metadata={"commission_id": str(current.id), "amount": str(amount), "reason": reason},
        )
    return reversal


def _ensure_company(value, company, field):
    if value is None or value.company_id != company.id:
        raise ValidationError({field: "El recurso debe pertenecer a la empresa activa."})
    return value


def _validate_branch(branch, company):
    _ensure_company(branch, company, "branch")
    if not branch.active:
        raise ValidationError({"branch": "La sucursal está inactiva."})
    return branch


def _normalize_sale_lines(lines, company):
    if not lines:
        raise ValidationError({"lines": "Agrega al menos una línea."})
    seen, normalized = set(), []
    for raw in lines:
        product, service, package = raw.get("product"), raw.get("service"), raw.get("package")
        if sum(item is not None for item in (product, service, package)) != 1:
            raise ValidationError({
                "lines": "Cada línea debe tener un producto, un servicio o un plan, solo uno.",
            })
        quantity = _decimal(raw["quantity"])
        if quantity <= 0:
            raise ValidationError({"lines": "Las cantidades deben ser mayores que cero."})

        if product is not None:
            _ensure_company(product, company, "product")
            if not product.active:
                raise ValidationError({"lines": f"El producto {product.sku} está inactivo."})
            if product.kind != "stock":
                raise ValidationError({"lines": f"El objeto {product.sku} no maneja stock."})
            variant = ensure_variant(raw.get("variant"), product, company)
            serials = [str(value).strip() for value in (raw.get("serials") or [])
                       if str(value).strip()]
            batch = raw.get("batch")
            if product.track_serials:
                if quantity != quantity.to_integral_value() or len(serials) != int(quantity):
                    raise NeedsSerials(f"Selecciona una serie por unidad de {product.sku}.")
            elif serials:
                raise ValidationError({"lines": f"El producto {product.sku} no usa series."})
            if product.track_batches and batch is not None:
                _ensure_company(batch, company, "batch")
                if batch.product_id != product.id:
                    raise ValidationError({"lines": f"El lote no pertenece a {product.sku}."})
            elif not product.track_batches and batch is not None:
                raise ValidationError({"lines": f"El producto {product.sku} no usa lotes."})
            if variant is not None:
                key = ("variant", variant.pk, tuple(sorted(serials)))
                default_price = variant.effective_price
                description = f"{product.name} · {variant.name}"
                sku = variant.sku
            else:
                key = ("product", product.pk, tuple(sorted(serials)))
                default_price = product.price
                description = product.name
                sku = product.sku
            price = raw.get("unit_price")
            price = default_price if price is None else _decimal(price)
            entry = {
                "kind": SaleLine.Kind.PRODUCT, "product": product, "variant": variant,
                "variant_name": variant.name if variant is not None else "",
                "service": None, "description": description, "sku": sku,
                "batch": batch, "serials": serials,
            }
        elif package is not None:
            _ensure_company(package, company, "package")
            if not package.active:
                raise ValidationError({"lines": f"El plan {package.name} está inactivo."})
            if quantity != 1:
                raise ValidationError({"lines": "Vende los planes de a uno por línea."})
            key = ("package", package.pk)
            price = raw.get("unit_price")
            price = package.price if price is None else _decimal(price)
            entry = {
                "kind": SaleLine.Kind.PACKAGE, "product": None, "variant": None,
                "variant_name": "", "service": None, "package": package,
                "description": package.name, "sku": "",
            }
        else:
            _ensure_company(service, company, "service")
            if not service.active:
                raise ValidationError({"lines": f"El servicio {service.name} está inactivo."})
            if raw.get("variant") is not None:
                raise ValidationError({"lines": "Un servicio no admite variantes."})
            key = ("service", service.pk)
            price = raw.get("unit_price")
            price = service.price if price is None else _decimal(price)
            entry = {
                "kind": SaleLine.Kind.SERVICE, "product": None, "variant": None,
                "variant_name": "", "service": service,
                "description": service.name, "sku": "",
            }

        if price < 0:
            raise ValidationError({"lines": "Los precios no pueden ser negativos."})
        if key in seen:
            raise ValidationError({"lines": "No repitas productos, servicios o planes en las líneas."})
        seen.add(key)
        entry.update({"quantity": quantity, "unit_price": price})
        normalized.append(entry)
    return normalized


def _subtotal_of(lines):
    return sum((
        (line["quantity"] * line["unit_price"]).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP,
        )
        for line in lines
    ), Decimal("0"))


def _validate_discount(discount, subtotal):
    discount = _decimal(discount or 0)
    if discount < 0:
        raise ValidationError({"discount": "El descuento no puede ser negativo."})
    if discount > subtotal:
        raise ValidationError({"discount": "El descuento no puede superar el subtotal."})
    return discount


def create_sale(*, company, branch, lines, customer=None, warehouse=None, discount=0,
                notes="", actor=None):
    _validate_branch(branch, company)
    if customer is not None:
        _ensure_company(customer, company, "customer")
        if not customer.active:
            raise ValidationError({"customer": "El cliente está inactivo."})
    normalized = _normalize_sale_lines(lines, company)
    if customer is None and any(line["kind"] == SaleLine.Kind.PACKAGE for line in normalized):
        raise ValidationError({"customer": "Selecciona el cliente que compra el plan."})
    has_products = any(line["kind"] == SaleLine.Kind.PRODUCT for line in normalized)
    if has_products:
        if warehouse is None:
            raise ValidationError({"warehouse": "Selecciona una bodega para vender productos."})
        _ensure_company(warehouse, company, "warehouse")
        if not warehouse.active:
            raise ValidationError({"warehouse": "La bodega está inactiva."})
    elif warehouse is not None:
        _ensure_company(warehouse, company, "warehouse")
        if not warehouse.active:
            raise ValidationError({"warehouse": "La bodega está inactiva."})

    discount = _validate_discount(discount, _subtotal_of(normalized))
    with transaction.atomic():
        sale = Sale.objects.create(
            company=company, branch=branch, customer=customer, warehouse=warehouse,
            discount=discount, notes=notes,
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
        )
        SaleLine.objects.bulk_create([
            SaleLine(company=company, sale=sale, **line) for line in normalized
        ])
        record_event(company=company, actor=actor, action="sale.created", instance=sale,
                     metadata={"lines": len(normalized), "total": str(sale.total)})
    return sale


def update_sale(*, sale, actor=None, **changes):
    with transaction.atomic():
        current = (Sale.objects.select_for_update(of=("self",))
                   .select_related("customer", "warehouse", "branch").get(pk=sale.pk))
        if current.status != Sale.Status.DRAFT:
            raise InvalidSaleState("Solo se puede editar una venta en borrador.")
        if "lines" in changes:
            raise ValidationError({"lines": "Anula la venta y crea una nueva para cambiar las líneas."})

        customer = changes.get("customer", current.customer)
        warehouse = changes.get("warehouse", current.warehouse)
        if customer is not None:
            _ensure_company(customer, current.company, "customer")
            if not customer.active:
                raise ValidationError({"customer": "El cliente está inactivo."})
        elif current.lines.filter(kind=SaleLine.Kind.PACKAGE).exists():
            raise ValidationError({"customer": "Selecciona el cliente que compra el plan."})
        if warehouse is not None:
            _ensure_company(warehouse, current.company, "warehouse")
            if not warehouse.active:
                raise ValidationError({"warehouse": "La bodega está inactiva."})
        if current.lines.filter(kind=SaleLine.Kind.PRODUCT).exists() and warehouse is None:
            raise ValidationError({"warehouse": "Selecciona una bodega para vender productos."})

        discount = _validate_discount(changes.get("discount", current.discount), current.subtotal)
        if current.subtotal - discount < current.paid_total:
            raise ValidationError({
                "discount": "El total no puede quedar por debajo de lo que el cliente ya pagó.",
            })
        current.customer = customer
        current.warehouse = warehouse
        current.discount = discount
        if "notes" in changes:
            current.notes = changes["notes"]
        current.save()
        record_event(company=current.company, actor=actor, action="sale.updated",
                     instance=current, metadata={"fields": sorted(changes)})
    return current


def _lock_open_session(session, company, branch):
    locked = (CashSession.objects.select_for_update(of=("self",))
              .select_related("branch").get(pk=session.pk))
    if locked.company_id != company.id:
        raise ValidationError({"cash_session": "La caja debe pertenecer a la empresa activa."})
    if locked.branch_id != branch.id:
        raise ValidationError({"cash_session": "La caja debe pertenecer a la sucursal de la venta."})
    if locked.status != CashSession.Status.OPEN:
        raise InvalidCashState("La caja está cerrada; no admite nuevos pagos en efectivo.")
    return locked


def _normalize_payments(payments, *, company, branch, total):
    normalized = []
    for raw in payments:
        method = raw.get("method")
        if method not in PaymentRecord.Method.values:
            raise ValidationError({"payments": "Método de pago inválido."})
        amount = _decimal(raw["amount"])
        if amount <= 0:
            raise ValidationError({"payments": "Los montos deben ser mayores que cero."})
        session = raw.get("cash_session")
        if method == PaymentRecord.Method.CASH:
            if session is None:
                raise ValidationError({"payments": "Un pago en efectivo requiere una caja abierta."})
            session = _lock_open_session(session, company, branch)
        elif session is not None:
            _ensure_company(session, company, "cash_session")
            if session.branch_id != branch.id:
                raise ValidationError({"payments": "La caja debe pertenecer a la sucursal de la venta."})
        normalized.append({
            "method": method, "amount": amount, "cash_session": session,
            "reference": raw.get("reference", ""),
        })

    paid = sum((payment["amount"] for payment in normalized), Decimal("0"))
    if paid != total:
        raise ValidationError({
            "payments": f"Los pagos suman {paid:.2f} y el total de la venta es {total:.2f}."
        })
    return normalized


def complete_sale(*, sale, payments, actor=None):
    with transaction.atomic():
        current = (Sale.objects.select_for_update(of=("self",))
                   .select_related("company", "branch", "warehouse", "customer").get(pk=sale.pk))
        if current.status == Sale.Status.COMPLETED:
            return current
        if current.status != Sale.Status.DRAFT:
            raise InvalidSaleState("Solo se puede completar una venta en borrador.")

        lines = list(current.lines.select_related("product", "variant", "package").order_by("product_id"))
        if not lines:
            raise SalesError("La venta no tiene líneas.")
        total = current.total
        if total < 0:
            raise SalesError("El total de la venta no puede ser negativo.")

        normalized_payments = _normalize_payments(
            payments, company=current.company, branch=current.branch, total=current.balance,
        )

        product_lines = [line for line in lines if line.kind == SaleLine.Kind.PRODUCT]
        if product_lines:
            if current.warehouse is None:
                raise ValidationError({"warehouse": "Selecciona una bodega para vender productos."})
            if not current.warehouse.active:
                raise InvalidSaleState("La bodega de la venta está inactiva.")
            for line in product_lines:
                if line.product.track_serials:
                    movements = record_consumption(
                        company=current.company, warehouse=current.warehouse,
                        product=line.product, variant=line.variant,
                        kind=InventoryMovement.Kind.SALE, quantity=line.quantity,
                        serials=line.serials or None,
                        serial_status=StockSerial.Status.SOLD,
                        reference_type="sale", reference_id=current.id,
                        note=f"Venta {current.number}", actor=actor,
                    )
                    StockSerial.objects.filter(
                        company=current.company, serial__in=line.serials or [],
                    ).update(sale_line=line, updated_at=timezone.now())
                    line.unit_cost = movements[0].unit_cost
                elif line.product.track_batches:
                    movements = record_consumption(
                        company=current.company, warehouse=current.warehouse,
                        product=line.product, variant=line.variant, batch=line.batch,
                        kind=InventoryMovement.Kind.SALE, quantity=line.quantity,
                        reference_type="sale", reference_id=current.id,
                        note=f"Venta {current.number}", actor=actor,
                    )
                    line.unit_cost = movements[0].unit_cost
                else:
                    movement = record_movement(
                        company=current.company, warehouse=current.warehouse,
                        product=line.product, variant=line.variant,
                        kind=InventoryMovement.Kind.SALE,
                        direction=InventoryMovement.Direction.OUT, quantity=line.quantity,
                        reference_type="sale", reference_id=current.id,
                        note=f"Venta {current.number}", actor=actor,
                    )
                    line.unit_cost = movement.unit_cost
                line.save(update_fields=["unit_cost", "updated_at"])

        for payment in normalized_payments:
            PaymentRecord.objects.create(
                company=current.company, sale=current,
                cash_session=payment["cash_session"], method=payment["method"],
                amount=payment["amount"], reference=payment["reference"],
                created_by=actor if getattr(actor, "is_authenticated", False) else None,
            )

        current.status = Sale.Status.COMPLETED
        current.completed_at = timezone.now()
        current.save(update_fields=["status", "completed_at", "updated_at"])
        issue_customer_packages(sale=current, lines=lines)
        record_event(company=current.company, actor=actor, action="sale.completed",
                     instance=current, metadata={
                         "total": str(total),
                         "payments": len(normalized_payments),
                         "lines": len(lines),
                     })
    return current


def _ensure_refundable(payment, message):
    """Cash of a closed drawer was already counted, so it cannot be taken back from it."""
    if payment.method != PaymentRecord.Method.CASH or payment.cash_session_id is None:
        return
    session = CashSession.objects.select_for_update().get(pk=payment.cash_session_id)
    if session.status == CashSession.Status.CLOSED:
        raise InvalidCashState(message)


def _refund(payment):
    payment.status = PaymentRecord.Status.REFUNDED
    payment.refunded_at = timezone.now()
    payment.save(update_fields=["status", "refunded_at", "updated_at"])


def cancel_sale(*, sale, actor=None, reason=""):
    with transaction.atomic():
        current = (Sale.objects.select_for_update(of=("self",))
                   .select_related("company", "branch", "warehouse").get(pk=sale.pk))
        if current.status == Sale.Status.CANCELED:
            return current

        # A draft can also hold money: the deposit of a booking.
        payments = list(current.payments.select_related("cash_session").filter(
            status=PaymentRecord.Status.COMPLETED,
        ))
        for payment in payments:
            _ensure_refundable(
                payment, "No se puede anular una venta con efectivo de una caja ya cerrada.",
            )
        if current.status == Sale.Status.COMPLETED:
            revoke_customer_packages(sale=current)
            salidas = list(InventoryMovement.objects.select_for_update(of=("self",)).filter(
                company=current.company, kind=InventoryMovement.Kind.SALE,
                reference_type="sale", reference_id=str(current.id),
            ).select_related("batch", "serial", "product", "variant"))
            if salidas and current.warehouse is None:
                raise SalesError("La venta no tiene bodega para restaurar el stock.")
            for movement in salidas:
                serial = movement.serial
                if serial is not None:
                    serial.status = StockSerial.Status.IN_STOCK
                    serial.sale_line = None
                    serial.save(update_fields=["status", "sale_line", "updated_at"])
                record_movement(
                    company=current.company, warehouse=current.warehouse,
                    product=movement.product, variant=movement.variant,
                    batch=movement.batch, serial=serial,
                    kind=InventoryMovement.Kind.SALE_CANCEL,
                    direction=InventoryMovement.Direction.IN, quantity=movement.quantity,
                    unit_cost=movement.unit_cost, reference_type="sale",
                    reference_id=current.id, note=f"Anulación {current.number}", actor=actor,
                )
        for payment in payments:
            _refund(payment)

        current.status = Sale.Status.CANCELED
        current.canceled_at = timezone.now()
        current.canceled_reason = reason[:240]
        current.save(update_fields=["status", "canceled_at", "canceled_reason", "updated_at"])
        record_event(company=current.company, actor=actor, action="sale.canceled",
                     instance=current, metadata={"reason": reason})
    return current


def return_sale_items(*, sale, lines, reason, actor=None):
    """Restock product lines from a completed sale, preserving the source document."""
    reason = str(reason or "").strip()
    if not reason:
        raise ValidationError({"reason": "Indica el motivo de la devolución."})
    if not lines:
        raise ValidationError({"lines": "Agrega al menos un producto devuelto."})
    with transaction.atomic():
        current = Sale.objects.select_for_update(of=("self",)).select_related("company", "warehouse").get(pk=sale.pk)
        if current.status != Sale.Status.COMPLETED or current.warehouse_id is None:
            raise InvalidSaleState("Solo se pueden devolver productos de ventas completadas con bodega.")
        normalized, seen = [], set()
        for raw in lines:
            line = SaleLine.objects.select_for_update(of=("self",)).select_related(
                "product", "variant", "batch",
            ).get(pk=raw["sale_line"].pk)
            if line.sale_id != current.id or line.kind != SaleLine.Kind.PRODUCT:
                raise ValidationError({"lines": "Cada línea debe ser un producto de esta venta."})
            if line.id in seen:
                raise ValidationError({"lines": "No repitas líneas de venta."})
            seen.add(line.id)
            quantity = _decimal(raw["quantity"])
            already = CustomerReturnLine.objects.filter(
                company=current.company, sale_line=line,
            ).aggregate(total=Sum("quantity"))["total"] or Decimal("0")
            if quantity <= 0 or already + quantity > line.quantity:
                raise ValidationError({"quantity": f"La cantidad supera lo pendiente de devolver: {line.description}."})
            batch = raw.get("batch") or (line.batch if line.product.track_batches else None)
            if line.product.track_batches:
                if batch is None or batch.company_id != current.company_id:
                    raise ValidationError({"batch": f"Selecciona un lote válido para {line.description}."})
                if batch.product_id != line.product_id or batch.warehouse_id != current.warehouse_id:
                    raise ValidationError({"batch": "El lote no pertenece al producto/bodega de la venta."})
                sold = InventoryMovement.objects.filter(
                    company=current.company, reference_type="sale", reference_id=str(current.id),
                    product=line.product, variant=line.variant, batch=batch,
                    direction=InventoryMovement.Direction.OUT,
                ).aggregate(total=Sum("quantity"))["total"] or Decimal("0")
                prior = CustomerReturnLine.objects.filter(
                    company=current.company, sale_line=line, batch=batch,
                ).aggregate(total=Sum("quantity"))["total"] or Decimal("0")
                if prior + quantity > sold:
                    raise ValidationError({"quantity": "La cantidad supera lo vendido de ese lote."})
            elif batch is not None:
                raise ValidationError({"batch": "Este producto no tiene seguimiento por lote."})
            serials = [str(item).strip() for item in raw.get("serials", []) if str(item).strip()]
            if line.product.track_serials:
                if quantity != int(quantity) or len(serials) != int(quantity):
                    raise ValidationError({"serials": "Indica una serie por unidad devuelta."})
                if len(serials) != len(set(serials)) or any(item not in line.serials for item in serials):
                    raise ValidationError({"serials": "Las series deben pertenecer a esta línea y no repetirse."})
                found = StockSerial.objects.select_for_update().filter(
                    company=current.company, serial__in=serials, sale_line=line,
                    status=StockSerial.Status.SOLD, warehouse=current.warehouse,
                ).count()
                if found != len(serials):
                    raise ValidationError({"serials": "Una serie ya fue devuelta o no está en esta bodega."})
            elif serials:
                raise ValidationError({"serials": "El producto no usa números de serie."})
            normalized.append((line, quantity, batch, serials))

        document = CustomerReturn.objects.create(
            company=current.company, sale=current, reason=reason[:240], created_by=actor,
        )
        movement_ids = []
        for line, quantity, batch, serials in normalized:
            CustomerReturnLine.objects.create(
                company=current.company, customer_return=document, sale_line=line,
                batch=batch, quantity=quantity, serials=serials,
            )
            if serials:
                serial_rows = StockSerial.objects.select_for_update().filter(
                    company=current.company, serial__in=serials, sale_line=line,
                )
                for serial in serial_rows:
                    movement = record_movement(
                        company=current.company, warehouse=current.warehouse, product=line.product,
                        variant=line.variant, serial=serial, kind=InventoryMovement.Kind.CUSTOMER_RETURN,
                        direction=InventoryMovement.Direction.IN, quantity=1, unit_cost=line.unit_cost,
                        reference_type="customer_return", reference_id=document.id,
                        note=reason, actor=actor,
                    )
                    serial.status = StockSerial.Status.IN_STOCK
                    serial.save(update_fields=["status", "updated_at"])
                    movement_ids.append(str(movement.id))
            else:
                movement = record_movement(
                    company=current.company, warehouse=current.warehouse, product=line.product,
                    variant=line.variant, batch=batch, kind=InventoryMovement.Kind.CUSTOMER_RETURN,
                    direction=InventoryMovement.Direction.IN, quantity=quantity,
                    unit_cost=line.unit_cost, reference_type="customer_return",
                    reference_id=document.id, note=reason, actor=actor,
                )
                movement_ids.append(str(movement.id))
        record_event(company=current.company, actor=actor, action="inventory.customer_return",
                     instance=document, metadata={"sale_id": str(current.id), "reason": reason,
                                                  "movement_ids": movement_ids})
    return document


def open_cash_session(*, company, branch, opening_amount, notes="", actor=None):
    _validate_branch(branch, company)
    opening_amount = _decimal(opening_amount)
    if opening_amount < 0:
        raise ValidationError({"opening_amount": "El monto inicial no puede ser negativo."})
    try:
        with transaction.atomic():
            cash_session = CashSession.objects.create(
                company=company, branch=branch, opening_amount=opening_amount, notes=notes,
                opened_by=actor if getattr(actor, "is_authenticated", False) else None,
            )
            record_event(company=company, actor=actor, action="cash_session.opened",
                         instance=cash_session, metadata={"opening_amount": str(opening_amount)})
    except IntegrityError as error:
        raise InvalidCashState("Ya existe una caja abierta para esta sucursal.") from error
    return cash_session


def close_cash_session(*, cash_session, closing_amount, closing_notes="", actor=None):
    with transaction.atomic():
        current = (CashSession.objects.select_for_update(of=("self",))
                   .select_related("company", "branch").get(pk=cash_session.pk))
        if current.status == CashSession.Status.CLOSED:
            return current
        closing_amount = _decimal(closing_amount)
        if closing_amount < 0:
            raise ValidationError({"closing_amount": "El monto contado no puede ser negativo."})

        expected = current.expected_cash
        current.closing_amount = closing_amount
        current.expected_amount = expected
        current.difference = closing_amount - expected
        current.closing_notes = closing_notes
        current.status = CashSession.Status.CLOSED
        current.closed_at = timezone.now()
        current.closed_by = actor if getattr(actor, "is_authenticated", False) else None
        current.save(update_fields=[
            "closing_amount", "expected_amount", "difference", "closing_notes",
            "status", "closed_at", "closed_by", "updated_at",
        ])
        record_event(company=current.company, actor=actor, action="cash_session.closed",
                     instance=current, metadata={
                         "expected": str(expected), "counted": str(closing_amount),
                         "difference": str(current.difference),
                     })
    return current


def create_expense(*, company, branch, category, amount, method, cash_session=None,
                   description="", reference="", incurred_at=None, actor=None):
    _validate_branch(branch, company)
    amount = _decimal(amount)
    if amount <= 0:
        raise ValidationError({"amount": "El monto debe ser mayor que cero."})
    if method not in Expense.Method.values:
        raise ValidationError({"method": "Método de pago inválido."})

    with transaction.atomic():
        if method == Expense.Method.CASH:
            if cash_session is None:
                raise ValidationError({"cash_session": "Un gasto en efectivo requiere una caja abierta."})
            cash_session = _lock_open_session(cash_session, company, branch)
        elif cash_session is not None:
            _ensure_company(cash_session, company, "cash_session")
            if cash_session.branch_id != branch.id:
                raise ValidationError({"cash_session": "La caja debe pertenecer a la sucursal del gasto."})

        expense = Expense.objects.create(
            company=company, branch=branch, cash_session=cash_session, category=category,
            description=description, amount=amount, method=method, reference=reference,
            incurred_at=incurred_at or timezone.now(),
            created_by=actor if getattr(actor, "is_authenticated", False) else None,
        )
        record_event(company=company, actor=actor, action="expense.created", instance=expense,
                     metadata={"amount": str(amount), "method": method})
    return expense


def cancel_expense(*, expense, actor=None, reason=""):
    with transaction.atomic():
        current = (Expense.objects.select_for_update(of=("self",))
                   .select_related("company").get(pk=expense.pk))
        if current.cash_session_id is not None:
            # Keeps the session from closing while its expense is being canceled.
            current.cash_session = CashSession.objects.select_for_update().get(
                pk=current.cash_session_id,
            )
        if current.status == Expense.Status.CANCELED:
            return current
        if (current.method == Expense.Method.CASH and current.cash_session is not None
                and current.cash_session.status == CashSession.Status.CLOSED):
            raise InvalidCashState(
                "No se puede anular un gasto en efectivo de una caja ya cerrada."
            )
        current.status = Expense.Status.CANCELED
        current.canceled_at = timezone.now()
        current.canceled_reason = reason[:240]
        current.save(update_fields=["status", "canceled_at", "canceled_reason", "updated_at"])
        record_event(company=current.company, actor=actor, action="expense.canceled",
                     instance=current, metadata={"reason": reason})
    return current


def _open_drawer(company, branch):
    session = CashSession.objects.filter(
        company=company, branch=branch, status=CashSession.Status.OPEN,
    ).first()
    if session is None:
        raise InvalidCashState(
            "No hay una caja abierta en la sucursal. Abre la caja o usa otro medio de pago."
        )
    return session


def sell_package(*, company, branch, customer, package, method, reference="", actor=None):
    """Sell one plan to a customer: creates the sale, charges it and issues the sessions."""
    with transaction.atomic():
        sale = create_sale(
            company=company, branch=branch, customer=customer, actor=actor,
            lines=[{"package": package, "quantity": 1}],
        )
        payments = []
        if sale.total > 0:
            payment = {"method": method, "amount": sale.total, "reference": reference}
            if method == PaymentRecord.Method.CASH:
                payment["cash_session"] = _open_drawer(company, branch)
            payments.append(payment)
        sale = complete_sale(sale=sale, payments=payments, actor=actor)
        return CustomerPackage.objects.get(sale_line__sale=sale)


def cancel_customer_package(*, customer_package, actor=None, reason=""):
    """Undo the purchase of a plan by canceling its sale, which refunds the payment."""
    sale = customer_package.sale_line.sale
    if sale.lines.count() > 1:
        raise SalesError(
            f"La venta {sale.number} incluye otros productos o servicios; anula la venta completa."
        )
    cancel_sale(sale=sale, actor=actor, reason=reason)
    customer_package.refresh_from_db()
    return customer_package
