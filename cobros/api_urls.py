from django.urls import path

from cobros import api

urlpatterns = [
    path("yo/", api.yo_view, name="yo"),
    path("contactos/", api.contactos_view, name="contactos"),
    path("boletas/escanear/", api.escanear_view, name="escanear"),
    path("cobros/", api.cobros_view, name="cobros"),
    path("cobros/dividir-boleta/", api.dividir_boleta_view, name="dividir_boleta"),
    path("cobros/<int:solicitud_id>/", api.cobro_view, name="cobro"),
    path("cobros/<int:solicitud_id>/cancelar/", api.cancelar_view, name="cancelar"),
]
