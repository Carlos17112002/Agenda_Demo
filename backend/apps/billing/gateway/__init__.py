from .base import (
    BillingGateway, CheckoutSession, GatewayError, RemotePayment, RemotePreapproval,
)
from .fake import (
    FakeGateway, fake_add_payment, fake_addon_payment, fake_authorize, fake_authorize_addon,
    fake_cancel, fake_pause,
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
    "RemotePayment", "RemotePreapproval", "fake_add_payment", "fake_addon_payment",
    "fake_authorize", "fake_authorize_addon", "fake_cancel", "fake_pause",
    "fake_preapproval_amount", "get_gateway", "reset_fake_state",
]
