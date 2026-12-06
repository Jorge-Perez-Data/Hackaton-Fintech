"""Avisos push al receptor cuando le pagan. Se envían fuera del webhook para no demorarlo."""

import json
import logging
import threading

from django.conf import settings
from django.db import transaction

from cobros.models import PushSuscripcion

log = logging.getLogger(__name__)


def activo() -> bool:
    return bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY)


def _enviar(user_id: int, payload: dict) -> int:
    from pywebpush import WebPushException, webpush

    enviados = 0
    for sub in PushSuscripcion.objects.filter(user_id=user_id):
        try:
            webpush(
                subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=json.dumps(payload),
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": settings.VAPID_CONTACT},
                ttl=3600,
                timeout=10,
            )
            enviados += 1
        except WebPushException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in (404, 410):  # el navegador anuló la suscripción
                sub.delete()
            else:
                log.warning("Push falló (%s): %s", status, str(exc)[:160])
        except Exception as exc:  # nunca botar el flujo de pago por un aviso
            log.warning("Push falló: %s", str(exc)[:160])
    return enviados


def avisar(user_id: int, *, titulo: str, cuerpo: str, url: str, tag: str = "", sincrono: bool = False) -> None:
    if not activo():
        return
    payload = {"title": titulo, "body": cuerpo, "url": url, "tag": tag}
    if sincrono:
        _enviar(user_id, payload)
        return
    transaction.on_commit(lambda: threading.Thread(target=_enviar, args=(user_id, payload), daemon=True).start())


def avisar_pago(parte) -> None:
    sol = parte.solicitud
    monto = f"${parte.monto_clp:,}".replace(",", ".")
    quien = parte.pagador_alias if parte.pagador_alias not in ("", "Cliente", "Pagador") else "Alguien"
    avisar(
        sol.receptor.user_id,
        titulo=f"Te pagaron {monto}",
        cuerpo=f"{quien} pagó «{sol.concepto}».",
        url=f"/cobros/{sol.id}/",
        tag=f"pago-{parte.id}",
    )


def al_confirmar_pago(sender, parte_id: int, **kwargs) -> None:
    """Receptor del evento pago_confirmado."""
    from cobros.models import Parte

    parte = Parte.objects.select_related("solicitud__receptor").filter(pk=parte_id).first()
    if parte:
        avisar_pago(parte)
