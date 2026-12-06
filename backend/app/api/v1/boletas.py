from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.ai.receipt_parser import scan_receipt_image
from app.api.v1.auth import get_current_user
from app.models.domain import Usuario
from app.schemas.contracts import ReceiptScanResponse


router = APIRouter(prefix="/boletas", tags=["ocr-boletas"])


@router.post("/escanear", response_model=ReceiptScanResponse)
async def escanear_boleta(
    file: UploadFile = File(...),
    _: Usuario = Depends(get_current_user),
) -> ReceiptScanResponse:
    """Dueño: Rol OCR. Extrae ítems, subtotal y propina 10% con validación matemática."""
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
