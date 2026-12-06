import re
import json

from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from cobros.models import Parte, Receptor, SolicitudCobro
from cobros.providers.payku import PaykuAdapter
from cobros.services import DomainError, crear_solicitud_cobro, vencer_si_corresponde, iniciar_pago_publico, verificar_y_aplicar_estado_parte
from cobros.utils import comprobante_token, leer_comprobante_token, make_qr_svg, verify_public_token, whatsapp_link


def pagar_por_token_view(request, token_publico: str):
    if not verify_public_token(token_publico):
        return render(request, "publico/error.html", {"error": "Link o QR inválido o adulterado.", "hide_nav": True}, status=400)

    cobro = get_object_or_404(
        SolicitudCobro.objects.select_related("receptor__user").prefetch_related("partes", "items"),
        token_publico=token_publico,
    )
    vencer_si_corresponde(cobro)

    if request.method == "POST":
        alias = request.POST.get("pagador_alias", "Pagador").strip() or "Pagador"
        email = request.POST.get("pagador_email", settings.DEFAULT_PAGADOR_EMAIL).strip() or settings.DEFAULT_PAGADOR_EMAIL
        item_ids = [int(x) for x in request.POST.getlist("item_ids") if x.isdigit()]
        incluir_propina = request.POST.get("incluir_propina_10") == "on"
        parte_id = request.POST.get("parte_id", "")
        try:
            parte = iniciar_pago_publico(
                solicitud=cobro,
                pagador_alias=alias,
                pagador_email=email,
                item_ids=item_ids,
                incluir_propina_10=incluir_propina,
                parte_id=int(parte_id) if parte_id.isdigit() else None,
            )
            return redirect(parte.payment_url)
        except DomainError as exc:
            messages.error(request, str(exc))

    sel = request.GET.get("parte", "")
    return render(request, "publico/pagar.html", {"cobro": cobro, "hide_nav": True, "parte_sel": int(sel) if sel.isdigit() else None})


MONTOS_RAPIDOS = (1000, 5000, 10000, 20000)


def qr_fijo_receptor_view(request, alias: str):
    """
    QR fijo del receptor. Quien lo escanea elige el monto, escribe su nombre (y si quiere, el motivo
    y su correo) y paga en Payku. El dueño, al abrir su propio link, ve el QR para mostrarlo.
    """
    receptor = get_object_or_404(Receptor.objects.select_related("user"), alias=alias.lower())
    tope = min(settings.MAX_SINGLE_CHARGE_CLP, receptor.limite_monto_clp)
    es_dueno = request.user.is_authenticated and request.user.id == receptor.user_id and request.GET.get("vista") != "pagador"
    form = {}
    if request.method == "POST":
        form = request.POST
        nombre = re.sub(r"\s+", " ", request.POST.get("pagador_alias", "")).strip()[:60]
        motivo = re.sub(r"\s+", " ", request.POST.get("motivo", "")).strip()[:80]
        email = request.POST.get("pagador_email", "").strip()[:120]
        try:
            monto = int(re.sub(r"[^0-9]", "", request.POST.get("monto_clp") or "") or 0)
            if not receptor.perfil_completo:
                raise DomainError(f"@{receptor.alias} todavía no puede recibir pagos.")
            if len(nombre) < 2:
                raise DomainError("Escribe tu nombre para que sepan quién pagó.")
            if monto < 500:
                raise DomainError("El monto mínimo es $500.")
            if monto > tope:
                raise DomainError(f"El monto máximo es ${tope:,}.".replace(",", "."))
            sol = crear_solicitud_cobro(
                receptor=receptor,
                concepto=motivo or f"Pago de {nombre}",
                modo="single",
                monto_total_clp=monto,
                categoria="qr_fijo",
            )
            parte = iniciar_pago_publico(solicitud=sol, pagador_alias=nombre,
                                         pagador_email=email or settings.DEFAULT_CLIENTE_EMAIL)
            return redirect(parte.payment_url)
        except (ValueError, DomainError) as exc:
            messages.error(request, str(exc))

    url = request.build_absolute_uri(request.path)
    return render(request, "publico/qr_fijo.html", {
        "receptor": receptor, "es_dueno": es_dueno, "qr_svg": make_qr_svg(url) if es_dueno else "",
        "qr_url": url, "tope": tope, "montos_rapidos": [m for m in MONTOS_RAPIDOS if m <= tope], "form": form,
        "hide_nav": True,
    })


