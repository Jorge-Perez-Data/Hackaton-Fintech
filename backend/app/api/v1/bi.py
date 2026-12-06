from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.domain import Usuario
from app.schemas.contracts import BIResumenResponse, ClienteBI, ReporteIngresosResponse
from app.services.bi import compute_bi_clientes, compute_bi_resumen
from app.services.seed import reset_demo_data


router = APIRouter(tags=["bi"])


@router.get("/bi/resumen", response_model=BIResumenResponse)
def bi_resumen(
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BIResumenResponse:
    return compute_bi_resumen(db, user.id)


@router.get("/bi/reporte-ingresos", response_model=ReporteIngresosResponse)
def reporte_ingresos(
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReporteIngresosResponse:
    """Comprobante de ingresos del vendedor basado solo en cobros verificados (útil para crédito o arriendo)."""
    resumen = compute_bi_resumen(db, user.id)
    comision_pct = 1.0
    comision = round(resumen.total_cobrado_clp * (comision_pct / 100.0))
    neto = max(0, resumen.total_cobrado_clp - comision)
    periodo = datetime.now(timezone.utc).strftime("%Y-%m")
    return ReporteIngresosResponse(
        titular=user.nombre,
        rut=user.rut,
        periodo=periodo,
        cantidad_cobros_verificados=resumen.cantidad_pagos,
        total_bruto_clp=resumen.total_cobrado_clp,
        comision_plataforma_pct=comision_pct,
        comision_estimada_clp=comision,
        total_neto_vendedor_clp=neto,
        nota_privacidad="Calculado exclusivamente con cobros conciliados de AlTiro sobre Payku, sin acceso a cuentas ni cartolas bancarias.",
    )


@router.get("/bi/clientes", response_model=list[ClienteBI])
def bi_clientes(
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ClienteBI]:
    return compute_bi_clientes(db, user.id)


@router.post("/demo/reset")
def demo_reset(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    if settings.app_env == "production":
        raise HTTPException(status_code=403, detail="Reset deshabilitado en producción.")
    reset_demo_data(db)
    return {"status": "ok", "message": "Datos demo reiniciados."}
