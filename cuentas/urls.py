from django.urls import path
from cuentas import views

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("login/sso/<str:provider>/", views.sso_login_view, name="sso_login"),
    path("logout/", views.logout_view, name="logout"),
    path("registro/", views.registro_view, name="registro"),
    path("receptor/", views.alta_receptor_view, name="alta_receptor"),
]
