import hashlib
import hmac
import urllib.parse
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from app.core.config import Settings, get_settings
from app.providers.base import ChargeResult, ChargeStatusResult, PaymentProvider, PaymentProviderError


SANTIAGO_TZ = ZoneInfo("America/Santiago")

# Campos bancarios del pagador que NUNCA persistimos (regla del documento v2)
FORBIDDEN_PAYER_KEYS = {
    "rut",
    "payer_rut",
    "bank",
    "bank_name",
    "account",
    "account_number",
    "account_type",
    "card_number",
}

# Memoria local SOLO para el simulador de desarrollo cuando aún no hay PAYKU_PUBLIC_TOKEN
_SIMULATOR_TXS: dict[str, dict] = {}


def sanitize_provider_payload(payload: dict) -> dict:
    """Elimina recursivamente datos bancarios o sensibles del pagador antes de guardar auditoría."""
    clean: dict = {}
    for k, v in payload.items():
        if k.lower() in FORBIDDEN_PAYER_KEYS:
            continue
        if isinstance(v, dict):
            clean[k] = sanitize_provider_payload(v)
        elif isinstance(v, list):
            clean[k] = [sanitize_provider_payload(i) if isinstance(i, dict) else i for i in v]
        else:
            clean[k] = v
    return clean


class PaykuAdapter(PaymentProvider):
    """Implementación oficial de PaymentProvider para Payku Sandbox (des.payku.cl/api)."""

    name = "payku"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def is_simulator(self) -> bool:
        return (not self.settings.payku_public_token) and self.settings.payku_allow_sandbox_simulator

    def _headers(self, sign: str | None = None) -> dict[str, str]:
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Authorization": f"Bearer {self.settings.payku_public_token}",
            "Content-Type": "application/json",
        }
        if sign:
            headers["Sign"] = sign
        return headers

    def compute_sign(self, request_path: str, payload: dict) -> str:
        """Firma HMAC-SHA256 con PAYKU_PRIVATE_TOKEN (exigida en anulaciones, suscripciones y Mall)."""
        if not self.settings.payku_private_token:
            raise PaymentProviderError("Falta PAYKU_PRIVATE_TOKEN para firmar esta operación.")
        sorted_items = sorted((k, str(v)) for k, v in payload.items() if v is not None)
        concat = urllib.parse.quote(request_path, safe="") + "&" + urllib.parse.urlencode(sorted_items)
        return hmac.new(
            self.settings.payku_private_token.encode("utf-8"),
            concat.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    async def crear_cobro(
        self,
        *,
        order: str,
        order_ext: str,
        email: str,
        subject: str,
        amount_clp: int,
        urlreturn: str,
        urlnotify: str,
        expires_at: datetime | None = None,
        payment_method: int | None = None,
        marketplace_token: str | None = None,
    ) -> ChargeResult:
        if amount_clp <= 0 or not isinstance(amount_clp, int):
            raise PaymentProviderError("El monto debe ser un entero positivo en CLP.")

        if self.is_simulator:
            tx_id = f"sim_{uuid.uuid4().hex[:14]}"
            _SIMULATOR_TXS[tx_id] = {
                "id": tx_id,
                "order": order,
                "amount": amount_clp,
                "status": "pending",
                "payment_method": "Payku Simulator",
            }
            sim_url = f"{self.settings.public_frontend_url.rstrip('/')}/sim/payku/{tx_id}?order={order}&amount={amount_clp}"
            return ChargeResult(
                provider_name=self.name,
                provider_tx_id=tx_id,
                payment_url=sim_url,
                status="pending",
                simulator_mode=True,
            )

        if not self.settings.payku_public_token:
            raise PaymentProviderError("Falta configurar PAYKU_PUBLIC_TOKEN en .env.")

        body: dict = {
            "email": email,
            "order": order,
            "subject": subject[:180],
            "amount": amount_clp,
            "currency": "CLP",
            "payment": payment_method or self.settings.payku_default_payment,
            "urlreturn": urlreturn,
            "urlnotify": urlnotify,
            "additional_parameters": {"order_ext": order_ext},
        }
        if expires_at is not None:
            local_exp = expires_at.astimezone(SANTIAGO_TZ)
            body["expired"] = local_exp.strftime("%Y-%m-%d %H:%M:%S")
        if marketplace_token and self.settings.payku_mode == "marketplace":
            body["marketplace"] = marketplace_token

        url = f"{self.settings.payku_base_url.rstrip('/')}/transaction"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, json=body, headers=self._headers())

        if resp.status_code >= 400:
            raise PaymentProviderError(f"Payku HTTP {resp.status_code}: {resp.text[:240]}")

        data = resp.json()
        # Regla crítica Payku: errores pueden venir con HTTP 200 -> revisar siempre JSON status
        if str(data.get("status", "")).lower() == "failed":
            raise PaymentProviderError(data.get("message") or data.get("message_error") or "Payku rechazó la creación del cobro.")

        tx_id = str(data.get("id") or data.get("transaction_id") or "")
        pay_url = str(data.get("url") or "")
        if not tx_id or not pay_url:
            raise PaymentProviderError("Respuesta inesperada de Payku: falta 'id' o 'url'.")

        return ChargeResult(
            provider_name=self.name,
            provider_tx_id=tx_id,
            payment_url=pay_url,
            status="pending",
            simulator_mode=False,
        )

    async def consultar_estado(self, provider_tx_id: str) -> ChargeStatusResult:
        if provider_tx_id.startswith("sim_") or self.is_simulator:
            rec = _SIMULATOR_TXS.get(provider_tx_id)
            if not rec:
                return ChargeStatusResult(provider_tx_id=provider_tx_id, order="", status="pending", raw_sanitized={})
            return ChargeStatusResult(
                provider_tx_id=provider_tx_id,
                order=rec["order"],
                status=rec["status"],
                amount_clp=rec["amount"],
                payment_method=rec.get("payment_method", "Payku Simulator"),
                raw_sanitized={"id": provider_tx_id, "order": rec["order"], "status": rec["status"]},
            )

        url = f"{self.settings.payku_base_url.rstrip('/')}/transaction/{provider_tx_id}"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, headers=self._headers())

        if resp.status_code >= 400:
            raise PaymentProviderError(f"Payku GET status HTTP {resp.status_code}")

        data = resp.json()
        sanitized = sanitize_provider_payload(data)
        status_str = str(data.get("status", "pending")).lower()
        payment_info = data.get("payment") if isinstance(data.get("payment"), dict) else {}
        amount = data.get("amount") or payment_info.get("amount")
        method = payment_info.get("payment_key") or payment_info.get("media") or "payku"

        return ChargeStatusResult(
            provider_tx_id=provider_tx_id,
            order=str(data.get("order") or ""),
            status=status_str,
            amount_clp=int(amount) if amount is not None else None,
            payment_method=str(method),
            raw_sanitized=sanitized,
        )

    async def reembolsar(self, provider_tx_id: str, amount_clp: int) -> dict:
        if provider_tx_id.startswith("sim_") or self.is_simulator:
            if provider_tx_id in _SIMULATOR_TXS:
                _SIMULATOR_TXS[provider_tx_id]["status"] = "refunded"
            return {"status": "success", "transaction_id": provider_tx_id, "amount": amount_clp, "simulator": True}

        path = "/api/nullification"
        payload = {"id": provider_tx_id, "amount": amount_clp}
        sign = self.compute_sign(path, payload)
        url = f"{self.settings.payku_base_url.rstrip('/')}/nullification"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, json=payload, headers=self._headers(sign=sign))
        if resp.status_code >= 400:
            raise PaymentProviderError(f"Payku nullification HTTP {resp.status_code}")
        data = resp.json()
        if str(data.get("status", "")).lower() == "failed":
            raise PaymentProviderError(data.get("message") or "Reembolso rechazado por Payku.")
        return sanitize_provider_payload(data)

    async def registrar_vendedor_marketplace(
        self,
        *,
        nombre: str,
        email: str,
        telefono: str,
        rut: str,
        platform_percentage: int = 1,
    ) -> dict:
        """
        Flujo Marketplace de Payku (sección 6.5): POST /api/maclient + POST /api/maaffiliation.
        Usar solo tras confirmar con mentores que Marketplace está habilitado en sandbox.
        """
        if self.is_simulator:
            return {
                "maclient_id": f"sim_mc_{uuid.uuid4().hex[:8]}",
                "marketplace_token": f"sim_aff_{uuid.uuid4().hex[:10]}",
                "platform_percentage": platform_percentage,
                "seller_percentage": 100 - platform_percentage,
                "simulator": True,
            }
        async with httpx.AsyncClient(timeout=15.0) as client:
            r1 = await client.post(
                f"{self.settings.payku_base_url.rstrip('/')}/maclient",
                json={"name": nombre, "email": email, "phone": telefono, "rut": rut},
                headers=self._headers(),
            )
            if r1.status_code >= 400 or str(r1.json().get("status", "")).lower() == "failed":
                raise PaymentProviderError(f"Error registrando maclient en Payku: {r1.text[:200]}")
            maclient_id = str(r1.json().get("id") or "")

            r2 = await client.post(
                f"{self.settings.payku_base_url.rstrip('/')}/maaffiliation",
                json={
                    "percentage": platform_percentage,
                    "affiliation": [{"client": maclient_id, "percentage": 100 - platform_percentage}],
                },
                headers=self._headers(),
            )
            if r2.status_code >= 400 or str(r2.json().get("status", "")).lower() == "failed":
                raise PaymentProviderError(f"Error creando maaffiliation en Payku: {r2.text[:200]}")
            aff_data = r2.json()
            return {
                "maclient_id": maclient_id,
                "marketplace_token": str(aff_data.get("token") or aff_data.get("id") or ""),
                "platform_percentage": platform_percentage,
                "seller_percentage": 100 - platform_percentage,
                "simulator": False,
            }

    @staticmethod
    def simulator_set_status(tx_id: str, status: str, payment_method: str = "Visa 4051 (Sandbox)") -> dict | None:
        if tx_id not in _SIMULATOR_TXS:
            return None
        _SIMULATOR_TXS[tx_id]["status"] = status
        _SIMULATOR_TXS[tx_id]["payment_method"] = payment_method
        return _SIMULATOR_TXS[tx_id]


def get_payment_provider() -> PaymentProvider:
    return PaykuAdapter()
