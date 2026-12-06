from django.conf import settings
from django.shortcuts import redirect

from cuentas.pin import SESION_CREAR_PIN

# Rutas que siempre funcionan (salir, leer los documentos, pagar, webhooks, estáticos)
_BASE = ("/cuentas/logout/", "/privacidad/", "/terminos/", "/static/", "/sw.js", "/manifest.json", "/offline/",
         "/healthz", "/webhooks/", "/admin/")
LIBRES_PIN = _BASE + ("/cuentas/pin/",)
LIBRES = _BASE + ("/cuentas/consentimiento/", "/cuentas/pin/", "/p/", "/c/", "/u/")


class CrearPinMiddleware:
    """Cuentas que entraron con su contraseña antigua: deben crear su PIN antes de usar la app."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (getattr(request, "user", None) is not None and request.user.is_authenticated
                and request.session.get(SESION_CREAR_PIN) and not request.path.startswith(LIBRES_PIN)):
            return redirect("cuentas:crear_pin")
        return self.get_response(request)


class ConsentimientoMiddleware:
    """Si cambió la versión de términos o privacidad, pide aceptarla antes de seguir usando la app.
    Va después de CrearPinMiddleware: primero el PIN, después los términos."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if (settings.EXIGIR_CONSENTIMIENTO and user is not None and user.is_authenticated
                and not request.path.startswith(LIBRES)):
            from cuentas.legal import pendientes

            if pendientes(user):
                if request.headers.get("Accept", "").startswith("application/json") or request.method != "GET":
                    from django.http import JsonResponse
                    return JsonResponse({"error": "Debes aceptar los términos vigentes."}, status=403)
                return redirect(f"/cuentas/consentimiento/?next={request.path}")
        return self.get_response(request)
