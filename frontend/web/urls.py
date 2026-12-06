from django.urls import path
from web import views

urlpatterns = [
    path("login", views.login_view, name="login"),
    path("login/sso/<str:provider>", views.sso_login_view, name="sso_login"),
    path("logout", views.logout_view, name="logout"),
    path("registro", views.register_view, name="register"),
    path("", views.home_view, name="home"),
    path("cobros/nuevo", views.create_charge_view, name="create_charge"),
    path("cobros/boleta", views.scan_receipt_view, name="scan_receipt"),
    path("cobros/<int:solicitud_id>", views.charge_detail_view, name="charge_detail"),
    path("cobros/<int:solicitud_id>/estado-partial", views.charge_status_partial, name="charge_status_partial"),
    path("cobros/<int:solicitud_id>/verificar", views.verify_charge_view, name="verify_charge"),
    path("p/<str:public_token>", views.payer_public_view, name="payer_public"),
    path("u/<str:alias>", views.fixed_qr_view, name="fixed_qr"),
    path("pago/retorno", views.payment_return_view, name="payment_return"),
    path("sim/payku/<str:tx_id>", views.payku_simulator_view, name="payku_simulator"),
    path("mi-plata", views.insights_view, name="insights"),
]
