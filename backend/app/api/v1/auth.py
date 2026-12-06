import re
import secrets
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    normalize_phone,
    normalize_rut,
    validate_chilean_rut,
    verify_password,
)
from app.models.domain import Usuario
from app.schemas.contracts import AuthResponse, LoginRequest, OAuthLoginRequest, RegisterRequest, UserOut


router = APIRouter(prefix="/auth", tags=["auth"])
bearer_scheme = HTTPBearer(auto_error=False)


def to_user_out(user: Usuario) -> UserOut:
    settings = get_settings()
    mode = "marketplace" if user.payku_marketplace_token and settings.payku_mode == "marketplace" else "standard"
    return UserOut(
        id=user.id,
        nombre=user.nombre,
        email=user.email,
        rut=user.rut,
        telefono=user.telefono,
        alias=user.alias,
        auth_provider=user.auth_provider,
        estado_verificacion=user.estado_verificacion,
        limite_monto_clp=user.limite_monto_clp,
        payku_mode=mode,
    )


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Usuario:
    if not creds:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Se requiere token Bearer.")
    try:
        payload = decode_access_token(creds.credentials)
        user_id = int(payload["sub"])
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido o expirado.") from exc
    user = db.get(Usuario, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario no encontrado.")
    return user


def _make_alias(nombre: str) -> str:
    slug = re.sub(r"[^a-z0-9]", "", nombre.lower())[:16] or "usuario"
    return f"{slug}{secrets.randbelow(900) + 100}"


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email_norm = payload.email.strip().lower()
    rut_norm = None
    if payload.rut:
        if not validate_chilean_rut(payload.rut):
            raise HTTPException(status_code=422, detail="RUT chileno inválido (falló validación módulo 11).")
        rut_norm = normalize_rut(payload.rut)

    phone_norm = normalize_phone(payload.telefono) if payload.telefono else None

    if db.execute(select(Usuario).where(Usuario.email == email_norm)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese correo.")

    user = Usuario(
        nombre=payload.nombre.strip(),
        email=email_norm,
        rut=rut_norm,
        telefono=phone_norm or None,
        alias=_make_alias(payload.nombre),
        password_hash=hash_password(payload.password),
        auth_provider="local",
        estado_verificacion="verificado" if rut_norm else "pendiente",
        limite_monto_clp=2_000_000 if rut_norm else 150_000,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email)
    return AuthResponse(access_token=token, user=to_user_out(user))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    raw = payload.identifier.strip()
    email_cand = raw.lower()
    rut_cand = normalize_rut(raw)
    phone_cand = normalize_phone(raw)

    conditions = [Usuario.email == email_cand]
    if rut_cand:
        conditions.append(Usuario.rut == rut_cand)
    if phone_cand:
        conditions.append(Usuario.telefono == phone_cand)

    user = db.execute(select(Usuario).where(or_(*conditions))).scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Credenciales incorrectas.")

    token = create_access_token(user.id, user.email)
    return AuthResponse(access_token=token, user=to_user_out(user))


@router.post("/oauth/{provider}", response_model=AuthResponse)
def oauth_login(provider: str, payload: OAuthLoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    """Endpoint base para SSO Google / Apple (en demo autentica o crea usuario sandbox)."""
    if provider not in ("google", "apple"):
        raise HTTPException(status_code=400, detail="Proveedor SSO no soportado (usa google o apple).")

    email_norm = (payload.email or "camila@altiro.cl").strip().lower()
    user = db.execute(select(Usuario).where(Usuario.email == email_norm)).scalar_one_or_none()
    if not user:
        nombre = (payload.nombre or f"Usuario {provider.title()}").strip()
        user = Usuario(
            nombre=nombre,
            email=email_norm,
            alias=_make_alias(nombre),
            password_hash=hash_password(secrets.token_urlsafe(24)),
            auth_provider=provider,
            estado_verificacion="verificado",
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    token = create_access_token(user.id, user.email)
    return AuthResponse(access_token=token, user=to_user_out(user))


@router.get("/me", response_model=UserOut)
def me(user: Usuario = Depends(get_current_user)) -> UserOut:
    return to_user_out(user)
