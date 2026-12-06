from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.security import verify_public_token
from app.models.domain import Parte, SolicitudCobro, Usuario
from app.providers.base import PaymentProvider
from app.providers.payku import PaykuAdapter, get_payment_provider
from app.schemas.contracts import CobroCreate, CobroOut, ParteOut, PublicPagarRequest, PublicPagarResponse
from app.services.cobros import (
    create_solicitud,
    initiate_public_payment,
    load_solicitud_by_token,
    serialize_cobro,
    verify_and_apply_parte_status,
)


router = APIRouter(tags=["publico"])


@router.get("/publico/cobros/{public_token}", response_model=CobroOut)
def ver_cobro_publico(public_token: str, db: Session = Depends(get_db)) -> CobroOut:
    if not verify_public_token(public_token):
        raise HTTPException(status_code=400, detail="Token de cobro inválido o adulterado.")
    sol = load_solicitud_by_token(db, public_token)
    if not sol:
        raise HTTPException(status_code=404, detail="Cobro no encontrado.")
    return serialize_cobro(sol)


@router.post("/publico/cobros/{public_token}/pagar", response_model=PublicPagarResponse)
async def pagar_cobro_publico(
    public_token: str,
    payload: PublicPagarRequest,
    db: Session = Depends(get_db),
    provider: PaymentProvider = Depends(get_payment_provider),
) -> PublicPagarResponse:
    if not verify_public_token(public_token):
        raise HTTPException(status_code=400, detail="Token de cobro inválido o adulterado.")
    sol = load_solicitud_by_token(db, public_token)
    if not sol:
        raise HTTPException(status_code=404, detail="Cobro no encontrado.")
    return await initiate_public_payment(db, sol, payload, provider)


@router.get("/publico/receptor/{alias}")
def ver_receptor_qr_fijo(alias: str, db: Session = Depends(get_db)) -> dict:
    user = db.execute(select(Usuario).where(Usuario.alias == alias.lower())).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Receptor no encontrado.")
    open_sol = db.execute(
        select(SolicitudCobro)
        .where(SolicitudCobro.receptor_id == user.id, SolicitudCobro.estado.in_(("pendiente", "parcial")))
        .options(selectinload(SolicitudCobro.receptor), selectinload(SolicitudCobro.partes), selectinload(SolicitudCobro.items))
        .order_by(SolicitudCobro.created_at.desc())
    ).scalars().first()
    return {
        "alias": user.alias,
        "nombre": user.nombre,
        "verificado": user.estado_verificacion == "verificado",
        "cobro_abierto": serialize_cobro(open_sol) if open_sol else None,
    }


@router.post("/publico/receptor/{alias}/pagar", response_model=PublicPagarResponse)
async def pagar_qr_fijo(
    alias: str,
    payload: PublicPagarRequest,
    db: Session = Depends(get_db),
    provider: PaymentProvider = Depends(get_payment_provider),
) -> PublicPagarResponse:
    if not payload.monto_libre_clp:
        raise HTTPException(status_code=422, detail="Debes indicar monto_libre_clp para pagar en QR fijo.")
    user = db.execute(select(Usuario).where(Usuario.alias == alias.lower())).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Receptor no encontrado.")
    sol = create_solicitud(
        db,
        user,
        CobroCreate(
            modo="single",
            concepto=f"Pago QR fijo a {user.nombre}",
            categoria="qr_fijo",
            monto_total_clp=payload.monto_libre_clp,
        ),
    )
    return await initiate_public_payment(db, sol, payload, provider)


@router.get("/partes/{parte_id}/estado", response_model=ParteOut)
async def consultar_estado_parte(
    parte_id: int,
    db: Session = Depends(get_db),
    provider: PaymentProvider = Depends(get_payment_provider),
) -> ParteOut:
    parte = db.get(Parte, parte_id)
    if not parte:
        raise HTTPException(status_code=404, detail="Parte no encontrada.")
    if parte.estado == "iniciada" and parte.provider_tx_id:
        parte = await verify_and_apply_parte_status(db, parte, provider, origen="polling")
    return ParteOut(
        id=parte.id,
        pagador_alias=parte.pagador_alias,
        pagador_email=parte.pagador_email,
        monto_clp=parte.monto_clp,
        estado=parte.estado,
        provider_order=parte.provider_order,
        provider_tx_id=parte.provider_tx_id,
        payment_url=parte.payment_url,
        medio_pago=parte.medio_pago,
        paid_at=parte.paid_at,
    )


@router.post("/sim/payku/{tx_id}/complete")
async def completar_pago_simulado(
    tx_id: str,
    outcome: str = "success",
    method: str = "Visa 4051 (Sandbox)",
    db: Session = Depends(get_db),
    provider: PaymentProvider = Depends(get_payment_provider),
) -> dict:
    """Endpoint auxiliar SOLO para el simulador local cuando PAYKU_PUBLIC_TOKEN está vacío."""
    if not tx_id.startswith("sim_"):
        raise HTTPException(status_code=400, detail="Solo válido para transacciones del simulador local.")
    rec = PaykuAdapter.simulator_set_status(tx_id, "success" if outcome == "success" else "failed", method)
    if not rec:
        raise HTTPException(status_code=404, detail="Transacción simulada no encontrada.")
    parte = db.execute(select(Parte).where(Parte.provider_tx_id == tx_id)).scalar_one_or_none()
    if not parte:
        raise HTTPException(status_code=404, detail="Parte asociada no encontrada.")
    event_key = f"sim:{tx_id}:{outcome}"
    updated = await verify_and_apply_parte_status(db, parte, provider, origen="webhook", event_key=event_key)
    return {"parte_id": updated.id, "estado": updated.estado, "solicitud_id": updated.solicitud_id}
