import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.security import sign_public_token
from app.models.domain import EventoPago, ItemBoleta, Parte, SolicitudCobro, Usuario
from app.providers.base import PaymentProvider, PaymentProviderError
from app.schemas.contracts import (
    CobroCreate,
    CobroOut,
    ItemOut,
    ParteOut,
    PublicPagarRequest,
    PublicPagarResponse,
)


def _gen_code() -> str:
    return f"ALT-{datetime.now(timezone.utc).year}-{secrets.randbelow(9000) + 1000}"


def serialize_cobro(sol: SolicitudCobro) -> CobroOut:
    settings = get_settings()
    paid_total = sum(p.monto_clp for p in sol.partes if p.estado == "pagada")
    pending_total = max(0, sol.monto_total_clp - paid_total)
    return CobroOut(
        id=sol.id,
        codigo=sol.codigo,
        receptor_nombre=sol.receptor.nombre if sol.receptor else "Receptor",
        modo=sol.modo,
        concepto=sol.concepto,
        categoria=sol.categoria,
        subtotal_clp=sol.subtotal_clp,
        propina_clp=sol.propina_clp,
        monto_total_clp=sol.monto_total_clp,
        monto_pagado_clp=paid_total,
        monto_pendiente_clp=pending_total,
        estado=sol.estado,
        public_token=sol.public_token,
        public_pay_url=f"{settings.public_frontend_url.rstrip('/')}/p/{sol.public_token}",
        expires_at=sol.expires_at,
        created_at=sol.created_at,
        partes=[
            ParteOut(
                id=p.id,
                pagador_alias=p.pagador_alias,
                pagador_email=p.pagador_email,
                monto_clp=p.monto_clp,
                estado=p.estado,
                provider_order=p.provider_order,
                provider_tx_id=p.provider_tx_id,
                payment_url=p.payment_url,
                medio_pago=p.medio_pago,
                paid_at=p.paid_at,
            )
            for p in sol.partes
        ],
        items=[
            ItemOut(
                id=it.id,
                descripcion=it.descripcion,
                monto_clp=it.monto_clp,
                estado=it.estado,
                parte_id=it.parte_id,
            )
            for it in sol.items
        ],
    )


def load_solicitud(db: Session, solicitud_id: int) -> SolicitudCobro | None:
    stmt = (
        select(SolicitudCobro)
        .where(SolicitudCobro.id == solicitud_id)
        .options(
            selectinload(SolicitudCobro.receptor),
            selectinload(SolicitudCobro.partes),
            selectinload(SolicitudCobro.items),
        )
    )
    return db.execute(stmt).scalar_one_or_none()


def load_solicitud_by_token(db: Session, public_token: str) -> SolicitudCobro | None:
    stmt = (
        select(SolicitudCobro)
        .where(SolicitudCobro.public_token == public_token)
        .options(
            selectinload(SolicitudCobro.receptor),
            selectinload(SolicitudCobro.partes),
            selectinload(SolicitudCobro.items),
        )
    )
    return db.execute(stmt).scalar_one_or_none()


