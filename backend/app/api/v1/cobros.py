from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.v1.auth import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.domain import EventoPago, SolicitudCobro, Usuario
from app.providers.base import PaymentProvider
from app.providers.payku import get_payment_provider
from app.schemas.contracts import CobroCreate, CobroOut, RecordatorioResponse
from app.services.cobros import create_solicitud, load_solicitud, serialize_cobro, verify_and_apply_parte_status


router = APIRouter(prefix="/cobros", tags=["cobros"])


@router.post("", response_model=CobroOut, status_code=201)
def crear_cobro(
    payload: CobroCreate,
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CobroOut:
    sol = create_solicitud(db, user, payload)
    return serialize_cobro(sol)


@router.get("", response_model=list[CobroOut])
def listar_cobros(
    estado: str | None = Query(default=None),
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CobroOut]:
    stmt = (
        select(SolicitudCobro)
        .where(SolicitudCobro.receptor_id == user.id)
        .options(
            selectinload(SolicitudCobro.receptor),
            selectinload(SolicitudCobro.partes),
            selectinload(SolicitudCobro.items),
        )
        .order_by(SolicitudCobro.created_at.desc())
    )
    if estado:
        stmt = stmt.where(SolicitudCobro.estado == estado)
    sols = list(db.execute(stmt).scalars().all())
    return [serialize_cobro(s) for s in sols]


@router.get("/{solicitud_id}", response_model=CobroOut)
def obtener_cobro(
    solicitud_id: int,
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CobroOut:
    sol = load_solicitud(db, solicitud_id)
    if not sol or sol.receptor_id != user.id:
        raise HTTPException(status_code=404, detail="Solicitud de cobro no encontrada.")
    return serialize_cobro(sol)


@router.post("/{solicitud_id}/confirmar", response_model=CobroOut)
def confirmar_propuesta(
    solicitud_id: int,
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CobroOut:
    """Paso 2 del flujo MCP / Agente: confirmación humana obligatoria antes de habilitar cobro."""
    sol = load_solicitud(db, solicitud_id)
    if not sol or sol.receptor_id != user.id:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada.")
    if sol.estado != "propuesta":
        raise HTTPException(status_code=409, detail=f"La solicitud ya está en estado '{sol.estado}'.")
    sol.estado = "pendiente"
    db.add(
        EventoPago(
            origen="mcp",
            estado_reportado="confirmada_humano",
            payload_sanitizado={"solicitud_id": sol.id, "codigo": sol.codigo},
        )
    )
    db.commit()
    return serialize_cobro(load_solicitud(db, sol.id))  # type: ignore[arg-type]


@router.post("/{solicitud_id}/cancelar", response_model=CobroOut)
def cancelar_cobro(
    solicitud_id: int,
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CobroOut:
    sol = load_solicitud(db, solicitud_id)
    if not sol or sol.receptor_id != user.id:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada.")
    if sol.estado == "pagada":
        raise HTTPException(status_code=409, detail="No se puede cancelar un cobro ya pagado.")
    sol.estado = "cancelada"
    db.commit()
    return serialize_cobro(load_solicitud(db, sol.id))  # type: ignore[arg-type]


@router.post("/{solicitud_id}/verificar", response_model=CobroOut)
async def verificar_estados_payku(
    solicitud_id: int,
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
    provider: PaymentProvider = Depends(get_payment_provider),
) -> CobroOut:
    """Plan B (polling): re-consulta el estado real en Payku para todas las partes abiertas."""
    sol = load_solicitud(db, solicitud_id)
    if not sol or sol.receptor_id != user.id:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada.")
    for parte in sol.partes:
        if parte.provider_tx_id and parte.estado in ("iniciada", "pendiente"):
            await verify_and_apply_parte_status(db, parte, provider, origen="polling")
    return serialize_cobro(load_solicitud(db, sol.id))  # type: ignore[arg-type]


@router.post("/{solicitud_id}/recordatorio", response_model=RecordatorioResponse)
def generar_recordatorio(
    solicitud_id: int,
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecordatorioResponse:
    sol = load_solicitud(db, solicitud_id)
    if not sol or sol.receptor_id != user.id:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada.")
    out = serialize_cobro(sol)
    settings = get_settings()
    link = f"{settings.public_frontend_url.rstrip('/')}/p/{sol.public_token}"
    msg = (
        f"Hola! Quedan ${out.monto_pendiente_clp:,} pendientes de \"{sol.concepto}\". "
        f"Puedes pagar al tiro sin datos bancarios aquí: {link}"
    ).replace(",", ".")
    return RecordatorioResponse(
        solicitud_codigo=sol.codigo,
        monto_pendiente_clp=out.monto_pendiente_clp,
        mensaje_sugerido=msg,
        link_pago=link,
        requiere_envio_humano=True,
    )
