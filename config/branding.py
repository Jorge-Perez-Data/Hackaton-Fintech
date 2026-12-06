"""
Fuente única de verdad del nombre y marca del proyecto.

Para cambiar el nombre de la aplicación en TODOS lados (HTML, títulos, logo,
PWA manifest, Django Admin, códigos de cobro, correos demo),
edita solo APP_NAME aquí (o define APP_NAME en tu archivo .env).
"""

import os
import re


def derive_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "", (name or "app").lower())
    return slug or "app"


def derive_initials(name: str) -> str:
    words = [w for w in re.split(r"[\s\-_]+", (name or "").strip()) if w]
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    caps = "".join(ch for ch in (name or "") if ch.isupper())
    if len(caps) >= 2:
        return caps[:2]
    clean = re.sub(r"[^A-Za-z0-9]", "", name or "AP")
    return (clean[:2] or "AP").upper()


def derive_code_prefix(name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]", "", name or "APP").upper()
    return clean[:3] or "APP"


# ============================================================================
# ÚNICO LUGAR DONDE DEFINIR EL NOMBRE DEL PROYECTO
# ============================================================================
APP_NAME: str = os.environ.get("APP_NAME", "SD Pay").strip() or "SD Pay"
APP_TAGLINE: str = os.environ.get("APP_TAGLINE", "Cobros y Pagos").strip()
APP_SUBTITLE: str = os.environ.get("APP_SUBTITLE", "Cobros sobre Payku").strip()

# Valores derivados automáticamente desde APP_NAME (opcionalmente sobreescribibles en .env)
APP_SLUG: str = os.environ.get("APP_SLUG", "").strip() or derive_slug(APP_NAME)
APP_INITIALS: str = os.environ.get("APP_INITIALS", "").strip() or ("SD" if APP_NAME == "SD Pay" else derive_initials(APP_NAME))
APP_CODE_PREFIX: str = os.environ.get("APP_CODE_PREFIX", "").strip() or derive_code_prefix(APP_NAME)
APP_DOMAIN: str = os.environ.get("APP_DOMAIN", "").strip() or f"{APP_SLUG}.cl"

# Correos de respaldo / usuario demo derivados del dominio
DEFAULT_PAGADOR_EMAIL: str = f"pagador@{APP_DOMAIN}"
DEFAULT_CLIENTE_EMAIL: str = f"cliente@{APP_DOMAIN}"
DEMO_USER_EMAIL: str = os.environ.get("DEMO_USER_EMAIL", "").strip() or f"camila@{APP_DOMAIN}"
DEMO_USER_PIN: str = os.environ.get("DEMO_USER_PIN", "").strip() or "482916"  # PIN de 6 dígitos del usuario demo

# Logo: archivo dentro de static/ (ej. "brand/logo.svg"). Vacío = se muestran las iniciales.
# Ver static/brand/LEEME.txt para cambiar logo e íconos de la app instalada.
APP_LOGO: str = os.environ.get("APP_LOGO", "brand/logo-simbolo.png" if APP_NAME == "SD Pay" else "").strip()