def create_solicitud(db: Session, receptor: Usuario, payload: CobroCreate) -> SolicitudCobro:
    settings = get_settings()
    if payload.idempotency_key:
        existing = db.execute(
            select(SolicitudCobro)
            .where(SolicitudCobro.idempotency_key == payload.idempotency_key)
            .options(
                selectinload(SolicitudCobro.receptor),
                selectinload(SolicitudCobro.partes),
                selectinload(SolicitudCobro.items),
            )
        ).scalar_one_or_none()
        if existing:
            return existing

    # Calcular montos determinísticamente en enteros CLP
    if payload.modo == "receipt":
        if not payload.items:
            raise HTTPException(status_code=422, detail="El modo boleta requiere al menos un ítem.")
        subtotal = sum(i.monto_clp for i in payload.items)
    else:
        if not payload.monto_total_clp:
            raise HTTPException(status_code=422, detail="Debes indicar monto_total_clp.")
        subtotal = payload.monto_total_clp

    propina = round(subtotal * 0.10) if payload.incluir_propina_10 else 0
    total = subtotal + propina
    max_allowed = min(settings.max_single_charge_clp, receptor.limite_monto_clp)
    if total > max_allowed:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Bloqueado por límite antifraude: el monto ${total:,} supera el tope actual de tu cuenta "
                f"(${max_allowed:,} CLP)."
            ).replace(",", "."),
        )

    code = _gen_code()
    token = sign_public_token(code)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=payload.minutos_vencimiento)

    sol = SolicitudCobro(
        codigo=code,
        receptor_id=receptor.id,
        modo=payload.modo,
        concepto=payload.concepto.strip(),
        categoria=payload.categoria.strip() or "general",
        subtotal_clp=subtotal,
        propina_clp=propina,
        monto_total_clp=total,
        estado=payload.estado_inicial,
        public_token=token,
        idempotency_key=payload.idempotency_key,
        expires_at=expires_at,
    )
    db.add(sol)
    db.flush()

    if payload.modo == "receipt":
        for item in payload.items:
            db.add(
                ItemBoleta(
                    solicitud_id=sol.id,
                    descripcion=item.descripcion.strip(),
                    monto_clp=item.monto_clp,
                    estado="disponible",
                )
            )
    elif payload.modo == "equal":
        count = max(2, len(payload.partes) or payload.cantidad_pagadores)
        base_share = total // count
        remainder = total - (base_share * count)
        for idx in range(count):
            p_in = payload.partes[idx] if idx < len(payload.partes) else None
            amt = base_share + (remainder if idx == count - 1 else 0)
            db.add(
                Parte(
                    solicitud_id=sol.id,
                    pagador_alias=p_in.pagador_alias if p_in else f"Persona {idx + 1}",
                    pagador_email=p_in.pagador_email if p_in else f"pagador{idx + 1}@altiro.cl",
                    monto_clp=amt,
                    estado="pendiente",
                )
            )
    else:
        p_in = payload.partes[0] if payload.partes else None
        db.add(
            Parte(
                solicitud_id=sol.id,
                pagador_alias=p_in.pagador_alias if p_in else "Cliente",
                pagador_email=p_in.pagador_email if p_in else "cliente@altiro.cl",
                monto_clp=total,
                estado="pendiente",
            )
        )

    db.commit()
    return load_solicitud(db, sol.id)  # type: ignore[return-value]


async def initiate_public_payment(
    db: Session,
    sol: SolicitudCobro,
    req: PublicPagarRequest,
    provider: PaymentProvider,
) -> PublicPagarResponse:
    settings = get_settings()
    if sol.estado in ("cancelada", "vencida", "pagada", "reembolsada"):
        raise HTTPException(status_code=409, detail=f"La solicitud no acepta pagos (estado: {sol.estado}).")
    if sol.estado == "propuesta":
        raise HTTPException(status_code=409, detail="La solicitud aún requiere confirmación del receptor.")

    parte: Parte | None = None
    locked_items: list[ItemBoleta] = []

    if sol.modo == "receipt":
        if not req.item_ids:
            raise HTTPException(status_code=422, detail="Selecciona al menos un ítem de la boleta.")
        stmt = (
            select(ItemBoleta)
            .where(ItemBoleta.solicitud_id == sol.id, ItemBoleta.id.in_(req.item_ids))
            .with_for_update()
        )
        locked_items = list(db.execute(stmt).scalars().all())
        if len(locked_items) != len(set(req.item_ids)):
            raise HTTPException(status_code=404, detail="Uno o más ítems no pertenecen a esta boleta.")
        unavailable = [i.descripcion for i in locked_items if i.estado != "disponible"]
        if unavailable:
            raise HTTPException(status_code=409, detail=f"Ítems ya reservados o pagados: {', '.join(unavailable)}")

        sub = sum(i.monto_clp for i in locked_items)
        tip = round(sub * 0.10) if req.incluir_propina_10 else 0
        amount = sub + tip
        parte = Parte(
            solicitud_id=sol.id,
            pagador_alias=req.pagador_alias.strip(),
            pagador_email=req.pagador_email.strip(),
            monto_clp=amount,
            estado="iniciada",
            provider_name=provider.name,
        )
        db.add(parte)
        db.flush()
        for it in locked_items:
            it.estado = "reservado"
            it.parte_id = parte.id
    else:
        if req.parte_id:
            parte = db.execute(
                select(Parte).where(Parte.id == req.parte_id, Parte.solicitud_id == sol.id).with_for_update()
            ).scalar_one_or_none()
        else:
            parte = db.execute(
                select(Parte)
                .where(Parte.solicitud_id == sol.id, Parte.estado.in_(("pendiente", "rechazada")))
                .with_for_update()
            ).scalars().first()
        if not parte:
            raise HTTPException(status_code=409, detail="No hay partes pendientes disponibles en esta solicitud.")
        if parte.estado == "pagada":
            raise HTTPException(status_code=409, detail="Esta parte ya fue pagada.")
        parte.pagador_alias = req.pagador_alias.strip() or parte.pagador_alias
        parte.pagador_email = req.pagador_email.strip() or parte.pagador_email
        parte.estado = "iniciada"

    order_code = f"{sol.codigo}-P{parte.id}-{secrets.token_hex(2).upper()}"
    parte.provider_order = order_code

    urlreturn = f"{settings.public_frontend_url.rstrip('/')}/pago/retorno?parte_id={parte.id}"
    urlnotify = f"{settings.public_backend_url.rstrip('/')}/api/v1/webhooks/payku"

    try:
        charge = await provider.crear_cobro(
            order=order_code,
            order_ext=sol.codigo,
            email=parte.pagador_email,
            subject=f"{sol.concepto} ({parte.pagador_alias})",
            amount_clp=parte.monto_clp,
            urlreturn=urlreturn,
            urlnotify=urlnotify,
            expires_at=sol.expires_at,
            payment_method=req.payment_method,
            marketplace_token=sol.receptor.payku_marketplace_token if sol.receptor else None,
        )
    except PaymentProviderError as exc:
        # Liberar ítems si falló la creación en Payku
        for it in locked_items:
            it.estado = "disponible"
            it.parte_id = None
        parte.estado = "rechazada"
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    parte.provider_tx_id = charge.provider_tx_id
    parte.payment_url = charge.payment_url
    db.commit()

    return PublicPagarResponse(
        parte_id=parte.id,
        monto_clp=parte.monto_clp,
        provider_order=order_code,
        provider_tx_id=charge.provider_tx_id,
        payment_url=charge.payment_url,
        simulator_mode=charge.simulator_mode,
    )


