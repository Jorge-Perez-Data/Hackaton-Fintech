"""
Correos de pago. Se mandan al confirmarse un pago (evento pago_confirmado), en segundo plano.

- A quien cobra: "Te pagaron $X", con el estado del cobro y el link para verlo.
- A quien pagó: el comprobante (link firmado), solo si dejó un correo real.

Sin EMAIL_HOST el correo se escribe en la consola del servidor (desarrollo).
Nunca se incluyen datos bancarios ni de tarjeta.
"""

import logging
import threading

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

from cobros.utils import comprobante_url

log = logging.getLogger(__name__)


def _clp(n: int) -> str:
    return f"${n:,}".replace(",", ".")


def _correo_real(email: str) -> bool:
    email = (email or "").strip().lower()
    falsos = {settings.DEFAULT_PAGADOR_EMAIL.lower(), settings.DEFAULT_CLIENTE_EMAIL.lower()}
    return "@" in email and email not in falsos and not email.endswith(("@demo.cl", "@example.com"))


def _mandar(asunto: str, plantilla: str, ctx: dict, para: str) -> None:
    send_mail(
        subject=asunto,
        message=render_to_string(f"cobros/correo/{plantilla}.txt", ctx),
        html_message=render_to_string(f"cobros/correo/{plantilla}.html", ctx),
        from_email=None,
        recipient_list=[para],
        fail_silently=False,
    )


def enviar_correos_pago(parte_id: int) -> None:
    from cobros.models import Parte

    parte = Parte.objects.select_related("solicitud__receptor__user").filter(pk=parte_id, estado="pagada").first()
    if not parte:
        return
    sol = parte.solicitud
    partes = list(sol.partes.all())
    pagado = sum(p.monto_clp for p in partes if p.estado == "pagada")
    faltan = [p for p in partes if p.estado in ("pendiente", "iniciada", "rechazada")]
    quien = parte.pagador_alias if parte.pagador_alias not in ("", "Cliente", "Pagador") else "Alguien"
    ctx = {
        "APP_NAME": settings.APP_NAME,
        "quien": quien,
        "monto": _clp(parte.monto_clp),
        "concepto": sol.concepto,
        "medio": parte.medio_pago or "Payku",
        "fecha": parte.paid_at,
        "pagado": _clp(pagado),
        "total": _clp(sol.monto_total_clp),
        "completo": sol.estado == "pagada" or not faltan,
        "faltan": len(faltan),
        "url_cobro": f"{settings.PUBLIC_BASE_URL}/cobros/{sol.id}/",
        "url_comprobante": comprobante_url(parte.id),
        "receptor": sol.receptor.alias,
    }
    destino = sol.receptor.user.email
    if destino:
        try:
            _mandar(f"Te pagaron {ctx['monto']} · {sol.concepto}", "pago_recibido", ctx, destino)
        except Exception as exc:
            log.warning("Correo de pago al receptor falló: %s", str(exc)[:160])
    if _correo_real(parte.pagador_email):
        try:
            _mandar(f"Comprobante: pagaste {ctx['monto']} a @{sol.receptor.alias}", "comprobante", ctx, parte.pagador_email)
        except Exception as exc:
            log.warning("Correo de comprobante falló: %s", str(exc)[:160])


def al_confirmar_pago(sender, parte_id: int, **kwargs) -> None:
    """Receptor del evento pago_confirmado: el envío va en un hilo para no demorar el webhook."""
    if getattr(settings, "CORREO_SINCRONO", False):
        enviar_correos_pago(parte_id)
    else:
        threading.Thread(target=enviar_correos_pago, args=(parte_id,), daemon=True).start()
