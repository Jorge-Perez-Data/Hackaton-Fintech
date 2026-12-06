from django.urls import path

from asistente import views

urlpatterns = [
    path("", views.asistente_view, name="chat"),
    path("stream/", views.asistente_stream_view, name="stream"),
    path("transcribir/", views.asistente_transcribir_view, name="transcribir"),
]
