from django.urls import path
from boletas import views

urlpatterns = [
    path("escanear/", views.escanear_boleta_view, name="escanear"),
]
