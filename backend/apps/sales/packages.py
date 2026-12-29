"""Balance of prepaid session plans: issued by a sale, spent by bookings."""

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .errors import PackageUnavailable, SalesError
from .models import CustomerPackage, SaleLine


def issue_customer_packages(*, sale, lines):
    """Create the balance of every plan in a sale that is being completed."""
    package_lines = [line for line in lines if line.kind == SaleLine.Kind.PACKAGE]
    if not package_lines:
        return []
    if sale.customer_id is None:
        raise ValidationError({"customer": "Selecciona el cliente que compra el plan."})
    today = timezone.localdate(timezone=ZoneInfo(sale.branch.timezone))
    subtotal = sum((line.line_total for line in lines), Decimal("0"))
    issued = []
    for line in package_lines:
        package = line.package
        paid = line.line_total
        if subtotal:
            paid -= sale.discount * line.line_total / subtotal
        customer_package = CustomerPackage.objects.create(
            company=sale.company, customer=sale.customer, package=package, branch=sale.branch,
            sale_line=line, name=line.description, session_count=package.session_count,
            session_value=(paid / package.session_count).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP,
            ),
            expires_on=(today + timedelta(days=package.validity_days)
                        if package.validity_days else None),
        )
        customer_package.services.set(package.services.all())
        issued.append(customer_package)
    return issued


def revoke_customer_packages(*, sale):
    """Void the plans of a sale that is being canceled, unless they were already used."""
    packages = CustomerPackage.objects.select_for_update().filter(
        company=sale.company, sale_line__sale=sale, status=CustomerPackage.Status.ACTIVE,
    )
    for customer_package in packages:
        used = customer_package.sessions_used
        if used:
            raise SalesError(
                f"El plan «{customer_package.name}» tiene {used} "
                f"{'cita asociada' if used == 1 else 'citas asociadas'}. "
                "Cancélalas o devuelve sus sesiones antes de anular."
            )
        customer_package.status = CustomerPackage.Status.CANCELED
        customer_package.save(update_fields=["status", "updated_at"])


def ensure_not_expired(customer_package, day):
    if customer_package.expires_on is not None and day > customer_package.expires_on:
        raise PackageUnavailable(
            f"El plan «{customer_package.name}» vence el "
            f"{customer_package.expires_on:%d/%m/%Y}; la cita queda fuera de plazo."
        )


def reserve_package_session(*, customer_package, company, customer, service, day):
    """Lock a plan and check that it can cover one more booking on that local day.

    Must run inside the transaction that links the booking, after the worker and resource
    locks, so two bookings cannot take the last session.
    """
    current = CustomerPackage.objects.select_for_update().get(pk=customer_package.pk)
    if current.company_id != company.id or current.customer_id != customer.id:
        raise ValidationError({"customer_package": "El plan no pertenece a este cliente."})
    if current.status != CustomerPackage.Status.ACTIVE:
        raise PackageUnavailable("El plan está anulado.")
    if not current.services.filter(pk=service.pk).exists():
        raise PackageUnavailable(f"El plan «{current.name}» no incluye este servicio.")
    ensure_not_expired(current, day)
    if current.sessions_remaining <= 0:
        raise PackageUnavailable(f"El plan «{current.name}» no tiene sesiones disponibles.")
    return current
