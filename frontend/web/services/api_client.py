import httpx
from django.conf import settings


class FastAPIClientError(Exception):
    def __init__(self, message: str, status_code: int = 500):
        super().__init__(message)
        self.status_code = status_code


class FastAPIClient:
    """Cliente HTTP único entre Django (Frontend PWA) y FastAPI (Backend de dominio)."""

    def __init__(self, token: str | None = None):
        self.base_url = settings.FASTAPI_BASE_URL
        self.token = token

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _handle(self, resp: httpx.Response):
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail") or resp.text
            except Exception:
                detail = resp.text or f"Error HTTP {resp.status_code}"
            raise FastAPIClientError(str(detail), resp.status_code)
        return resp.json()

    def login(self, identifier: str, password: str) -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                f"{self.base_url}/api/v1/auth/login",
                json={"identifier": identifier, "password": password},
                headers=self._headers(),
            )
        return self._handle(r)

    def oauth_login(self, provider: str, email: str | None = None) -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                f"{self.base_url}/api/v1/auth/oauth/{provider}",
                json={"email": email},
                headers=self._headers(),
            )
        return self._handle(r)

    def register(self, nombre: str, email: str, rut: str, telefono: str, password: str) -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                f"{self.base_url}/api/v1/auth/register",
                json={"nombre": nombre, "email": email, "rut": rut or None, "telefono": telefono or None, "password": password},
                headers=self._headers(),
            )
        return self._handle(r)

    def list_cobros(self, estado: str | None = None) -> list[dict]:
        params = {"estado": estado} if estado else {}
        with httpx.Client(timeout=15.0) as client:
            r = client.get(f"{self.base_url}/api/v1/cobros", params=params, headers=self._headers())
        return self._handle(r)

    def create_cobro(self, payload: dict) -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(f"{self.base_url}/api/v1/cobros", json=payload, headers=self._headers())
        return self._handle(r)

    def get_cobro(self, solicitud_id: int) -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(f"{self.base_url}/api/v1/cobros/{solicitud_id}", headers=self._headers())
        return self._handle(r)

    def verify_cobro(self, solicitud_id: int) -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(f"{self.base_url}/api/v1/cobros/{solicitud_id}/verificar", headers=self._headers())
        return self._handle(r)

    def scan_receipt(self, file_obj) -> dict:
        files = {"file": (file_obj.name, file_obj.read(), file_obj.content_type or "image/jpeg")}
        with httpx.Client(timeout=35.0) as client:
            r = client.post(f"{self.base_url}/api/v1/boletas/escanear", files=files, headers=self._headers())
        return self._handle(r)

    def get_public_cobro(self, public_token: str) -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(f"{self.base_url}/api/v1/publico/cobros/{public_token}")
        return self._handle(r)

    def start_public_payment(self, public_token: str, payload: dict) -> dict:
        with httpx.Client(timeout=20.0) as client:
            r = client.post(f"{self.base_url}/api/v1/publico/cobros/{public_token}/pagar", json=payload)
        return self._handle(r)

    def get_public_receptor(self, alias: str) -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(f"{self.base_url}/api/v1/publico/receptor/{alias}")
        return self._handle(r)

    def pay_fixed_qr(self, alias: str, payload: dict) -> dict:
        with httpx.Client(timeout=20.0) as client:
            r = client.post(f"{self.base_url}/api/v1/publico/receptor/{alias}/pagar", json=payload)
        return self._handle(r)

    def get_parte_estado(self, parte_id: int) -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(f"{self.base_url}/api/v1/partes/{parte_id}/estado")
        return self._handle(r)

    def complete_simulated_payment(self, tx_id: str, outcome: str = "success", method: str = "Visa 4051") -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                f"{self.base_url}/api/v1/sim/payku/{tx_id}/complete",
                params={"outcome": outcome, "method": method},
            )
        return self._handle(r)

    def interpret_chat_charge(self, mensaje: str) -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                f"{self.base_url}/api/v1/agente/interpretar",
                json={"mensaje": mensaje},
                headers=self._headers(),
            )
        return self._handle(r)

    def get_reporte_ingresos(self) -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(f"{self.base_url}/api/v1/bi/reporte-ingresos", headers=self._headers())
        return self._handle(r)

    def get_bi_resumen(self) -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(f"{self.base_url}/api/v1/bi/resumen", headers=self._headers())
        return self._handle(r)

    def get_bi_clientes(self) -> list[dict]:
        with httpx.Client(timeout=15.0) as client:
            r = client.get(f"{self.base_url}/api/v1/bi/clientes", headers=self._headers())
        return self._handle(r)

    def get_recordatorio(self, solicitud_id: int) -> dict:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(f"{self.base_url}/api/v1/cobros/{solicitud_id}/recordatorio", headers=self._headers())
        return self._handle(r)
