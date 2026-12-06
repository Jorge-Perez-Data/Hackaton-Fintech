from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy
from cuentas import views
from cuentas.pin import SetPinForm

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("login/sso/<str:provider>/", views.sso_login_view, name="sso_login"),
    path("logout/", views.logout_view, name="logout"),
    path("registro/", views.registro_view, name="registro"),
    path("receptor/", views.alta_receptor_view, name="alta_receptor"),
    path("pin/", views.crear_pin_view, name="crear_pin"),
    path("huella/opciones/", views.huella_opciones_view, name="huella_opciones"),
    path("huella/entrar/", views.huella_entrar_view, name="huella_entrar"),
    path("huella/registro/opciones/", views.huella_registro_opciones_view, name="huella_registro_opciones"),
    path("huella/registro/", views.huella_registro_view, name="huella_registro"),
    path("huella/<int:pk>/borrar/", views.huella_borrar_view, name="huella_borrar"),
    # Recuperar contraseña (flujo estándar de Django: enlace de un solo uso, vence en PASSWORD_RESET_TIMEOUT)
    path("clave/olvide/", auth_views.PasswordResetView.as_view(
        template_name="cuentas/clave_olvide.html",
        email_template_name="cuentas/email_clave.txt",
        subject_template_name="cuentas/email_clave_asunto.txt",
        success_url=reverse_lazy("cuentas:clave_enviada"),
        extra_context={"hide_nav": True},
    ), name="clave_olvide"),
    path("clave/enviada/", auth_views.PasswordResetDoneView.as_view(
        template_name="cuentas/clave_enviada.html", extra_context={"hide_nav": True}), name="clave_enviada"),
    path("clave/nueva/<uidb64>/<token>/", auth_views.PasswordResetConfirmView.as_view(
        template_name="cuentas/clave_nueva.html", success_url=reverse_lazy("cuentas:clave_lista"), form_class=SetPinForm,
        extra_context={"hide_nav": True}), name="clave_nueva"),
    path("clave/lista/", auth_views.PasswordResetCompleteView.as_view(
        template_name="cuentas/clave_lista.html", extra_context={"hide_nav": True}), name="clave_lista"),
]
