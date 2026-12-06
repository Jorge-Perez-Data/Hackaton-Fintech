from django.http import HttpResponse
from django.conf import settings
from django.contrib import admin
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.urls import include, path

from cuentas import views_legal as legal_views

admin.site.site_header = f"{settings.APP_NAME} — Administración"
admin.site.site_title = settings.APP_NAME
admin.site.index_title = f"Panel de {settings.APP_NAME}"


def root_redirect(request):
    if request.user.is_authenticated:
        return redirect("cobros:lista")
    return redirect("cuentas:login")


def service_worker_view(request):
    """El service worker se sirve desde la raíz para que controle toda la app."""
    from pathlib import Path

    resp = HttpResponse((Path(settings.BASE_DIR) / "static" / "sw.js").read_bytes(), content_type="application/javascript")
    resp["Cache-Control"] = "no-cache"
    return resp


def offline_view(request):
    return render(request, "offline.html", {"hide_nav": True})


def manifest_view(request):
    return JsonResponse(
        {
            "name": f"{settings.APP_NAME} — {settings.APP_TAGLINE}",
            "short_name": settings.APP_NAME,
            "id": "/cobros/",
            "start_url": "/cobros/",
            "scope": "/",
            "display": "standalone",
            "orientation": "portrait",
            "background_color": "#F7F8FA",
            "theme_color": "#F7F8FA",
            "lang": "es-CL",
            "icons": [
                {"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
                {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
                {"src": "/static/icons/icon-512-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
            ],
        }
    )


urlpatterns = [
    path("healthz", lambda r: HttpResponse("ok", content_type="text/plain"), name="healthz"),
    path("admin/", admin.site.urls),
    path("manifest.json", manifest_view, name="manifest"),
    path("sw.js", service_worker_view, name="service_worker"),
    path("offline/", offline_view, name="offline"),
    path("", root_redirect, name="root"),
    path("privacidad/", legal_views.privacidad_view, name="legal_privacidad"),
    path("terminos/", legal_views.terminos_view, name="legal_terminos"),
    path("api/v1/", include(("cobros.api_urls", "api"), namespace="api")),
    path("cuentas/", include(("cuentas.urls", "cuentas"), namespace="cuentas")),
    path("cobros/", include(("cobros.urls", "cobros"), namespace="cobros")),
    path("asistente/", include(("asistente.urls", "asistente"), namespace="asistente")),
    path("boletas/", include(("boletas.urls", "boletas"), namespace="boletas")),
    path("", include(("publico.urls", "publico"), namespace="publico")),
]
