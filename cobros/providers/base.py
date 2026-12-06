from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass
class ChargeResult:
    provider_name: str
    provider_tx_id: str
    payment_url: str
    status: str
    simulator_mode: bool = False


@dataclass
class ChargeStatusResult:
    provider_tx_id: str
    order: str
    status: str  # success | pending | failed | rejected | refunded
    amount_clp: int | None = None
    payment_method: str | None = None
    raw_sanitized: dict | None = None


class PaymentProviderError(Exception):
    pass


class PaymentProvider(ABC):
    """Interfaz intercambiable de proveedor de pago (Payku hoy, futuro Pix Chile)."""

    name: str = "generic"

    @abstractmethod
    def crear_cobro(
        self,
        *,
        order: str,
        order_ext: str,
        email: str,
        subject: str,
        amount_clp: int,
        urlreturn: str,
        urlnotify: str,
        vence_en: datetime | None = None,
        payment_method: int | None = None,
        marketplace_token: str | None = None,
    ) -> ChargeResult:
        raise NotImplementedError

    @abstractmethod
    def consultar_estado(self, provider_tx_id: str) -> ChargeStatusResult:
        raise NotImplementedError

    @abstractmethod
    def reembolsar(self, provider_tx_id: str, amount_clp: int) -> dict:
        raise NotImplementedError
