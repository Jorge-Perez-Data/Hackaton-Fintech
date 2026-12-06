import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import get_settings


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


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt, expected_hex = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except ValueError:
        return False


def create_access_token(user_id: int, email: str, expires_hours: int = 24) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=expires_hours)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret_key, algorithms=["HS256"])


def sign_public_token(request_code: str) -> str:
    settings = get_settings()
    sig = hmac.new(
        settings.qr_hmac_secret.encode("utf-8"),
        request_code.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:12]
    return f"{request_code.lower()}-{sig}"


def verify_public_token(token: str) -> str | None:
    if "-" not in token:
        return None
    parts = token.rsplit("-", 1)
    if len(parts) != 2:
        return None
    code_lower, provided_sig = parts
    expected = sign_public_token(code_lower.upper())
    if hmac.compare_digest(token.lower(), expected.lower()):
        return code_lower.upper()
    return None
