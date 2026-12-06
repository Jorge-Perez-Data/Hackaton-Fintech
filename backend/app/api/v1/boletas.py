from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.ai.chat_charge_parser import ChatChargeProposal, parse_chat_charge_message
from app.ai.receipt_parser import scan_receipt_image
from app.api.v1.auth import get_current_user
from app.models.domain import Usuario
from app.schemas.contracts import ChatInterpretRequest, ReceiptScanResponse


router = APIRouter(tags=["ia"])


@router.post("/boletas/escanear", response_model=ReceiptScanResponse)
async def escanear_boleta(
    file: UploadFile = File(...),
    _: Usuario = Depends(get_current_user),
) -> ReceiptScanResponse:
    data = await file.read()
    if not data:
        raise HTTPException(status_code=422, detail="El archivo de boleta está vacío.")
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="La imagen supera el límite de 10 MB.")
    try:
        return await scan_receipt_image(
            image_bytes=data,
            content_type=file.content_type or "image/jpeg",
            filename=file.filename or "boleta.jpg",
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/agente/interpretar", response_model=ChatChargeProposal)
def interpretar_cobro_chat(
    payload: ChatInterpretRequest,
    _: Usuario = Depends(get_current_user),
) -> ChatChargeProposal:
    """Interpreta lenguaje natural ('cóbrame $8.000 por el corte') sin emitir el cobro aún."""
    try:
        return parse_chat_charge_message(payload.mensaje)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
