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


VOCES = ("rapida", "es")  # rapida: eleven_flash_v2_5 · es: eleven_multilingual_v2 (más pausada)
MAX_AUDIO_BYTES = 10 * 1024 * 1024


def transcribir(audio: bytes, nombre: str, content_type: str, idioma: str = "spa") -> str:
    """Nota de voz → texto (POST /voz/transcribir del chatbot, ElevenLabs Scribe)."""
    for intento in (0, 1):
        headers = {"Authorization": f"Bearer {_get_token(force=intento == 1)}"}
        try:
            r = httpx.post(f"{settings.CHATBOT_API_URL}/voz/transcribir", headers=headers,
                           files={"audio": (nombre, audio, content_type)}, data={"idioma": idioma}, timeout=30.0)
        except httpx.HTTPError as exc:
            raise ChatbotError("No pudimos transcribir el audio.") from exc
        if r.status_code == 401 and intento == 0:
            continue
        if r.status_code == 503:
            raise ChatbotError("La voz no está activada en el asistente.")
        if r.status_code == 422:
            raise ChatbotError("No se escuchó nada. Intenta de nuevo.")
        if r.status_code != 200:
            raise ChatbotError("No pudimos transcribir el audio.")
        return str(r.json().get("texto", "")).strip()
    raise ChatbotError("El asistente rechazó las credenciales.")


def stream(mensaje: str, user_id: str, voz: str | None = None, sdpay_token: str = ""):
    """Reenvía los eventos SSE del chatbot (start, tool, token, card, cobro, end, error).
    Con voz, usa /chat/stream-voz y además llegan eventos audio (PCM16 24 kHz) y audio_error.
    sdpay_token: token temporal para que el agente prepare cobros en SD Pay a nombre de este usuario."""
    payload = {"message": mensaje, "user_id": user_id}
    if sdpay_token:
        payload["sdpay_token"] = sdpay_token
    ruta = "/chat/stream"
    if voz in VOCES:
        payload["voz"], ruta = voz, "/chat/stream-voz"
    for intento in (0, 1):  # un reintento si el token venció (401)
        try:
            headers = {"Authorization": f"Bearer {_get_token(force=intento == 1)}", "Accept": "text/event-stream"}
            with httpx.stream("POST", f"{settings.CHATBOT_API_URL}{ruta}", json=payload,
                              headers=headers, timeout=httpx.Timeout(90.0, connect=10.0)) as r:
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
