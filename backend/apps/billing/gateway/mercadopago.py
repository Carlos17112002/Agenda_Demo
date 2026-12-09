import json
from datetime import datetime
from decimal import Decimal
from urllib import error, parse, request

from django.conf import settings
from django.utils import timezone

from .base import (
    BillingGateway, CheckoutSession, GatewayError, RemotePayment, RemotePreapproval,
)

STATUS_MAP = {
    "authorized": "authorized",
    "paused": "paused",
    "cancelled": "cancelled",
    "canceled": "cancelled",
    "pending": "pending",
}
PAYMENT_STATUS_MAP = {
    "processed": "approved",
    "approved": "approved",
    "rejected": "rejected",
    "cancelled": "rejected",
}


def _parse_datetime(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


class MercadoPagoGateway(BillingGateway):
    base_url = "https://api.mercadopago.com"

    def __init__(self, access_token=None, mode=None):
        self.access_token = access_token or settings.MERCADOPAGO_ACCESS_TOKEN
        self.mode = (mode or settings.MERCADOPAGO_MODE or "sandbox").lower()
        self.timeout = 20

    def _request(self, method, path, *, params=None, payload=None):
        if not self.access_token:
            raise GatewayError("Mercado Pago no está configurado.")
        url = f"{self.base_url}{path}"
        if params:
            url = f"{url}?{parse.urlencode(params)}"
        body = json.dumps(payload).encode() if payload is not None else None
        req = request.Request(
            url,
            data=body,
            method=method,
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
            },
        )
        try:
            with request.urlopen(req, timeout=self.timeout) as response:
                return json.loads(response.read().decode() or "{}")
        except error.HTTPError as exc:
            raise GatewayError(f"Mercado Pago respondió {exc.code}.") from exc
        except (error.URLError, TimeoutError, ValueError) as exc:
            raise GatewayError("No se pudo contactar a Mercado Pago.") from exc

    def create_preapproval(self, *, company, plan, start_at, back_url,
                           payer_email="", transaction_amount=None):
        frequency_type = "months"
        frequency = 12 if plan.billing_period == "yearly" else 1
        amount = transaction_amount if transaction_amount is not None else plan.price
        amount = int(amount) if plan.currency == "CLP" else float(amount)
        payload = {
            "reason": f"AGENDA · {plan.name}",
            "external_reference": str(company.id),
            "payer_email": payer_email or None,
            "back_url": back_url,
            "status": "pending",
            "auto_recurring": {
                "frequency": frequency,
                "frequency_type": frequency_type,
                "transaction_amount": amount,
                "currency_id": plan.currency,
                "start_date": start_at.isoformat(),
            },
        }
        data = self._request("POST", "/preapproval", payload=payload)
        reference = str(data.get("id", ""))
        if not reference:
            raise GatewayError("Mercado Pago no devolvió el identificador.")
        checkout_url = data.get("sandbox_init_point") if self.mode == "sandbox" else data.get("init_point")
        return CheckoutSession(
            reference=reference,
            checkout_url=checkout_url or data.get("init_point", ""),
        )

    def get_preapproval(self, reference):
        data = self._request("GET", f"/preapproval/{reference}")
        return RemotePreapproval(
            reference=str(data.get("id", reference)),
            status=STATUS_MAP.get(data.get("status", ""), "pending"),
            checkout_url=data.get("init_point", ""),
            next_payment_at=_parse_datetime(data.get("next_payment_date")),
            payer_email=data.get("payer_email", "") or "",
            card_brand=data.get("payment_method_id", "") or "",
            card_last4=data.get("card", {}).get("last_four_digits", "") if isinstance(data.get("card"), dict) else "",
            raw=data,
        )

    def cancel_preapproval(self, reference):
        self._request("PUT", f"/preapproval/{reference}", payload={"status": "cancelled"})

    def update_preapproval_amount(self, reference, amount):
        value = Decimal(str(amount))
        amount = int(value) if value == value.to_integral_value() else float(value)
        self._request(
            "PUT", f"/preapproval/{reference}",
            payload={"auto_recurring": {"transaction_amount": amount}},
        )

    def create_addon_checkout(
        self, *, company, checkout, addon, back_url, notification_url,
        payer_email="",
    ):
        amount = Decimal(checkout.prorated_amount)
        amount = int(amount) if amount == amount.to_integral_value() else float(amount)
        payload = {
            "items": [{
                "id": addon.code,
                "title": addon.name,
                "description": f"Prorrateo de {checkout.quantity} cupo(s)",
                "quantity": 1,
                "currency_id": checkout.currency,
                "unit_price": amount,
            }],
            "external_reference": str(checkout.id),
            "payer": {"email": payer_email} if payer_email else None,
            "back_urls": {
                "success": f"{back_url}&resultado=aprobado",
                "failure": f"{back_url}&resultado=rechazado",
                "pending": f"{back_url}&resultado=pendiente",
            },
            "auto_return": "approved",
            "notification_url": notification_url,
            "statement_descriptor": "AGENDA",
        }
        data = self._request("POST", "/checkout/preferences", payload=payload)
        reference = str(data.get("id", ""))
        if not reference:
            raise GatewayError("Mercado Pago no devolvió el identificador del checkout.")
        checkout_url = (
            data.get("sandbox_init_point") if self.mode == "sandbox"
            else data.get("init_point")
        )
        return CheckoutSession(
            reference=reference,
            checkout_url=checkout_url or data.get("init_point", ""),
        )

    def get_payment(self, payment_id):
        data = self._request("GET", f"/v1/payments/{payment_id}")
        status_map = {
            "approved": "approved",
            "pending": "pending",
            "in_process": "pending",
            "rejected": "rejected",
            "cancelled": "rejected",
        }
        payment_status = status_map.get(data.get("status", ""))
        if payment_status is None:
            return None
        return RemotePayment(
            reference=str(data.get("id", payment_id)),
            preapproval_reference=str(data.get("preapproval_id", "") or ""),
            status=payment_status,
            amount=Decimal(str(data.get("transaction_amount", "0"))),
            paid_at=_parse_datetime(data.get("date_approved") or data.get("date_created"))
            or timezone.now(),
            external_reference=str(data.get("external_reference", "") or ""),
            currency=str(data.get("currency_id", "") or ""),
        )

    def _map_payment(self, item):
        status = PAYMENT_STATUS_MAP.get(item.get("status", ""))
        if status is None:
            return None
        paid_at = _parse_datetime(item.get("debit_date") or item.get("date_created"))
        return RemotePayment(
            reference=str(item.get("id", "")),
            preapproval_reference=str(item.get("preapproval_id", "")),
            status=status,
            amount=Decimal(str(item.get("transaction_amount", "0"))),
            paid_at=paid_at or timezone.now(),
        )

    def list_payments(self, reference):
        data = self._request(
            "GET", "/authorized_payments/search", params={"preapproval_id": reference},
        )
        payments = (self._map_payment(item) for item in data.get("results", []))
        return [payment for payment in payments if payment is not None]

    def get_authorized_payment(self, payment_id):
        data = self._request("GET", f"/authorized_payments/{payment_id}")
        return self._map_payment(data)
