import hashlib
import hmac
import urllib.parse
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from django.conf import settings

from cobros.providers.base import ChargeResult, ChargeStatusResult, PaymentProvider, PaymentProviderError


SANTIAGO_TZ = ZoneInfo("America/Santiago")

# Nunca persistimos datos bancarios del pagador retornados por Payku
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

_SIMULATOR_TXS: dict[str, dict] = {}


def sanitize_provider_payload(payload: dict) -> dict:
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
    """Adaptador Payku Sandbox (des.payku.cl/api) con simulador local cuando falta token en .env."""

    name = "payku"

    @property
    def is_simulator(self) -> bool:
        return (not settings.PAYKU_PUBLIC_TOKEN) and settings.PAYKU_ALLOW_SANDBOX_SIMULATOR

    def _headers(self, sign: str | None = None) -> dict[str, str]:
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Authorization": f"Bearer {settings.PAYKU_PUBLIC_TOKEN}",
            "Content-Type": "application/json",
        }
        if sign:
            headers["Sign"] = sign
        return headers

    def compute_sign(self, request_path: str, payload: dict) -> str:
        if not settings.PAYKU_PRIVATE_TOKEN:
            raise PaymentProviderError("Falta PAYKU_PRIVATE_TOKEN para firmar esta operación.")
        sorted_items = sorted((k, str(v)) for k, v in payload.items() if v is not None)
        concat = urllib.parse.quote(request_path, safe="") + "&" + urllib.parse.urlencode(sorted_items)
        return hmac.new(
            settings.PAYKU_PRIVATE_TOKEN.encode("utf-8"),
            concat.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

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
            sim_url = f"{settings.PUBLIC_BASE_URL}/sim/payku/{tx_id}/?order={order}&amount={amount_clp}"
            return ChargeResult(
                provider_name=self.name,
                provider_tx_id=tx_id,
                payment_url=sim_url,
                status="pending",
                simulator_mode=True,
            )

        if not settings.PAYKU_PUBLIC_TOKEN:
            raise PaymentProviderError("Falta PAYKU_PUBLIC_TOKEN en .env.")

        body: dict = {
            "email": email,
            "order": order[:40],
            "subject": subject[:180],
            "amount": amount_clp,
            "currency": "CLP",
            "payment": payment_method or settings.PAYKU_DEFAULT_PAYMENT,
            "urlreturn": urlreturn,
            "urlnotify": urlnotify,
            "additional_parameters": {"order_ext": order_ext},
        }
        if vence_en is not None:
            body["expired"] = vence_en.astimezone(SANTIAGO_TZ).strftime("%Y-%m-%d %H:%M:%S")
        if marketplace_token and settings.PAYKU_MODE == "marketplace":
            body["marketplace"] = marketplace_token

        with httpx.Client(timeout=15.0) as client:
            resp = client.post(f"{settings.PAYKU_BASE_URL}/transaction", json=body, headers=self._headers())

        if resp.status_code >= 400:
            raise PaymentProviderError(f"Payku HTTP {resp.status_code}: {resp.text[:200]}")

        data = resp.json()
        # Regla crítica Payku: errores pueden volver con HTTP 200 -> revisar JSON status
        if str(data.get("status", "")).lower() == "failed":
            raise PaymentProviderError(data.get("message") or data.get("message_error") or "Payku rechazó el cobro.")

        tx_id = str(data.get("id") or data.get("transaction_id") or "")
        pay_url = str(data.get("url") or "")
        if not tx_id or not pay_url:
            raise PaymentProviderError("Payku no devolvió 'id' y 'url'.")

        return ChargeResult(
            provider_name=self.name,
            provider_tx_id=tx_id,
            payment_url=pay_url,
            status="pending",
            simulator_mode=False,
        )

    def consultar_estado(self, provider_tx_id: str) -> ChargeStatusResult:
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

        with httpx.Client(timeout=15.0) as client:
            resp = client.get(f"{settings.PAYKU_BASE_URL}/transaction/{provider_tx_id}", headers=self._headers())
        if resp.status_code >= 400:
            raise PaymentProviderError(f"Payku GET HTTP {resp.status_code}")

        data = resp.json()
        sanitized = sanitize_provider_payload(data)
        payment_info = data.get("payment") if isinstance(data.get("payment"), dict) else {}
        amount = data.get("amount") or payment_info.get("amount")
        method = payment_info.get("payment_key") or payment_info.get("media") or "payku"
        return ChargeStatusResult(
            provider_tx_id=provider_tx_id,
            order=str(data.get("order") or ""),
            status=str(data.get("status", "pending")).lower(),
            amount_clp=int(amount) if amount is not None else None,
            payment_method=str(method),
            raw_sanitized=sanitized,
        )

    def reembolsar(self, provider_tx_id: str, amount_clp: int) -> dict:
        if provider_tx_id.startswith("sim_") or self.is_simulator:
            if provider_tx_id in _SIMULATOR_TXS:
                _SIMULATOR_TXS[provider_tx_id]["status"] = "refunded"
            return {"status": "success", "transaction_id": provider_tx_id, "amount": amount_clp, "simulator": True}

        payload = {"id": provider_tx_id, "amount": amount_clp}
        sign = self.compute_sign("/api/nullification", payload)
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                f"{settings.PAYKU_BASE_URL}/nullification",
                json=payload,
                headers=self._headers(sign=sign),
            )
        if resp.status_code >= 400 or str(resp.json().get("status", "")).lower() == "failed":
            raise PaymentProviderError(f"Reembolso rechazado: {resp.text[:200]}")
        return sanitize_provider_payload(resp.json())

    @staticmethod
    def simulator_set_status(tx_id: str, status: str, method: str = "Visa 4051 (Sandbox)") -> dict | None:
        if tx_id not in _SIMULATOR_TXS:
            return None
        _SIMULATOR_TXS[tx_id]["status"] = status
        _SIMULATOR_TXS[tx_id]["payment_method"] = method
        return _SIMULATOR_TXS[tx_id]


def get_payment_provider() -> PaymentProvider:
    return PaykuAdapter()
