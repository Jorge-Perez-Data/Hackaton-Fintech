from django.conf import settings
from django.shortcuts import redirect

# Rutas que funcionan sin haber aceptado la versión vigente (salir, leer los documentos, pagar, webhooks)
LIBRES = ("/cuentas/consentimiento/", "/cuentas/logout/", "/privacidad/", "/terminos/", "/static/", "/sw.js",
          "/manifest.json", "/offline/", "/healthz", "/webhooks/", "/p/", "/c/", "/u/", "/admin/")


class ConsentimientoMiddleware:
    """Si cambió la versión de términos o privacidad, pide aceptarla antes de seguir usando la app."""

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
