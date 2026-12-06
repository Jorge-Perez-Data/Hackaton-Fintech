from fastapi import APIRouter, Depends, HTTPException

from app.ai.chat_charge_parser import ChatChargeProposal, parse_chat_charge_message
from app.api.v1.auth import get_current_user
from app.models.domain import Usuario
from app.schemas.contracts import ChatInterpretRequest


router = APIRouter(prefix="/agente", tags=["agente-mcp"])


@router.post("/interpretar", response_model=ChatChargeProposal)
def interpretar_cobro_chat(
    payload: ChatInterpretRequest,
    _: Usuario = Depends(get_current_user),
) -> ChatChargeProposal:
    """Interpreta lenguaje natural ('cóbrame $8.000 por el corte') sin emitir el cobro aún."""
    try:
        return parse_chat_charge_message(payload.mensaje)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
