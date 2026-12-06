"""PayOut: el receptor retira lo cobrado a su cuenta bancaria desde la wallet de Payku."""

import re
import uuid

from django.conf import settings
from django.db import transaction
from django.db.models import Sum

from cobros.models import Parte, Payout, PayoutParte, Receptor
from cobros.providers.base import PaymentProvider, PaymentProviderError
from cobros.providers.payku import get_payment_provider
from cobros.services import DomainError
from cobros.supabase_sync import mask_account, registrar_auditoria, sync_payout
from cobros.utils import BANCO_SBIF, TIPO_CUENTA_PAYKU, validate_chilean_rut


def cuenta_lista(receptor: Receptor) -> bool:
    return bool(receptor.rut and receptor.banco and receptor.tipo_cuenta and receptor.numero_cuenta)


def describir_cuenta(receptor: Receptor) -> str:
    return f"{receptor.get_banco_display() or receptor.banco} {mask_account(receptor.numero_cuenta or '')}".strip()


def partes_por_retirar(receptor: Receptor):
    return (
        Parte.objects.filter(solicitud__receptor=receptor, estado="pagada", payout_link__isnull=True)
        .select_related("solicitud")
        .order_by("id")
    )


def calcular_saldo(receptor: Receptor) -> dict:
    partes = list(partes_por_retirar(receptor))

    def total(estados) -> int:
        return int(Payout.objects.filter(receptor=receptor, estado__in=estados).aggregate(t=Sum("monto_clp"))["t"] or 0)

    return {
        "por_retirar_clp": sum(p.monto_clp for p in partes),
        "cobros_por_retirar": len(partes),
        "en_proceso_clp": total(Payout.EN_PROCESO),
        "retirado_clp": total(["success"]),
        "tiene_cuenta": cuenta_lista(receptor),
    }


def _datos_payku(receptor: Receptor) -> dict:
    if not cuenta_lista(receptor):
        raise DomainError("Primero registra la cuenta bancaria donde quieres recibir tu plata.")
    if not validate_chilean_rut(receptor.rut):
        raise DomainError("El RUT de tu cuenta no es válido. Revísalo en tus datos de cobro.")
    banco = BANCO_SBIF.get(receptor.banco)
    if not banco:
        raise DomainError(f"Payku aún no permite depositar a {receptor.banco}.")
    numero = re.sub(r"\D", "", receptor.numero_cuenta)
    if banco == "0012" and len(numero) > 12:
        raise DomainError("Para BancoEstado el número de cuenta tiene máximo 12 dígitos.")
    return {
        "titular": (receptor.user.get_full_name() or receptor.user.username or receptor.alias).strip(),
        "rut": re.sub(r"[^0-9K]", "", receptor.rut.upper()),
        "banco_codigo": banco,
        "tipo_cuenta": TIPO_CUENTA_PAYKU.get(receptor.tipo_cuenta, 2),
        "numero_cuenta": numero,
    }


def _aplicar_estado(payout: Payout, estado: str, detalle: dict | None = None) -> None:
    payout.estado = estado
    if detalle:
        payout.detalle = detalle
    payout.save(update_fields=["estado", "detalle", "updated_at"])
    if estado in Payout.FALLIDOS:
        payout.partes.all().delete()  # libera los cobros para retirarlos de nuevo
    sync_payout(payout)


def retirar(receptor: Receptor, provider: PaymentProvider | None = None) -> Payout:
    provider = provider or get_payment_provider()
    datos = _datos_payku(receptor)

    # Reserva los cobros antes de llamar a Payku: evita un doble retiro si se aprieta dos veces
    with transaction.atomic():
        Receptor.objects.select_for_update().get(pk=receptor.pk)
        partes = list(partes_por_retirar(receptor))
        monto = sum(p.monto_clp for p in partes)
        if monto <= 0:
            raise DomainError("No tienes cobros pagados por retirar.")
        payout = Payout.objects.create(
            receptor=receptor,
            monto_clp=monto,
            provider_order=f"PO-{receptor.id}-{uuid.uuid4().hex[:10].upper()}",
            cuenta_enmascarada=describir_cuenta(receptor),
        )
        PayoutParte.objects.bulk_create([PayoutParte(payout=payout, parte=p) for p in partes])

    try:
        res = provider.pagar_a_tercero(
            order=payout.provider_order,
            email=receptor.user.email or settings.DEFAULT_PAGADOR_EMAIL,
            subject=f"Retiro {payout.provider_order}",
            amount_clp=monto,
            url_notify=f"{settings.PUBLIC_BASE_URL}/cobros/retiros/webhook/",
            **datos,
        )
    except PaymentProviderError as exc:
        _aplicar_estado(payout, "banking_error", {"error": str(exc)[:300]})
        raise DomainError(f"Payku no pudo procesar el retiro: {exc}") from exc

    payout.provider_payout_id = res.provider_payout_id
    payout.save(update_fields=["provider_payout_id", "updated_at"])
    _aplicar_estado(payout, res.status, res.raw_sanitized)
    registrar_auditoria(
        actor_tipo="usuario",
        actor_id=receptor.user_id,
        accion="payout",
        entidad="payout",
        entidad_id=payout.id,
        detalle={"monto": monto, "estado": payout.estado, "orden": payout.provider_order},
    )
    return payout


def verificar_payout(payout: Payout, provider: PaymentProvider | None = None) -> Payout:
    """Re-consulta a Payku: nunca se confía solo en el aviso del webhook."""
    if not payout.provider_payout_id or payout.estado not in Payout.EN_PROCESO:
        return payout
    provider = provider or get_payment_provider()
    try:
        res = provider.consultar_payout(payout.provider_payout_id)
    except PaymentProviderError as exc:
        raise DomainError(f"No se pudo consultar el retiro en Payku: {exc}") from exc
    if res.status != payout.estado:
        _aplicar_estado(payout, res.status, res.raw_sanitized)
    return payout
