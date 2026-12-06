from django.urls import path

from asistente import views

urlpatterns = [
    path("", views.asistente_view, name="chat"),
    path("stream/", views.asistente_stream_view, name="stream"),
    path("boleta/", views.asistente_boleta_view, name="boleta"),
    path("transcribir/", views.asistente_transcribir_view, name="transcribir"),
]
