from django.urls import path
from cobros import views, views_contactos

urlpatterns = [
    path("", views.lista_cobros_view, name="lista"),
    path("nuevo/", views.crear_cobro_view, name="crear"),
    path("contactos/", views_contactos.contactos_view, name="contactos"),
    path("contactos/<int:contacto_id>/", views_contactos.contacto_editar_view, name="contacto_editar"),
    path("avisos/suscripcion/", views.push_suscripcion_view, name="push_suscripcion"),
    path("mi-plata/", views.mi_plata_view, name="mi_plata"),
    path("retiros/", views.retirar_view, name="retirar"),
    path("retiros/webhook/", views.payout_webhook_view, name="payout_webhook"),
    path("<int:solicitud_id>/", views.detalle_cobro_view, name="detalle"),
    path("<int:solicitud_id>/estado/", views.estado_cobro_json, name="estado_json"),
    path("<int:solicitud_id>/editar/", views.editar_cobro_view, name="editar"),
    path("<int:solicitud_id>/confirmar/", views.confirmar_propuesta_view, name="confirmar"),
    path("<int:solicitud_id>/cancelar/", views.cancelar_cobro_view, name="cancelar"),
    path("<int:solicitud_id>/partes/<int:parte_id>/anular/", views.anular_pago_view, name="anular_pago"),
    path("<int:solicitud_id>/verificar/", views.verificar_cobro_manual_view, name="verificar_manual"),
]
