from collections import defaultdict
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.domain import Parte, SolicitudCobro
from app.schemas.contracts import BIResumenResponse, ClienteBI, HoraVenta, TopConcepto


SANTIAGO_TZ = ZoneInfo("America/Santiago")


def compute_bi_resumen(db: Session, receptor_id: int) -> BIResumenResponse:
    sols = list(
        db.execute(
            select(SolicitudCobro)
            .where(SolicitudCobro.receptor_id == receptor_id)
            .options(selectinload(SolicitudCobro.partes))
        )
        .scalars()
        .all()
    )

    total_cobrado = 0
    total_pendiente = 0
    pagos_completados: list[Parte] = []
    por_hora: dict[str, list[int]] = defaultdict(list)
    por_concepto: dict[str, list[int]] = defaultdict(list)
    tiempos_pago: list[int] = []

    for sol in sols:
        sol_paid = 0
        for p in sol.partes:
            if p.estado == "pagada":
                sol_paid += p.monto_clp
                pagos_completados.append(p)
                paid_dt = p.paid_at or p.created_at
                hour_label = f"{paid_dt.astimezone(SANTIAGO_TZ).hour:02d}h"
                por_hora[hour_label].append(p.monto_clp)
                por_concepto[sol.concepto].append(p.monto_clp)
                if p.paid_at and p.created_at:
                    delta = int((p.paid_at - p.created_at).total_seconds())
                    if delta >= 0:
                        tiempos_pago.append(delta)
        total_cobrado += sol_paid
        if sol.estado in ("pendiente", "parcial"):
            total_pendiente += max(0, sol.monto_total_clp - sol_paid)

    cantidad_pagos = len(pagos_completados)
    ticket_promedio = round(total_cobrado / cantidad_pagos) if cantidad_pagos else 0
    tiempo_promedio = round(sum(tiempos_pago) / len(tiempos_pago)) if tiempos_pago else 0

    ventas_hora = [
        HoraVenta(hora=h, total_clp=sum(vals), cantidad=len(vals))
        for h, vals in sorted(por_hora.items())
    ]
    top_conceptos = sorted(
        [TopConcepto(concepto=c, total_clp=sum(vals), cantidad=len(vals)) for c, vals in por_concepto.items()],
        key=lambda x: x.total_clp,
        reverse=True,
    )[:5]

    return BIResumenResponse(
        total_cobrado_clp=total_cobrado,
        total_pendiente_clp=total_pendiente,
        cantidad_pagos=cantidad_pagos,
        ticket_promedio_clp=ticket_promedio,
        tiempo_promedio_pago_seg=tiempo_promedio,
        ventas_por_hora=ventas_hora,
        top_conceptos=top_conceptos,
    )


def compute_bi_clientes(db: Session, receptor_id: int) -> list[ClienteBI]:
    stmt = (
        select(Parte)
        .join(SolicitudCobro, Parte.solicitud_id == SolicitudCobro.id)
        .where(SolicitudCobro.receptor_id == receptor_id)
    )
    partes = list(db.execute(stmt).scalars().all())
    agg: dict[str, dict] = {}
    for p in partes:
        key = p.pagador_email.lower()
        row = agg.setdefault(
            key,
            {
                "pagador_alias": p.pagador_alias,
                "pagador_email": p.pagador_email,
                "total_pagado_clp": 0,
                "pagos_completados": 0,
                "pagos_pendientes": 0,
            },
        )
        if p.estado == "pagada":
            row["total_pagado_clp"] += p.monto_clp
            row["pagos_completados"] += 1
        elif p.estado in ("pendiente", "iniciada"):
            row["pagos_pendientes"] += 1

    return sorted(
        [ClienteBI(**v) for v in agg.values()],
        key=lambda c: (c.total_pagado_clp, c.pagos_completados),
        reverse=True,
    )
