from django.urls import path
from boletas import api, views

urlpatterns = [
    path("escanear/", views.escanear_boleta_view, name="escanear"),
    # API JSON (ver boletas/api.py)
    path("api/estado/", api.estado, name="api_estado"),
    path("api/escanear/", api.escanear, name="api_escanear"),
    path("api/dividir/", api.dividir_cuenta, name="api_dividir"),
]
