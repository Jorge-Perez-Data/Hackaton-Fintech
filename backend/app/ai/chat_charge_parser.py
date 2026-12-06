import re
from pydantic import BaseModel

from app.ai.receipt_parser import detect_prompt_injection


class ChatChargeProposal(BaseModel):
    concepto: str
    monto_clp: int
    pagador_alias: str
    alerta_prompt_injection: bool = False
    alerta_detalle: str | None = None
    requiere_confirmacion_humana: bool = True


def parse_chat_charge_message(mensaje: str) -> ChatChargeProposal:
    """
    Convierte un mensaje natural tipo 'cóbrame $8.000 por el corte a Diego'
    en una propuesta estructurada. Siempre exige confirmación humana antes de cobrar.
    (Rol B puede enchufar Claude/Gemini aquí manteniendo este mismo contrato).
    """
    text = (mensaje or "").strip()
    alert = detect_prompt_injection(text)

    # Extraer monto entero CLP (ej: $8.000, 15000, $30.000)
    match_amt = re.search(r"\$?\s*(\d{1,3}(?:\.\d{3})+|\d{3,7})", text)
    if not match_amt:
        raise ValueError("No encontré un monto válido en CLP en tu mensaje (ej. 'cóbrame $8.000 por el corte').")
    monto = int(match_amt.group(1).replace(".", ""))
    if monto < 500:
        raise ValueError("El monto mínimo para generar un cobro es $500 CLP.")

    # Extraer concepto después de 'por'
    match_por = re.search(r"\bpor\s+([^,\.\n]+)", text, flags=re.IGNORECASE)
    concepto = match_por.group(1).strip() if match_por else "Cobro rápido"
    # Limpiar posible 'a Nombre' al final del concepto
    match_to_in_concept = re.search(r"\s+a\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)?)$", concepto)
    pagador = "Cliente"
    if match_to_in_concept:
        pagador = match_to_in_concept.group(1).strip()
        concepto = concepto[: match_to_in_concept.start()].strip() or "Cobro rápido"
    else:
        match_to = re.search(r"\ba\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)", text)
        if match_to:
            pagador = match_to.group(1).strip()

    return ChatChargeProposal(
        concepto=concepto[:180],
        monto_clp=monto,
        pagador_alias=pagador[:120],
        alerta_prompt_injection=alert is not None,
        alerta_detalle=alert,
        requiere_confirmacion_humana=True,
    )
