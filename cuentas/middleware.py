from django.shortcuts import redirect

from cuentas.pin import SESION_CREAR_PIN

LIBRES = ("/cuentas/pin/", "/cuentas/logout/", "/static/", "/sw.js", "/manifest.json", "/offline/", "/healthz",
          "/webhooks/", "/admin/")


class CrearPinMiddleware:
    """Cuentas que entraron con su contraseña antigua: deben crear su PIN antes de usar la app."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (getattr(request, "user", None) is not None and request.user.is_authenticated
                and request.session.get(SESION_CREAR_PIN) and not request.path.startswith(LIBRES)):
            return redirect("cuentas:crear_pin")
        return self.get_response(request)
