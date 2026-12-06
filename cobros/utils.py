import hashlib
import hmac
import io
import re
import secrets

import segno
from django.conf import settings


BANCOS_CHILE = [
    ("BancoEstado", "BancoEstado"),
    ("Banco de Chile", "Banco de Chile"),
    ("Santander", "Banco Santander"),
    ("BCI", "BCI"),
    ("Scotiabank", "Scotiabank"),
    ("Itau", "Banco Itaú"),
    ("Banco Falabella", "Banco Falabella"),
    ("BICE", "Banco BICE"),
    ("Mach", "MACH (BCI)"),
    ("Tenpo", "Tenpo"),
]

# Código SBIF que exige Payku PayOut (accountbank_sbif), según GET /api/banks?currency=clp
BANCO_SBIF = {
    "BancoEstado": "0012",
    "Banco de Chile": "0001",
    "Santander": "0037",
    "BCI": "0016",
    "Scotiabank": "0014",
    "Itau": "0039",
    "Banco Falabella": "0051",
    "BICE": "0028",
    "Mach": "0016",
    "Tenpo": "730",
}

# accountbank_type de Payku: 1 corriente, 2 vista/RUT, 3 ahorro
TIPO_CUENTA_PAYKU = {"Cuenta Corriente": 1, "Cuenta Vista": 2, "CuentaRUT": 2, "Cuenta de Ahorro": 3}

TIPOS_CUENTA = [
    ("CuentaRUT", "CuentaRUT"),
    ("Cuenta Vista", "Cuenta Vista"),
    ("Cuenta Corriente", "Cuenta Corriente"),
    ("Cuenta de Ahorro", "Cuenta de Ahorro"),
]


def normalize_rut(raw: str) -> str:
    clean = re.sub(r"[^0-9kK]", "", raw or "").upper()
    if len(clean) < 2:
        return clean
    return f"{clean[:-1]}-{clean[-1]}"


def validate_chilean_rut(raw: str) -> bool:
    clean = re.sub(r"[^0-9kK]", "", raw or "").upper()
    if not re.fullmatch(r"\d{7,8}[0-9K]", clean):
        return False
    body, dv = clean[:-1], clean[-1]
    total = 0
    mult = 2
    for ch in reversed(body):
        total += int(ch) * mult
        mult = 2 if mult == 7 else mult + 1
    rem = 11 - (total % 11)
    expected = "0" if rem == 11 else "K" if rem == 10 else str(rem)
    return dv == expected


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 9 and digits.startswith("9"):
        return f"+56{digits}"
    if len(digits) == 11 and digits.startswith("569"):
        return f"+{digits}"
    return f"+{digits}" if digits else ""


def generate_public_token(codigo: str) -> str:
    sig = hmac.new(
        settings.QR_HMAC_SECRET.encode("utf-8"),
        codigo.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:12]
    return f"{codigo.lower()}-{sig}"


def verify_public_token(token: str) -> bool:
    if "-" not in token:
        return False
    code_lower = token.rsplit("-", 1)[0]
    expected = generate_public_token(code_lower.upper())
    return hmac.compare_digest(token.lower(), expected.lower())


def generate_codigo() -> str:
    return f"{settings.APP_CODE_PREFIX}-2026-{secrets.randbelow(9000) + 1000}"


def make_qr_svg(url: str) -> str:
    buf = io.BytesIO()
    qr = segno.make(url, error="m")
    # omitsize: viewBox sin ancho/alto fijos, así el QR escala y queda centrado en su contenedor
    qr.save(buf, kind="svg", xmldecl=False, scale=5, border=2, dark="#0F172A", omitsize=True)
    return buf.getvalue().decode("utf-8")


def whatsapp_link(texto: str, telefono: str = "") -> str:
    """Link wa.me gratuito: abre WhatsApp con el mensaje escrito (no usa la API de Meta)."""
    from urllib.parse import quote

    digitos = re.sub(r"[^0-9]", "", telefono or "")
    return f"https://wa.me/{digitos}?text={quote(texto)}"


# --- Comprobante: enlace firmado (no se puede adivinar cambiando un número) ---
def comprobante_token(parte_id: int) -> str:
    from django.core import signing
    return signing.dumps(int(parte_id), salt="sdpay.comprobante", compress=True)


def leer_comprobante_token(token: str) -> int | None:
    from django.core import signing
    try:
        return int(signing.loads(token, salt="sdpay.comprobante", max_age=60 * 60 * 24 * 365))
    except (signing.BadSignature, TypeError, ValueError):
        return None


def comprobante_url(parte_id: int) -> str:
    from django.conf import settings
    return f"{settings.PUBLIC_BASE_URL}/c/{comprobante_token(parte_id)}/"
