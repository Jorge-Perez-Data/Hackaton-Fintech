from django.urls import path
from publico import views

urlpatterns = [
    path("p/<str:token_publico>/", views.pagar_por_token_view, name="pagar_token"),
    path("p/<str:token_publico>", views.pagar_por_token_view),
    path("u/<str:alias>/", views.qr_fijo_receptor_view, name="qr_fijo"),
    path("pago/retorno/", views.pago_retorno_view, name="retorno"),
    path("c/<str:token>/", views.comprobante_view, name="comprobante"),
    path("sim/payku/<str:tx_id>/", views.payku_simulator_view, name="payku_simulator"),
    path("webhooks/payku/", views.payku_webhook_view, name="payku_webhook"),
]