def comprobante_view(request, token: str):
    """Resultado del pago y comprobante. El enlace va firmado: no se puede llegar a otro pago cambiando un número."""
    parte_id = leer_comprobante_token(token)
    parte = Parte.objects.select_related("solicitud__receptor").filter(pk=parte_id).first() if parte_id else None
    if parte and parte.estado == "iniciada" and parte.provider_tx_id:
        try:
            parte = verificar_y_aplicar_estado_parte(parte, origen="polling")
        except DomainError:
            pass
    ctx = {"parte": parte, "hide_nav": True}
    if parte and parte.estado == "pagada":
        url = request.build_absolute_uri()
        ctx["comprobante_url"] = url
        ctx["whatsapp_comprobante"] = whatsapp_link(
            f"Pagué {parte.monto_clp:,} a @{parte.solicitud.receptor.alias} por «{parte.solicitud.concepto}». Comprobante: {url}".replace(",", ".")
        )
    return render(request, "publico/retorno.html", ctx)


def pago_retorno_view(request):
    """Ruta antigua (?parte_id=): ya no muestra pagos por número correlativo."""
    return render(request, "publico/retorno.html", {"parte": None, "hide_nav": True})


def payku_simulator_view(request, tx_id: str):
    """Checkout simulado SOLO cuando no hay PAYKU_PUBLIC_TOKEN en .env."""
    order = request.GET.get("order", "")
    amount = request.GET.get("amount", "0")
    if request.method == "POST":
        outcome = request.POST.get("outcome", "success")
        method = request.POST.get("method", "Visa 4051 (Sandbox)")
        PaykuAdapter.simulator_set_status(tx_id, "success" if outcome == "success" else "failed", method)
        parte = Parte.objects.filter(provider_tx_id=tx_id).first()
        if parte:
            verificar_y_aplicar_estado_parte(parte, origen="webhook", event_key=f"sim:{tx_id}:{outcome}")
            return redirect(f"/c/{comprobante_token(parte.id)}/")
        return redirect("/pago/retorno/")
    return render(
        request,
        "publico/payku_simulator.html",
        {"tx_id": tx_id, "order": order, "amount": amount, "hide_nav": True},
    )


@csrf_exempt
@require_http_methods(["POST"])
def payku_webhook_view(request):
    """
    Webhook idempotente de Payku (/webhooks/payku/).
    Acepta formato urlnotify (order/transaction_id) y callback alternativo (ordencompra/id_transaction).
    Siempre re-consulta GET /api/transaction/{id} antes de marcar pagada.
    """
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except Exception:
        return JsonResponse({"detail": "JSON inválido"}, status=400)

    order_ref = str(payload.get("order") or payload.get("ordencompra") or "").strip()
    tx_ref = str(payload.get("transaction_id") or payload.get("id_transaction") or "").strip()
    status_reported = str(payload.get("status") or "").lower()

    parte = Parte.objects.filter(provider_order=order_ref).first() if order_ref else None
    if not parte and tx_ref:
        parte = Parte.objects.filter(provider_tx_id=tx_ref).first()
    if not parte:
        return JsonResponse({"received": True, "matched": False})

    if tx_ref and not parte.provider_tx_id:
        parte.provider_tx_id = tx_ref
        parte.save(update_fields=["provider_tx_id"])

    event_key = f"payku:{order_ref or 'na'}:{tx_ref or 'na'}:{status_reported}"
    updated = verificar_y_aplicar_estado_parte(parte, origen="webhook", event_key=event_key)
    return JsonResponse({"received": True, "matched": True, "parte_id": updated.id, "estado": updated.estado})
