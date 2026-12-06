from django.http import HttpResponse
from django.conf import settings
from django.contrib import admin
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import include, path

admin.site.site_header = f"{settings.APP_NAME} — Administración"
admin.site.site_title = settings.APP_NAME
admin.site.index_title = f"Panel de {settings.APP_NAME}"


def root_redirect(request):
    if request.user.is_authenticated:
        return redirect("cobros:lista")
    return redirect("cuentas:login")


def manifest_view(request):
    return JsonResponse(
        {
            "name": f"{settings.APP_NAME} — {settings.APP_TAGLINE}",
            "short_name": settings.APP_NAME,
            "start_url": "/cobros/",
            "display": "standalone",
            "background_color": "#F7F8FA",
            "theme_color": "#1D4ED8",
            "lang": "es-CL",
        }
    )


urlpatterns = [
    path("healthz", lambda r: HttpResponse("ok", content_type="text/plain"), name="healthz"),
    path("admin/", admin.site.urls),
    path("manifest.json", manifest_view, name="manifest"),
    path("", root_redirect, name="root"),
    path("cuentas/", include(("cuentas.urls", "cuentas"), namespace="cuentas")),
    path("cobros/", include(("cobros.urls", "cobros"), namespace="cobros")),
    path("asistente/", include(("asistente.urls", "asistente"), namespace="asistente")),
    path("boletas/", include(("boletas.urls", "boletas"), namespace="boletas")),
    path("", include(("publico.urls", "publico"), namespace="publico")),
]
