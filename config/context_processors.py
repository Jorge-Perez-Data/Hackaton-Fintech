from django.conf import settings


def branding(request):
    """Expone el nombre y branding centralizado en todos los templates Django."""
    return {
        "APP_NAME": settings.APP_NAME,
        "APP_INITIALS": settings.APP_INITIALS,
        "APP_LOGO": getattr(settings, "APP_LOGO", ""),
        "APP_TAGLINE": settings.APP_TAGLINE,
        "APP_SUBTITLE": settings.APP_SUBTITLE,
        "APP_SLUG": settings.APP_SLUG,
        "APP_DOMAIN": settings.APP_DOMAIN,
        # Credenciales demo solo en desarrollo: nunca precargarlas en una URL pública
        "DEMO_USER_EMAIL": settings.DEMO_USER_EMAIL if settings.DEBUG else "",
        "DEMO_USER_PASSWORD": settings.DEMO_USER_PASSWORD if settings.DEBUG else "",
        # IS_SANDBOX: true mientras apuntemos al ambiente de pruebas de Payku (ya no se muestra como badge)
        "VAPID_PUBLIC_KEY": settings.VAPID_PUBLIC_KEY,
        "IS_SANDBOX": "des.payku.cl" in settings.PAYKU_BASE_URL or not settings.PAYKU_PUBLIC_TOKEN,
    }
