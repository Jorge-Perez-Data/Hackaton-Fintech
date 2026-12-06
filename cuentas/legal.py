"""Consentimientos (Ley 21.719): registrar, consultar el vigente y saber si falta aceptar la versión actual."""

from django.conf import settings

from cobros.models import Consentimiento


def versiones() -> dict:
    return {"terminos": settings.LEGAL_VERSION_TERMINOS, "privacidad": settings.LEGAL_VERSION_PRIVACIDAD}


def _ip_parcial(request) -> str:
    ip = (request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR") or "").split(",")[0].strip()
    if ":" in ip:  # IPv6: se guardan los primeros 3 bloques
        return ":".join(ip.split(":")[:3]) + "::"
    partes = ip.split(".")
    return ".".join(partes[:3] + ["0"]) if len(partes) == 4 else ""


def registrar(request, user, tipo: str, aceptado: bool = True, version: str | None = None) -> Consentimiento:
    return Consentimiento.objects.create(
        user=user, tipo=tipo, aceptado=aceptado,
        version=version or versiones().get(tipo, settings.LEGAL_VERSION_PRIVACIDAD),
        ip_parcial=_ip_parcial(request), user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:200],
    )


def vigente(user, tipo: str) -> Consentimiento | None:
    return Consentimiento.objects.filter(user=user, tipo=tipo).order_by("-created_at", "-id").first()


def pendientes(user) -> list[str]:
    """Documentos obligatorios cuya versión actual el usuario aún no acepta."""
    falta = []
    for tipo, version in versiones().items():
        c = vigente(user, tipo)
        if not c or not c.aceptado or c.version != version:
            falta.append(tipo)
    return falta


def acepta_comunicaciones(user) -> bool:
    c = vigente(user, "comunicaciones")
    return bool(c and c.aceptado)
