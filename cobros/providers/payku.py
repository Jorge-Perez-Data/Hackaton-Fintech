import hashlib
import hmac
import urllib.parse
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from django.conf import settings

from cobros.providers.base import ChargeResult, ChargeStatusResult, PaymentProvider, PaymentProviderError, PayoutResult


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
_SIMULATOR_PAYOUTS: dict[str, dict] = {}
# Sandbox Payku: 1500/2500/3500 se rechazan automáticamente (1000/2000/3000 se aprueban)
SANDBOX_PAYOUT_REJECT_AMOUNTS = {1500, 2500, 3500}
PAYOUT_ESTADOS = {"pending", "processing", "success", "banking_error", "fraud_prevention"}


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
        # La documentación excluye de la firma los valores que son objetos o arreglos
        sorted_items = sorted(
            (k, str(v)) for k, v in payload.items() if v is not None and not isinstance(v, (dict, list))
        )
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

    # ------------------------------------------------------------------
    # PayOut: POST /api/wallet/payout y GET /api/payout/{id} (ambos firmados)
    # ------------------------------------------------------------------
    def _signed(self, method: str, path: str, payload: dict | None = None) -> dict:
        sign = self.compute_sign(f"/api{path}", payload or {})
        url = f"{settings.PAYKU_BASE_URL.rstrip('/')}{path}"
        with httpx.Client(timeout=20.0) as client:
            resp = client.request(method, url, json=payload, headers=self._headers(sign=sign))
        if resp.status_code >= 400:
            raise PaymentProviderError(f"Payku HTTP {resp.status_code} en {path}: {resp.text[:240]}")
        data = resp.json()
        if str(data.get("status", "")).lower() == "failed":
            raise PaymentProviderError(data.get("message") or data.get("message_error") or f"Payku rechazó {path}.")
        return data

    def pagar_a_tercero(
        self,
        *,
        order: str,
        email: str,
        subject: str,
        amount_clp: int,
        titular: str,
        rut: str,
        banco_codigo: str,
        tipo_cuenta: int,
        numero_cuenta: str,
        url_notify: str | None = None,
    ) -> PayoutResult:
        if amount_clp <= 0 or not isinstance(amount_clp, int):
            raise PaymentProviderError("El monto del retiro debe ser un entero positivo en CLP.")

        if self.is_simulator:
            pid = f"sim_po_{uuid.uuid4().hex[:12]}"
            status = "banking_error" if amount_clp in SANDBOX_PAYOUT_REJECT_AMOUNTS else "success"
            _SIMULATOR_PAYOUTS[pid] = {"id": pid, "order": order, "amount": amount_clp, "status": status}
            return PayoutResult(provider_payout_id=pid, status=status, simulator_mode=True, raw_sanitized=dict(_SIMULATOR_PAYOUTS[pid]))

        body: dict = {
            "email": email[:50],
            "subject": subject[:200],
            "currency": "CLP",
            "order": order[:50],
            "amount": amount_clp,
            "accountbank_name": titular[:180],
            "accountbank_rut": rut,
            "accountbank_sbif": banco_codigo,
            "accountbank_type": str(tipo_cuenta),
            "accountbank_num": numero_cuenta,
        }
        if url_notify:
            body["url_notify"] = url_notify
        data = self._signed("POST", "/wallet/payout", body)
        pid = str(data.get("identifier_payout") or data.get("id") or "")
        if not pid:
            raise PaymentProviderError("Respuesta inesperada de Payku PayOut: falta 'identifier_payout'.")
        # Ojo: el "status" de primer nivel es el de la llamada a la API, no el del depósito.
        # El depósito parte "pending"; su estado real sale de consultar_payout().
        info = data.get("payout") if isinstance(data.get("payout"), dict) else {}
        status = str(info.get("status") or "pending").lower()
        return PayoutResult(
            provider_payout_id=pid,
            status=status if status in PAYOUT_ESTADOS else "pending",
            raw_sanitized=sanitize_provider_payload(data),
        )

    def consultar_payout(self, provider_payout_id: str) -> PayoutResult:
        if provider_payout_id.startswith("sim_po_") or self.is_simulator:
            rec = _SIMULATOR_PAYOUTS.get(provider_payout_id, {"status": "pending"})
            return PayoutResult(provider_payout_id=provider_payout_id, status=rec["status"], simulator_mode=True, raw_sanitized=dict(rec))
        data = self._signed("GET", f"/payout/{provider_payout_id}")
        info = data.get("payout") if isinstance(data.get("payout"), dict) else {}
        status = str(info.get("status") or "pending").lower()
        return PayoutResult(
            provider_payout_id=provider_payout_id,
            status=status if status in PAYOUT_ESTADOS else "pending",
            raw_sanitized=sanitize_provider_payload(data),
        )

    # ------------------------------------------------------------------
    # Lectura de la cuenta Payku: wallet y conciliación (montos y comisiones reales)
    # ------------------------------------------------------------------
    def saldo_wallet(self) -> dict:
        """GET /api/wallet (firmado). Devuelve el saldo disponible en CLP."""
        if self.is_simulator:
            raise PaymentProviderError("Sin token de Payku no hay saldo real que mostrar.")
        data = self._signed("GET", "/wallet")
        return {"disponible_clp": int(float(data.get("amount_available") or 0)), "moneda": data.get("currency", "CLP")}

    def conciliacion(self, desde, hasta) -> list[dict]:
        """POST /api/conciliation (rango máx. 30 días): por transacción, monto, comisión y depósito."""
        if self.is_simulator:
            raise PaymentProviderError("Sin token de Payku no hay conciliación real.")
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                f"{settings.PAYKU_BASE_URL.rstrip('/')}/conciliation",
                json={"date_init": desde.isoformat(), "date_end": hasta.isoformat()},
                headers=self._headers(),
            )
        if resp.status_code >= 400:
            raise PaymentProviderError(f"Payku HTTP {resp.status_code} en /conciliation")
        data = resp.json()
        bloques = data if isinstance(data, list) else [data]
        if any(str(b.get("status", "")).lower() == "failed" for b in bloques if isinstance(b, dict)):
            raise PaymentProviderError("Payku rechazó la conciliación.")
        filas = []
        for b in bloques:
            if not isinstance(b, dict):
                continue
            for t in b.get("transaction") or []:
                filas.append({
                    "payment_key": str(t.get("payment_key") or ""),
                    "transaction_id": str(t.get("transaction_id") or ""),
                    "monto_clp": int(float(t.get("amount") or 0)),
                    "comision_clp": int(float(t.get("fee") or 0)),
                    "deposito_clp": float(t.get("amount_deposit") or 0),
                    "fecha_deposito": t.get("deposit_date"),
                    "estado_deposito": b.get("status"),
                })
        return filas

    @staticmethod
    def simulator_set_status(tx_id: str, status: str, method: str = "Visa 4051 (Sandbox)") -> dict | None:
        if tx_id not in _SIMULATOR_TXS:
            return None
        _SIMULATOR_TXS[tx_id]["status"] = status
        _SIMULATOR_TXS[tx_id]["payment_method"] = method
        return _SIMULATOR_TXS[tx_id]


def get_payment_provider() -> PaymentProvider:
    return PaykuAdapter()
