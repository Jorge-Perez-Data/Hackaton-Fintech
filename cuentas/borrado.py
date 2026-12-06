"""
Eliminar cuenta (derecho de supresión, Ley 21.719).

Se borran o anonimizan todos los datos personales. Los registros de cobros, pagos y retiros se
conservan por obligación tributaria y de prevención de lavado de activos, pero quedan desvinculados
de la identidad: la cuenta queda inactiva, sin nombre, correo, RUT, teléfono ni cuenta bancaria.
"""

import secrets

from django.db import transaction
from django.db.models import Exists, OuterRef

from cobros.models import Parte, Payout, PayoutParte, PushSuscripcion, SolicitudCobro


class BorradoBloqueado(Exception):
    pass


def saldo_por_retirar(receptor) -> int:
    pagadas = Parte.objects.filter(solicitud__receptor=receptor, estado="pagada").exclude(
        Exists(PayoutParte.objects.filter(parte=OuterRef("pk"))))
    return sum(p.monto_clp for p in pagadas)


def motivo_bloqueo(user) -> str | None:
    r = getattr(user, "receptor", None)
    if r is None:
        return None
    if Payout.objects.filter(receptor=r, estado__in=Payout.EN_PROCESO).exists():
        return "Tienes un retiro en proceso. Espera a que termine para eliminar tu cuenta."
    if SolicitudCobro.objects.filter(receptor=r, estado="parcial").exists():
        return "Tienes cobros con pagos parciales. Ciérralos o espera a que se completen antes de eliminar tu cuenta."
    saldo = saldo_por_retirar(r)
    if saldo > 0:
        return f"Tienes ${saldo:,} por retirar. Retíralo a tu cuenta antes de eliminarla.".replace(",", ".")
    return None


def eliminar_cuenta(user) -> None:
    motivo = motivo_bloqueo(user)
    if motivo:
        raise BorradoBloqueado(motivo)
    with transaction.atomic():
        r = getattr(user, "receptor", None)
        if r is not None:
            # Cobros abiertos sin pagos: se cancelan para que sus links dejen de cobrar
            SolicitudCobro.objects.filter(receptor=r, estado__in=["pendiente", "propuesta"]).update(estado="cancelada")
            r.contactos.all().delete()
            r.llaves_api.all().delete()  # ningún asistente puede seguir entrando con sus llaves
            r.alias = f"eliminado-{r.pk}-{secrets.token_hex(3)}"
            r.rut = r.banco = r.tipo_cuenta = r.numero_cuenta = r.telefono = ""
            r.payku_maclient_id = r.payku_marketplace_token = ""
            r.verificado = False
            r.save()
        PushSuscripcion.objects.filter(user=user).delete()
        user.username = f"eliminado-{user.pk}-{secrets.token_hex(4)}"
        user.email = ""
        user.first_name = user.last_name = ""
        user.is_active = False
        user.set_unusable_password()
        user.save()
    if r is not None:
        try:
            from cobros.supabase_sync import registrar_auditoria, sync_receptor
            sync_receptor(r)
            registrar_auditoria(actor_tipo="usuario", accion="cuenta_eliminada", entidad="receptor", entidad_id=None, detalle={})
        except Exception:
            pass
