"""
Cliente del chatbot externo (FastAPI de Codak). SD Pay solo lo referencia:
pide un token OAuth (client credentials) y reenvía el streaming SSE al navegador.
Las credenciales nunca llegan al navegador.
"""

import json
import threading
import time

import httpx
from django.conf import settings

_lock = threading.Lock()
_token: dict = {"value": "", "exp": 0.0}


class ChatbotError(Exception):
    pass


def configurado() -> bool:
    return bool(settings.CHATBOT_API_URL and settings.CHATBOT_CLIENT_ID and settings.CHATBOT_CLIENT_SECRET)


def _get_token(force: bool = False) -> str:
    with _lock:
        if not force and _token["value"] and time.time() < _token["exp"] - 60:
            return _token["value"]
        try:
            r = httpx.post(
                f"{settings.CHATBOT_API_URL}/auth/token",
                data={"grant_type": "client_credentials", "client_id": settings.CHATBOT_CLIENT_ID,
                      "client_secret": settings.CHATBOT_CLIENT_SECRET},
                timeout=10.0,
            )
        except httpx.HTTPError as exc:
            raise ChatbotError("El asistente no responde.") from exc
        if r.status_code != 200:
            raise ChatbotError("El asistente rechazó las credenciales.")
        data = r.json()
        _token["value"] = data["access_token"]
        _token["exp"] = time.time() + int(data.get("expires_in", 3600))
        return _token["value"]


def _evento(tipo: str, **kw) -> str:
    return "data: " + json.dumps({"type": tipo, **kw}, ensure_ascii=False) + "\n\n"


def stream(mensaje: str, user_id: str):
    """Genera eventos SSE (start, tool, token, end, error) tal como los emite el chatbot."""
    payload = {"message": mensaje, "user_id": user_id}
    for intento in (0, 1):  # un reintento si el token venció (401)
        try:
            headers = {"Authorization": f"Bearer {_get_token(force=intento == 1)}", "Accept": "text/event-stream"}
            with httpx.stream("POST", f"{settings.CHATBOT_API_URL}/chat/stream", json=payload,
                              headers=headers, timeout=httpx.Timeout(60.0, connect=10.0)) as r:
                if r.status_code == 401 and intento == 0:
                    continue
                if r.status_code != 200:
                    yield _evento("error", error=f"El asistente respondió {r.status_code}.")
                    return
                for linea in r.iter_lines():
                    if linea.startswith("data:"):
                        yield linea + "\n\n"
                return
        except ChatbotError as exc:
            yield _evento("error", error=str(exc))
            return
        except httpx.HTTPError:
            yield _evento("error", error="Se cortó la conexión con el asistente.")
            return
