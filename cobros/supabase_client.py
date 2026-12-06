"""
Cliente ligero para Supabase REST API (PostgREST).
Lee SUPABASE_URL y SUPABASE_SECRET_KEY exclusivamente desde django.conf.settings (.env).
Nunca hardcodear llaves en este módulo.
"""

import httpx
from django.conf import settings


class SupabaseConfigError(Exception):
    pass


class SupabaseAPIError(Exception):
    def __init__(self, message: str, status_code: int = 500):
        super().__init__(message)
        self.status_code = status_code


class SupabaseRestClient:
    def __init__(self, url: str | None = None, api_key: str | None = None):
        self.url = (url or settings.SUPABASE_URL).rstrip("/")
        self.api_key = api_key or settings.SUPABASE_SECRET_KEY or settings.SUPABASE_ANON_KEY
        if not self.url or not self.api_key:
            raise SupabaseConfigError("Faltan SUPABASE_URL o SUPABASE_SECRET_KEY en tu archivo .env.")

    @property
    def rest_url(self) -> str:
        return f"{self.url}/rest/v1"

    def _headers(self, prefer: str | None = None) -> dict[str, str]:
        headers = {
            "apikey": self.api_key,
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if prefer:
            headers["Prefer"] = prefer
        return headers

    def _handle(self, resp: httpx.Response):
        if resp.status_code >= 400:
            raise SupabaseAPIError(f"Supabase HTTP {resp.status_code}: {resp.text[:240]}", resp.status_code)
        if not resp.content:
            return None
        return resp.json()

    def ping_and_list_tables(self) -> list[str]:
        """Consulta el esquema OpenAPI de PostgREST y retorna las tablas expuestas en public."""
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(f"{self.rest_url}/", headers=self._headers())
        spec = self._handle(resp) or {}
        paths = spec.get("paths") or {}
        return sorted(p.lstrip("/") for p in paths.keys() if p != "/" and not p.startswith("/rpc/"))

    def select(self, table: str, params: dict | None = None) -> list[dict]:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(f"{self.rest_url}/{table}", params=params or {"select": "*"}, headers=self._headers())
        return self._handle(resp) or []

    def insert(self, table: str, payload: dict | list[dict]) -> list[dict]:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                f"{self.rest_url}/{table}",
                json=payload,
                headers=self._headers(prefer="return=representation"),
            )
        return self._handle(resp) or []

    def upsert(self, table: str, payload: dict | list[dict], on_conflict: str) -> list[dict]:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                f"{self.rest_url}/{table}",
                params={"on_conflict": on_conflict},
                json=payload,
                headers=self._headers(prefer="resolution=merge-duplicates,return=representation"),
            )
        return self._handle(resp) or []

    def update(self, table: str, filters: dict, payload: dict) -> list[dict]:
        with httpx.Client(timeout=15.0) as client:
            resp = client.patch(
                f"{self.rest_url}/{table}",
                params=filters,
                json=payload,
                headers=self._headers(prefer="return=representation"),
            )
        return self._handle(resp) or []

    def delete(self, table: str, filters: dict) -> list[dict]:
        with httpx.Client(timeout=15.0) as client:
            resp = client.delete(
                f"{self.rest_url}/{table}",
                params=filters,
                headers=self._headers(prefer="return=representation"),
            )
        return self._handle(resp) or []


def is_supabase_enabled() -> bool:
    return bool(
        getattr(settings, "SUPABASE_SYNC_ENABLED", False)
        and getattr(settings, "SUPABASE_URL", "")
        and (getattr(settings, "SUPABASE_SECRET_KEY", "") or getattr(settings, "SUPABASE_ANON_KEY", ""))
    )


def get_supabase_client() -> SupabaseRestClient:
    return SupabaseRestClient()
