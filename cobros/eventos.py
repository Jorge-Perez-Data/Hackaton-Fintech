"""
Eventos de dominio de SD Pay.

pago_confirmado: se emite una sola vez cuando Payku confirma una parte, después de que la
transacción queda guardada. Quien quiera reaccionar (aviso push, correo, etc.) se conecta aquí,
sin tocar el flujo de pago. Un receptor que falla nunca afecta el pago ni a los demás receptores.
"""

import logging

from django.db import transaction
from django.dispatch import Signal

log = logging.getLogger(__name__)

pago_confirmado = Signal()  # kwargs: parte_id


def emitir_pago_confirmado(parte_id: int) -> None:
    def _enviar():
        for receiver, res in pago_confirmado.send_robust(sender="cobros", parte_id=parte_id):
            if isinstance(res, Exception):
                log.warning("Receptor de pago_confirmado %s falló: %s", getattr(receiver, "__name__", receiver), str(res)[:160])

    transaction.on_commit(_enviar)
