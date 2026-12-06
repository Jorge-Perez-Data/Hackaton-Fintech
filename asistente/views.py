import json

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseBadRequest, JsonResponse, StreamingHttpResponse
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
        data = json.loads(request.body or b"{}")
        mensaje = str(data.get("message", "")).strip()
        voz = data.get("voz") if data.get("voz") in client.VOCES else None
    except (ValueError, AttributeError):
        return HttpResponseBadRequest("JSON inválido")
    if not mensaje or len(mensaje) > 1000:
        return HttpResponseBadRequest("Mensaje vacío o muy largo")
    if not client.configurado():
        return HttpResponseBadRequest("Asistente no configurado")
    receptor = _get_receptor(request.user)
    # Un hilo de conversación por receptor y día (lo arma el chatbot a partir de user_id)
    resp = StreamingHttpResponse(client.stream(mensaje, f"sdpay-{receptor.alias}", voz), content_type="text/event-stream")
    resp["Cache-Control"] = "no-cache"
    resp["X-Accel-Buffering"] = "no"
    return resp


@login_required
@require_POST
def asistente_transcribir_view(request):
    """Nota de voz del micrófono → texto. El audio no se guarda."""
    f = request.FILES.get("audio")
    if not client.configurado():
        return JsonResponse({"error": "El asistente no está conectado."}, status=503)
    if not f or not f.size:
        return JsonResponse({"error": "No llegó audio."}, status=422)
    if f.size > client.MAX_AUDIO_BYTES:
        return JsonResponse({"error": "El audio es muy largo (máx. 10 MB)."}, status=413)
    try:
        texto = client.transcribir(f.read(), f.name or "voz.webm", f.content_type or "audio/webm")
    except client.ChatbotError as exc:
        return JsonResponse({"error": str(exc)}, status=502)
    return JsonResponse({"texto": texto})
