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
    parte = db.execute(select(Parte).where(Parte.provider_order == payload.order)).scalar_one_or_none()
    if not parte and payload.transaction_id:
        parte = db.execute(select(Parte).where(Parte.provider_tx_id == payload.transaction_id)).scalar_one_or_none()
    if not parte:
        # Responder 200 controlado para evitar tormentas de reintentos por órdenes desconocidas
        return {"received": True, "matched": False}

    if payload.transaction_id and not parte.provider_tx_id:
        parte.provider_tx_id = payload.transaction_id
        db.commit()

    event_key = f"payku:{payload.order}:{payload.transaction_id or 'na'}:{payload.status.lower()}"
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
