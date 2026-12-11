import logging

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def _owner_email(company):
    membership = (company.memberships.filter(role="owner", active=True)
                  .select_related("user").first())
    return membership.user.email if membership else ""


def _send(company, subject, lines):
    if settings.EMAIL_DELIVERY_DISABLED:
        logger.warning("Correo de facturación omitido: envío deshabilitado.")
        return False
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
