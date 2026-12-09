from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal


class GatewayError(Exception):
    """La pasarela no está disponible o rechazó la operación."""


@dataclass
class CheckoutSession:
    reference: str
    checkout_url: str


@dataclass
class RemotePreapproval:
    reference: str
    status: str
    checkout_url: str = ""
    next_payment_at: datetime | None = None
    payer_email: str = ""
    card_brand: str = ""
    card_last4: str = ""
    raw: dict = field(default_factory=dict)


@dataclass
class RemotePayment:
    reference: str
    preapproval_reference: str
    status: str
    amount: Decimal
    paid_at: datetime
    external_reference: str = ""
    currency: str = "CLP"


class BillingGateway(ABC):
    @abstractmethod
    def create_preapproval(self, *, company, plan, start_at, back_url,
                           payer_email="", transaction_amount=None) -> CheckoutSession:
        raise NotImplementedError

    @abstractmethod
    def get_preapproval(self, reference) -> RemotePreapproval:
        raise NotImplementedError

    @abstractmethod
    def cancel_preapproval(self, reference) -> None:
        raise NotImplementedError

    @abstractmethod
    def update_preapproval_amount(self, reference, amount) -> None:
        raise NotImplementedError

    @abstractmethod
    def create_addon_checkout(
        self, *, company, checkout, addon, back_url, notification_url,
        payer_email="",
    ) -> CheckoutSession:
        raise NotImplementedError

    @abstractmethod
    def get_payment(self, payment_id) -> RemotePayment | None:
        raise NotImplementedError

    @abstractmethod
    def list_payments(self, reference) -> list[RemotePayment]:
        raise NotImplementedError

    @abstractmethod
    def get_authorized_payment(self, payment_id) -> RemotePayment | None:
        raise NotImplementedError
