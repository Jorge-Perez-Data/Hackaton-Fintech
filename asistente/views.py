import json

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseBadRequest, StreamingHttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from asistente import client
from cobros.views import _get_receptor

SUGERENCIAS = [
    "¿Cuánta plata tengo en mi wallet?",
    "¿Cuánto vendí esta semana?",
    "¿Cuántos pagos se rechazaron?",
    "¿Cuáles fueron mis últimos 5 movimientos?",
]


@login_required
def asistente_view(request):
    receptor = _get_receptor(request.user)
    return render(request, "asistente/chat.html", {
        "receptor": receptor, "configurado": client.configurado(), "sugerencias": SUGERENCIAS, "active_tab": "asistente",
    })


@login_required
@require_POST
def asistente_stream_view(request):
    try:
        mensaje = str(json.loads(request.body or b"{}").get("message", "")).strip()
    except ValueError:
        return HttpResponseBadRequest("JSON inválido")
    if not mensaje or len(mensaje) > 1000:
        return HttpResponseBadRequest("Mensaje vacío o muy largo")
    if not client.configurado():
        return HttpResponseBadRequest("Asistente no configurado")
    receptor = _get_receptor(request.user)
    # Un hilo de conversación por receptor y día (lo arma el chatbot a partir de user_id)
    resp = StreamingHttpResponse(client.stream(mensaje, f"sdpay-{receptor.alias}"), content_type="text/event-stream")
    resp["Cache-Control"] = "no-cache"
    resp["X-Accel-Buffering"] = "no"
    return resp
