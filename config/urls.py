from django.contrib import admin
from django.shortcuts import redirect
from django.urls import include, path


def root_redirect(request):
    if request.user.is_authenticated:
        return redirect("cobros:lista")
    return redirect("cuentas:login")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("", root_redirect, name="root"),
    path("cuentas/", include(("cuentas.urls", "cuentas"), namespace="cuentas")),
    path("cobros/", include(("cobros.urls", "cobros"), namespace="cobros")),
    path("boletas/", include(("boletas.urls", "boletas"), namespace="boletas")),
    path("", include(("publico.urls", "publico"), namespace="publico")),
]