def _recalculate_solicitud_status(db: Session, sol: SolicitudCobro) -> None:
    partes = list(db.execute(select(Parte).where(Parte.solicitud_id == sol.id)).scalars().all())
    paid_sum = sum(p.monto_clp for p in partes if p.estado == "pagada")
    if sol.modo == "receipt":
        items = list(db.execute(select(ItemBoleta).where(ItemBoleta.solicitud_id == sol.id)).scalars().all())
        if items and all(i.estado == "pagado" for i in items):
            sol.estado = "pagada"
        elif any(i.estado == "pagado" for i in items):
            sol.estado = "parcial"
    else:
        if paid_sum >= sol.monto_total_clp and paid_sum > 0:
            sol.estado = "pagada"
        elif paid_sum > 0:
            sol.estado = "parcial"


async def verify_and_apply_parte_status(
    db: Session,
    parte: Parte,
    provider: PaymentProvider,
    *,
    origen: str,
    event_key: str | None = None,
) -> Parte:
    """Re-consulta al proveedor y aplica la transición de forma atómica e idempotente."""
    if event_key:
        dup = db.execute(select(EventoPago).where(EventoPago.provider_event_key == event_key)).scalar_one_or_none()
        if dup:
            return parte

    if not parte.provider_tx_id:
        return parte

    # Lock de la fila antes de mutar
    locked_parte = db.execute(select(Parte).where(Parte.id == parte.id).with_for_update()).scalar_one()
    if locked_parte.estado == "pagada":
        return locked_parte

    status_res = await provider.consultar_estado(locked_parte.provider_tx_id)
    reported = status_res.status.lower()

    db.add(
        EventoPago(
            parte_id=locked_parte.id,
            origen=origen,
            provider_event_key=event_key,
            estado_reportado=reported,
            payload_sanitizado=status_res.raw_sanitized or {},
        )
    )

    items = list(db.execute(select(ItemBoleta).where(ItemBoleta.parte_id == locked_parte.id)).scalars().all())
    if reported == "success":
        if status_res.amount_clp is not None and status_res.amount_clp != locked_parte.monto_clp:
            raise HTTPException(status_code=400, detail="Discrepancia de monto entre Payku y el cobro interno.")
        locked_parte.estado = "pagada"
        locked_parte.medio_pago = status_res.payment_method or "payku"
        locked_parte.paid_at = datetime.now(timezone.utc)
        for it in items:
            it.estado = "pagado"
    elif reported in ("failed", "rejected"):
        locked_parte.estado = "rechazada"
        for it in items:
            it.estado = "disponible"
            it.parte_id = None

    sol = db.execute(select(SolicitudCobro).where(SolicitudCobro.id == locked_parte.solicitud_id).with_for_update()).scalar_one()
    _recalculate_solicitud_status(db, sol)
    db.commit()
    db.refresh(locked_parte)
    return locked_parte
