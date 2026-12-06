"""Bancos para depositar (PayOut): la lista oficial sale de GET /banks de Payku, con caché y respaldo local."""

import httpx
from django.conf import settings
from django.core.cache import cache

from cobros.providers.base import PaymentProviderError
from cobros.utils import BANCO_SBIF, BANCOS_CHILE

CACHE_KEY = "payku_bancos_clp"


def _desde_payku() -> list[tuple[str, str]]:
    from cobros.providers.payku import PaykuAdapter

    adapter = PaykuAdapter()
    if adapter.is_simulator or not settings.PAYKU_PUBLIC_TOKEN:
        return []
    data = adapter._signed("GET", "/banks")
    vistos, bancos = set(), []
    for b in data.get("banks") or []:
        nombre, codigo = str(b.get("name") or "").strip()[:60], str(b.get("code") or "").strip()
        if nombre and codigo and str(b.get("currency", "CLP")).upper() == "CLP" and nombre.lower() not in vistos:
            vistos.add(nombre.lower())
            bancos.append((nombre, codigo))
    return sorted(bancos, key=lambda x: x[0].lower())


def bancos_payku() -> list[tuple[str, str]]:
    """[(nombre, código SBIF)]. Si Payku no responde, la lista local (que también sirve sin token)."""
    bancos = cache.get(CACHE_KEY)
    if bancos is None:
        try:
            bancos = _desde_payku()
        except (PaymentProviderError, httpx.HTTPError, OSError, ValueError):
            bancos = []
        if bancos:
            cache.set(CACHE_KEY, bancos, 3600)
    return bancos or [(label, BANCO_SBIF[val]) for val, label in BANCOS_CHILE if val in BANCO_SBIF]


def codigo_banco(nombre: str) -> str | None:
    """Código SBIF para Payku. Acepta los nombres de Payku y los valores antiguos guardados (p. ej. "BancoEstado")."""
    if not nombre:
        return None
    if nombre in BANCO_SBIF:
        return BANCO_SBIF[nombre]
    clave = nombre.strip().lower()
    return next((c for n, c in bancos_payku() if n.lower() == clave), None)
