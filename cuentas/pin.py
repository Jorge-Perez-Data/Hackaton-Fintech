"""
PIN de 6 dígitos para entrar a SD Pay.

Se guarda igual que una contraseña (hash de Django, nunca en texto plano). Como un PIN tiene solo
un millón de combinaciones, se rechazan los PIN obvios y se bloquea el acceso tras varios intentos
fallidos, por cuenta y por IP.
"""

import hashlib
import re

from django import forms
from django.conf import settings
from django.contrib.auth.forms import SetPasswordForm
from django.core.cache import cache

PIN_RE = re.compile(r"^\d{6}$")
SESION_CREAR_PIN = "debe_crear_pin"
OBVIOS = {"123456", "654321", "123123", "121212", "112233", "000000", "111111", "123321", "159753", "147258",
          "246810", "202020", "101010", "696969", "520520", "123654", "789456"}


def validar_pin(pin: str, *, rut: str = "", telefono: str = "") -> str | None:
    """Devuelve el motivo si el PIN no sirve; None si está bien."""
    pin = (pin or "").strip()
    if not PIN_RE.match(pin):
        return "El PIN debe tener exactamente 6 números."
    if len(set(pin)) == 1:
        return "El PIN no puede repetir el mismo número."
    pasos = {int(b) - int(a) for a, b in zip(pin, pin[1:])}
    if pasos in ({1}, {-1}):
        return "El PIN no puede ser una secuencia como 123456."
    if pin in OBVIOS or pin[:3] == pin[3:] or pin[:2] * 3 == pin:
        return "Ese PIN es muy fácil de adivinar. Elige otro."
    digitos_rut = re.sub(r"\D", "", rut or "")
    digitos_tel = re.sub(r"\D", "", telefono or "")
    if (digitos_rut and pin in digitos_rut) or (digitos_tel and pin in digitos_tel):
        return "El PIN no puede ser parte de tu RUT ni de tu teléfono."
    return None


def datos_personales(user) -> dict:
    r = getattr(user, "receptor", None)
    return {"rut": getattr(r, "rut", ""), "telefono": getattr(r, "telefono", "")}


# --- Bloqueo por intentos fallidos ---------------------------------------------------------------
MAX_INTENTOS = getattr(settings, "PIN_MAX_INTENTOS", 5)
BLOQUEO_SEG = getattr(settings, "PIN_BLOQUEO_SEGUNDOS", 15 * 60)


def _normalizar(identificador: str) -> str:
    """El mismo RUT escrito con o sin puntos cuenta como el mismo intento."""
    from cobros.utils import normalize_rut, validate_chilean_rut

    v = (identificador or "").strip().lower()
    return normalize_rut(v).lower() if v and "@" not in v and validate_chilean_rut(v) else v


def _clave(tipo: str, valor: str) -> str:
    valor = _normalizar(valor) if tipo == "id" else (valor or "")
    return "pin:" + tipo + ":" + hashlib.sha256(valor.encode()).hexdigest()[:32]


def _ip(request) -> str:
    return (request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR") or "").split(",")[0].strip()


def bloqueado(request, identificador: str) -> int:
    """Minutos que faltan si la cuenta o la IP están bloqueadas; 0 si no."""
    for k in (_clave("id", identificador), _clave("ip", _ip(request))):
        n = cache.get(k) or 0
        if n >= MAX_INTENTOS:
            return max(1, BLOQUEO_SEG // 60)
    return 0


def registrar_fallo(request, identificador: str) -> int:
    """Suma un intento fallido y devuelve cuántos quedan antes del bloqueo."""
    restantes = MAX_INTENTOS
    for k, limite in ((_clave("id", identificador), MAX_INTENTOS), (_clave("ip", _ip(request)), MAX_INTENTOS * 4)):
        n = (cache.get(k) or 0) + 1
        cache.set(k, n, BLOQUEO_SEG)
        if limite == MAX_INTENTOS:
            restantes = max(0, MAX_INTENTOS - n)
    return restantes


def limpiar_fallos(request, identificador: str) -> None:
    cache.delete(_clave("id", identificador))


# --- Formularios ---------------------------------------------------------------------------------
class SetPinForm(SetPasswordForm):
    """Para 'Olvidé mi PIN': mismo flujo seguro de Django (enlace de un solo uso), pero con PIN."""

    def clean(self):
        # Reemplaza los validadores de contraseña (largo mínimo, etc.): el PIN tiene los suyos
        p1, p2 = self.cleaned_data.get("new_password1", ""), self.cleaned_data.get("new_password2", "")
        motivo = validar_pin(p1, **datos_personales(self.user))
        if motivo:
            self.add_error("new_password1", motivo)
        elif p1 != p2:
            self.add_error("new_password2", "Los PIN no coinciden.")
        return self.cleaned_data

    def save(self, commit=True):
        user = super().save(commit)
        # Recuperar el PIN desbloquea la cuenta (el bloqueo es por correo/RUT con que se intentó entrar)
        r = getattr(user, "receptor", None)
        for ident in {user.email, user.username, getattr(r, "rut", "")}:
            if ident:
                cache.delete(_clave("id", ident))
        return user
