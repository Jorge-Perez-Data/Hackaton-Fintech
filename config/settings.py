import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

from config.branding import (  # noqa: E402
    APP_CODE_PREFIX,
    APP_DOMAIN,
    APP_INITIALS,
    APP_LOGO,
    APP_NAME,
    APP_SLUG,
    APP_SUBTITLE,
    APP_TAGLINE,
    DEFAULT_CLIENTE_EMAIL,
    DEFAULT_PAGADOR_EMAIL,
    DEMO_USER_EMAIL,
    DEMO_USER_PIN,
)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", f"django-insecure-{APP_SLUG}-dev-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "true").lower() == "true"
ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if h.strip()
]

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("CSRF_TRUSTED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000").split(",")
    if origin.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Apps del proyecto
    "cobros",
    "cuentas",
    "publico",
    "boletas",
    "asistente",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "cuentas.middleware.CrearPinMiddleware",
    "cuentas.middleware.ConsentimientoMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "config.context_processors.branding",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Base de datos: PostgreSQL/Supabase si DATABASE_URL está definido, sino SQLite local
_db_url = os.environ.get("DATABASE_URL", "").strip()
if _db_url.startswith(("postgres://", "postgresql://")):
    _u = urlparse(_db_url)
    _db_options = {}
    if "supabase.co" in (_u.hostname or "") or "supabase.com" in (_u.hostname or "") or "sslmode=require" in (_u.query or ""):
        _db_options["sslmode"] = "require"
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": _u.path.lstrip("/") or "postgres",
            "USER": unquote(_u.username or ""),
            "PASSWORD": unquote(_u.password or ""),
            "HOST": _u.hostname or "localhost",
            "PORT": str(_u.port or 5432),
            "CONN_MAX_AGE": 60,
            "OPTIONS": _db_options,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTHENTICATION_BACKENDS = [
    "cuentas.backends.EmailRutPhoneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 6}},
]

LOGIN_URL = "/cuentas/login/"
LOGIN_REDIRECT_URL = "/cobros/"
LOGOUT_REDIRECT_URL = "/cuentas/login/"

LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# --- Producción (Cloud Run): HTTPS llega por el proxy de Google ---
DJANGO_SECURE = os.environ.get("DJANGO_SECURE", "false").lower() == "true"
if DJANGO_SECURE:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r"^healthz/?$"]
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 3600
    SECURE_CONTENT_TYPE_NOSNIFF = True
    _inseguros = [n for n, v in (
        ("DJANGO_SECRET_KEY", SECRET_KEY), ("QR_HMAC_SECRET", os.environ.get("QR_HMAC_SECRET", "")),
    ) if not v or "change-me" in v or "cambia-est" in v or "insecure" in v]
    if DEBUG or _inseguros:
        from django.core.exceptions import ImproperlyConfigured
        raise ImproperlyConfigured(f"Producción sin configurar: DJANGO_DEBUG=false y define {', '.join(_inseguros) or 'DEBUG'}.")

# --- Configuración del proyecto ---
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
QR_HMAC_SECRET = os.environ.get("QR_HMAC_SECRET", "dev-qr-hmac-secret-change-me")

# Supabase REST API (las credenciales viven exclusivamente en .env)
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_SECRET_KEY = os.environ.get("SUPABASE_SECRET_KEY", "").strip()
SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY", "").strip()
_running_tests = "test" in sys.argv
SUPABASE_SYNC_ENABLED = (
    os.environ.get("SUPABASE_SYNC_ENABLED", "false" if _running_tests else "true").strip().lower() == "true"
)

# Payku Sandbox (solo sandbox en hackathon)
PAYKU_BASE_URL = os.environ.get("PAYKU_BASE_URL", "https://des.payku.cl/api").rstrip("/")
PAYKU_PUBLIC_TOKEN = os.environ.get("PAYKU_PUBLIC_TOKEN", "").strip()
PAYKU_PRIVATE_TOKEN = os.environ.get("PAYKU_PRIVATE_TOKEN", "").strip()
# Por defecto NO se simula: sin token, los cobros fallan en vez de inventar pagos
PAYKU_ALLOW_SANDBOX_SIMULATOR = os.environ.get("PAYKU_ALLOW_SANDBOX_SIMULATOR", "false").lower() == "true"
PAYKU_MODE = os.environ.get("PAYKU_MODE", "standard").strip().lower()
PAYKU_DEFAULT_PAYMENT = int(os.environ.get("PAYKU_DEFAULT_PAYMENT", "99"))

