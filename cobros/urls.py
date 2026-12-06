from django.urls import path
from cobros import views, views_contactos

urlpatterns = [
    path("", views.lista_cobros_view, name="lista"),
    path("nuevo/", views.crear_cobro_view, name="crear"),
    path("contactos/", views_contactos.contactos_view, name="contactos"),
    path("contactos/<int:contacto_id>/", views_contactos.contacto_editar_view, name="contacto_editar"),
    path("mi-plata/", views.mi_plata_view, name="mi_plata"),
    path("retiros/", views.retirar_view, name="retirar"),
    path("retiros/webhook/", views.payout_webhook_view, name="payout_webhook"),
    path("<int:solicitud_id>/", views.detalle_cobro_view, name="detalle"),
    path("<int:solicitud_id>/estado/", views.estado_cobro_json, name="estado_json"),
    path("<int:solicitud_id>/cancelar/", views.cancelar_cobro_view, name="cancelar"),
    path("<int:solicitud_id>/verificar/", views.verificar_cobro_manual_view, name="verificar_manual"),
    # Endpoints JSON para MCP
    path("api/mcp/cobros/", views.mcp_cobros_api, name="mcp_cobros"),
    path("api/mcp/cobros/<int:solicitud_id>/confirmar/", views.mcp_confirmar_cobro_api, name="mcp_confirmar"),
]
