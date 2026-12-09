from decimal import Decimal
from uuid import uuid4

from django.conf import settings
from django.utils import timezone

from .base import (
    BillingGateway, CheckoutSession, GatewayError, RemotePayment, RemotePreapproval,
)

_PREAPPROVALS: dict[str, dict] = {}
_PAYMENTS: dict[str, RemotePayment] = {}
_ADDON_CHECKOUTS: dict[str, dict] = {}
_ONE_TIME_PAYMENTS: dict[str, RemotePayment] = {}


def reset_fake_state():
    _PREAPPROVALS.clear()
    _PAYMENTS.clear()
    _ADDON_CHECKOUTS.clear()
    _ONE_TIME_PAYMENTS.clear()


class FakeGateway(BillingGateway):
    def create_preapproval(self, *, company, plan, start_at, back_url,
                           payer_email="", transaction_amount=None):
        reference = f"fake-{uuid4().hex[:12]}"
        session = CheckoutSession(
            reference=reference,
            checkout_url=f"{settings.BILLING_FAKE_BASE_URL}/api/v1/billing/fake/checkout/{reference}/",
        )
        _PREAPPROVALS[reference] = {
            "status": "pending",
            "start_at": start_at,
            "back_url": back_url,
            "payer_email": payer_email,
            "company_id": str(company.id),
            "plan_code": plan.code,
            "amount": Decimal(transaction_amount if transaction_amount is not None else plan.price),
        }
        return session

    def get_preapproval(self, reference):
        data = _PREAPPROVALS.get(reference)
        if data is None:
            raise GatewayError("Preaprobación inexistente.")
        return RemotePreapproval(
            reference=reference,
            status=data["status"],
            next_payment_at=data["start_at"],
            payer_email=data["payer_email"],
            card_brand=data.get("card_brand", ""),
            card_last4=data.get("card_last4", ""),
            raw={"status": data["status"]},
        )

    def cancel_preapproval(self, reference):
        data = _PREAPPROVALS.get(reference)
        if data is None:
            raise GatewayError("Preaprobación inexistente.")
        data["status"] = "cancelled"

    def update_preapproval_amount(self, reference, amount):
        data = _PREAPPROVALS.get(reference)
        if data is None:
            raise GatewayError("Preaprobación inexistente.")
        data["amount"] = Decimal(amount)

    def create_addon_checkout(
        self, *, company, checkout, addon, back_url, notification_url,
        payer_email="",
    ):
        reference = f"fake-addon-{uuid4().hex[:12]}"
        _ADDON_CHECKOUTS[reference] = {
            "checkout_id": str(checkout.id),
            "back_url": back_url,
            "amount": Decimal(checkout.prorated_amount),
            "currency": checkout.currency,
            "addon": addon.code,
            "payer_email": payer_email,
        }
        return CheckoutSession(
            reference=reference,
            checkout_url=(
                f"{settings.BILLING_FAKE_BASE_URL}"
                f"/api/v1/billing/fake/addon-checkout/{reference}/"
            ),
        )

    def get_payment(self, payment_id):
        return _ONE_TIME_PAYMENTS.get(payment_id)

    def list_payments(self, reference):
        return [p for p in _PAYMENTS.values() if p.preapproval_reference == reference]

    def get_authorized_payment(self, payment_id):
        return _PAYMENTS.get(payment_id)


def fake_authorize(reference, *, card_brand="visa", card_last4="4242"):
    data = _PREAPPROVALS.get(reference)
    if data is None:
        return None
    data["status"] = "authorized"
    data["card_brand"] = card_brand
    data["card_last4"] = card_last4
    return data["back_url"]


def fake_pause(reference):
    data = _PREAPPROVALS.get(reference)
    if data:
        data["status"] = "paused"


def fake_cancel(reference):
    data = _PREAPPROVALS.get(reference)
    if data:
        data["status"] = "cancelled"


def fake_preapproval_amount(reference):
    data = _PREAPPROVALS.get(reference)
    return data["amount"] if data else None


def fake_add_payment(reference, *, amount, status="approved",
                     payment_reference=None, paid_at=None):
    data = _PREAPPROVALS.get(reference)
    if data is None:
        raise GatewayError("Preaprobación inexistente.")
    payment_id = payment_reference or f"fake-pay-{uuid4().hex[:12]}"
    payment = RemotePayment(
        reference=payment_id,
        preapproval_reference=reference,
        status=status,
        amount=Decimal(amount),
        paid_at=paid_at or timezone.now(),
    )
    _PAYMENTS[payment_id] = payment
    return payment


def fake_addon_payment(reference, *, status="approved", payment_reference=None):
    data = _ADDON_CHECKOUTS.get(reference)
    if data is None:
        raise GatewayError("Checkout de complemento inexistente.")
    payment_id = payment_reference or f"fake-addon-pay-{uuid4().hex[:12]}"
    payment = RemotePayment(
        reference=payment_id,
        preapproval_reference="",
        status=status,
        amount=data["amount"],
        paid_at=timezone.now(),
        external_reference=data["checkout_id"],
        currency=data["currency"],
    )
    _ONE_TIME_PAYMENTS[payment_id] = payment
    return payment


def fake_authorize_addon(reference):
    data = _ADDON_CHECKOUTS.get(reference)
    if data is None:
        return None
    return data["back_url"], fake_addon_payment(reference)
