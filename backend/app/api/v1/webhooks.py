from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.domain import Parte
from app.providers.base import PaymentProvider
from app.providers.payku import get_payment_provider
from app.schemas.contracts import PaykuWebhookPayload
from app.services.cobros import verify_and_apply_parte_status


router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/payku")
async def payku_webhook(
    payload: PaykuWebhookPayload,
    db: Session = Depends(get_db),
    provider: PaymentProvider = Depends(get_payment_provider),
) -> dict:
    """
    Receptor idempotente de urlnotify de Payku.
    Regla obligatoria: nunca confía solo en el payload; re-consulta GET /api/transaction/{id}.
    """
    order_ref = payload.resolved_order
    tx_ref = payload.resolved_tx_id
    parte = db.execute(select(Parte).where(Parte.provider_order == order_ref)).scalar_one_or_none() if order_ref else None
    if not parte and tx_ref:
        parte = db.execute(select(Parte).where(Parte.provider_tx_id == tx_ref)).scalar_one_or_none()
    if not parte:
        # Responder 200 controlado para evitar tormentas de reintentos por órdenes desconocidas
        return {"received": True, "matched": False}

    if tx_ref and not parte.provider_tx_id:
        parte.provider_tx_id = tx_ref
        db.commit()

    event_key = f"payku:{order_ref or 'na'}:{tx_ref or 'na'}:{payload.status.lower()}"
    try:
        updated = await verify_and_apply_parte_status(
            db,
            parte,
            provider,
            origen="webhook",
            event_key=event_key,
        )
    except HTTPException:
        raise

    return {"received": True, "matched": True, "parte_id": updated.id, "estado": updated.estado}