# Correo (recuperar contraseña y avisos de pago). Sin EMAIL_HOST, los correos se escriben en la consola.
# Brevo (gratis, 300/día): EMAIL_HOST=smtp-relay.brevo.com, EMAIL_HOST_USER=<login SMTP>,
# EMAIL_HOST_PASSWORD=<clave SMTP>, DEFAULT_FROM_EMAIL="SD Pay <correo-verificado-en-brevo>"
EMAIL_HOST = os.environ.get("EMAIL_HOST", "").strip()
if EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "true").lower() == "true"
    EMAIL_TIMEOUT = 10
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", f"{APP_NAME} <no-responder@{APP_DOMAIN}>")
PASSWORD_RESET_TIMEOUT = 60 * 60  # 1 hora

# Documentos legales. Al cambiar el texto de términos o privacidad, subir la versión:
# a quienes aceptaron una versión anterior se les pide aceptar de nuevo al entrar.
LEGAL_VERSION_TERMINOS = "2026-12-06"
LEGAL_VERSION_PRIVACIDAD = "2026-12-06"
# Valores genéricos para la hackatón (proyecto de demostración). En producción real: razón social y RUT del responsable.
LEGAL_RESPONSABLE = os.environ.get("LEGAL_RESPONSABLE", "").strip() or f"Equipo {APP_NAME} · proyecto de demostración Hack Infra Futuro 2026"
LEGAL_CORREO_PRIVACIDAD = os.environ.get("LEGAL_CORREO_PRIVACIDAD", "").strip() or f"privacidad@{APP_DOMAIN}"
# En los tests se apaga por defecto para no exigir la aceptación en cada login; tiene tests propios
EXIGIR_CONSENTIMIENTO = os.environ.get("EXIGIR_CONSENTIMIENTO", "false" if "test" in sys.argv[1:2] else "true").lower() == "true"

# Notificaciones push (Web Push). Sin claves, el botón de avisos no aparece.
VAPID_PUBLIC_KEY = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
VAPID_PRIVATE_KEY = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
VAPID_CONTACT = os.environ.get("VAPID_CONTACT", f"mailto:soporte@{APP_DOMAIN}").strip()

# OCR: microservicio externo (repo de Javier). SD Pay solo lo consume.
OCR_API_URL = os.environ.get("OCR_API_URL", "").strip().rstrip("/")  # p. ej. https://ocr.../boletas/api
# Auth igual al chatbot: client credentials -> JWT. Por defecto, las mismas credenciales del chatbot.
OCR_AUTH_URL = os.environ.get("OCR_AUTH_URL", "").strip()  # vacío = {origen de OCR_API_URL}/api/v1/auth/token
OCR_CLIENT_ID = os.environ.get("OCR_CLIENT_ID", "").strip()
OCR_CLIENT_SECRET = os.environ.get("OCR_CLIENT_SECRET", "").strip()
OCR_API_TOKEN = os.environ.get("OCR_API_TOKEN", "").strip()  # solo para versiones antiguas del servicio (token fijo)

# Chatbot "Habla con tu cuenta" (servicio externo: github.com/SirCodak/hackaton_Chatbot)
CHATBOT_API_URL = os.environ.get("CHATBOT_API_URL", "").rstrip("/")  # ej. http://127.0.0.1:8001/api/v1
CHATBOT_CLIENT_ID = os.environ.get("CHATBOT_CLIENT_ID", "")
CHATBOT_CLIENT_SECRET = os.environ.get("CHATBOT_CLIENT_SECRET", "")

MAX_SINGLE_CHARGE_CLP = 5_000_000

# OCR: si no tiene credenciales propias, usa las del chatbot (el equipo comparte AUTH_CLIENT_ID/SECRET)
OCR_CLIENT_ID = OCR_CLIENT_ID or CHATBOT_CLIENT_ID
OCR_CLIENT_SECRET = OCR_CLIENT_SECRET or CHATBOT_CLIENT_SECRET
