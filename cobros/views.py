import json

import httpx
import re
from collections import defaultdict
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from cobros.models import EventoPago, Parte, Receptor, SolicitudCobro
from cobros.services import DomainError, cancelar_solicitud, crear_solicitud_cobro, verificar_y_aplicar_estado_parte
from cobros.supabase_sync import get_saldo_receptor, registrar_auditoria, sync_solicitud_cobro
from cobros.utils import make_qr_svg, whatsapp_link


SANTIAGO_TZ = ZoneInfo("America/Santiago")


def _get_receptor(user) -> Receptor:
    rec = getattr(user, "receptor", None)
    if rec:
        return rec
    slug = re.sub(r"[^a-z0-9]", "", (user.username or "user").lower())[:20] or f"user{user.id}"
    rec, _ = Receptor.objects.get_or_create(user=user, defaults={"alias": slug})
    return rec


@login_required
def lista_cobros_view(request):
    receptor = _get_receptor(request.user)
    estado = request.GET.get("estado", "").strip()
    q = request.GET.get("q", "").strip()

    qs = SolicitudCobro.objects.filter(receptor=receptor).prefetch_related("partes", "items")
    # Marcar vencidas en caliente al listar
    now = timezone.now()
    qs.filter(estado="pendiente", vence_en__lt=now).update(estado="vencida")

    if estado:
        qs = qs.filter(estado=estado)
    if q:
        qs = qs.filter(concepto__icontains=q)

    all_paid = Parte.objects.filter(solicitud__receptor=receptor, estado="pagada")
    total_cobrado = sum(p.monto_clp for p in all_paid)
    pendientes_count = SolicitudCobro.objects.filter(receptor=receptor, estado__in=["pendiente", "parcial"]).count()

    return render(
        request,
        "cobros/lista.html",
        {
            "receptor": receptor,
            "cobros": qs[:50],
            "estado_filtro": estado,
            "query": q,
            "total_cobrado": total_cobrado,
            "pendientes_count": pendientes_count,
            "active_tab": "lista",
        },
    )


@login_required
def crear_cobro_view(request):
    receptor = _get_receptor(request.user)
    if request.method == "POST":
        concepto = request.POST.get("concepto", "").strip()
        modo = request.POST.get("modo", "single")
        categoria = request.POST.get("categoria", "general").strip()
        try:
            monto = int(request.POST.get("monto_total_clp") or 0)
            cantidad = int(request.POST.get("cantidad_pagadores") or 1)
            minutos = int(request.POST.get("minutos_vencimiento") or 30)
            ids = [int(x) for x in request.POST.getlist("contacto_ids") if x.isdigit()]
            contactos = list(receptor.contactos.filter(id__in=ids)) if modo == "equal" and ids else None
            if contactos and len(contactos) < 2:
                raise DomainError("Para dividir elige al menos 2 personas.")
            sol = crear_solicitud_cobro(
                receptor=receptor,
                concepto=concepto,
                modo=modo,
                monto_total_clp=monto,
                categoria=categoria,
                cantidad_pagadores=cantidad,
                minutos_vencimiento=minutos,
                contactos=contactos,
            )
            return redirect("cobros:detalle", solicitud_id=sol.id)
        except (ValueError, DomainError) as exc:
            messages.error(request, str(exc))

    return render(
        request,
        "cobros/crear.html",
        {"receptor": receptor, "contactos": receptor.contactos.all(), "active_tab": "crear"},
    )


@login_required
def detalle_cobro_view(request, solicitud_id: int):
    receptor = _get_receptor(request.user)
    cobro = get_object_or_404(
        SolicitudCobro.objects.prefetch_related("partes", "items"),
        pk=solicitud_id,
        receptor=receptor,
    )
    if cobro.esta_vencida:
        cobro.estado = "vencida"
        cobro.save(update_fields=["estado"])

    qr_svg = make_qr_svg(cobro.public_pay_url)
    abierto = cobro.estado in ("pendiente", "parcial")
    monto = lambda n: f"${n:,}".replace(",", ".")
    links_personas = []
    for p in cobro.partes.select_related("contacto"):
        if cobro.modo == "single" or cobro.modo == "receipt":
            break
        link = f"{cobro.public_pay_url}/?parte={p.id}"
        texto = f"Hola {p.pagador_alias}, tu parte de «{cobro.concepto}» es {monto(p.monto_clp)}. Paga aquí con {settings.APP_NAME}: {link}"
        links_personas.append({
            "parte": p,
            "link": link,
            "whatsapp": whatsapp_link(texto, p.contacto.telefono if p.contacto else "") if p.estado in ("pendiente", "rechazada") and abierto else "",
        })
    whatsapp_general = whatsapp_link(
        f"Te comparto el cobro «{cobro.concepto}» por {monto(cobro.monto_total_clp)}. Paga aquí con {settings.APP_NAME}: {cobro.public_pay_url}/"
    ) if abierto else ""
    return render(
        request,
        "cobros/detalle.html",
        {
            "links_personas": links_personas,
            "whatsapp_general": whatsapp_general,
            "receptor": receptor,
            "cobro": cobro,
            "qr_svg": qr_svg,
            "vence_en_iso": cobro.vence_en.isoformat(),
            "active_tab": "lista",
        },
    )


@login_required
def estado_cobro_json(request, solicitud_id: int):
    """Endpoint JSON consumido por el sondeo JS cada 3 segundos en la pantalla del QR."""
    receptor = _get_receptor(request.user)
    cobro = get_object_or_404(
        SolicitudCobro.objects.prefetch_related("partes", "items"),
        pk=solicitud_id,
        receptor=receptor,
    )
    if cobro.esta_vencida:
        cobro.estado = "vencida"
        cobro.save(update_fields=["estado"])

    return JsonResponse(
        {
            "id": cobro.id,
            "codigo": cobro.codigo,
            "estado": cobro.estado,
            "monto_total_clp": cobro.monto_total_clp,
            "monto_pagado_clp": cobro.monto_pagado_clp,
            "monto_pendiente_clp": cobro.monto_pendiente_clp,
            "vence_en": cobro.vence_en.isoformat(),
            "partes": [
                {
                    "id": p.id,
                    "pagador_alias": p.pagador_alias,
                    "monto_clp": p.monto_clp,
                    "estado": p.estado,
                    "medio_pago": p.medio_pago,
                }
                for p in cobro.partes.all()
            ],
            "items": [
                {
                    "id": it.id,
                    "descripcion": it.descripcion,
                    "monto_clp": it.monto_clp,
                    "estado": it.estado,
                }
                for it in cobro.items.all()
            ],
        }
    )


@login_required
@require_http_methods(["POST"])
def verificar_cobro_manual_view(request, solicitud_id: int):
    receptor = _get_receptor(request.user)
    cobro = get_object_or_404(SolicitudCobro.objects.prefetch_related("partes"), pk=solicitud_id, receptor=receptor)
    for parte in cobro.partes.all():
        if parte.provider_tx_id and parte.estado in ("pendiente", "iniciada"):
            verificar_y_aplicar_estado_parte(parte, origen="polling")
    messages.success(request, "Estado verificado contra Payku.")
    return redirect("cobros:detalle", solicitud_id=cobro.id)


@login_required
@require_http_methods(["POST"])
def cancelar_cobro_view(request, solicitud_id: int):
    receptor = _get_receptor(request.user)
    cobro = get_object_or_404(SolicitudCobro, pk=solicitud_id, receptor=receptor)
    try:
        cancelar_solicitud(receptor=receptor, solicitud=cobro)
        messages.success(request, "Cobro cancelado. El link y el QR ya no aceptan pagos.")
    except DomainError as exc:
        messages.error(request, str(exc))
    return redirect("cobros:detalle", solicitud_id=cobro.id)


def _datos_payku_mi_plata(receptor) -> dict:
    """Saldo de la wallet y comisiones reales desde la API de Payku (últimos 30 días)."""
    from datetime import timedelta

    from cobros.providers.base import PaymentProviderError
    from cobros.providers.payku import PaykuAdapter

    adapter = PaykuAdapter()
    out: dict = {}
    try:
        out["wallet_clp"] = adapter.saldo_wallet()["disponible_clp"]
    except (PaymentProviderError, httpx.HTTPError, ValueError) as exc:
        out["error"] = str(exc)[:120]
        return out
    hoy = timezone.localdate()
    try:
        filas = adapter.conciliacion(hoy - timedelta(days=29), hoy)
    except (PaymentProviderError, httpx.HTTPError, ValueError) as exc:
        out["error"] = str(exc)[:120]
        return out
    mias = set(
        Parte.objects.filter(solicitud__receptor=receptor, estado="pagada").exclude(provider_tx_id="")
        .values_list("provider_tx_id", flat=True)
    )
    propias = [f for f in filas if f["payment_key"] in mias or f["transaction_id"] in mias]
    out.update({
        "conciliados": len(propias),
        "comision_clp": sum(f["comision_clp"] for f in propias),
        "deposito_clp": round(sum(f["deposito_clp"] for f in propias)),
        "depositados": sum(1 for f in propias if f["fecha_deposito"]),
    })
    return out


@login_required
def mi_plata_view(request):
    receptor = _get_receptor(request.user)
    pagos = list(
        Parte.objects.filter(solicitud__receptor=receptor, estado="pagada")
        .select_related("solicitud")
        .order_by("-paid_at")
    )
    total_bruto = sum(p.monto_clp for p in pagos)
    cantidad = len(pagos)
    ticket_prom = round(total_bruto / cantidad) if cantidad else 0
    comision = round(total_bruto * 0.01)
    neto = max(0, total_bruto - comision)

    pendientes = SolicitudCobro.objects.filter(receptor=receptor, estado__in=["pendiente", "parcial"]).prefetch_related("partes")
    total_pendiente = sum(s.monto_pendiente_clp for s in pendientes)

    por_concepto: dict[str, int] = defaultdict(int)
    for p in pagos:
        por_concepto[p.solicitud.concepto] += p.monto_clp
    top_conceptos = sorted(por_concepto.items(), key=lambda kv: kv[1], reverse=True)[:5]
    saldo_supabase = get_saldo_receptor(receptor)
    payku = _datos_payku_mi_plata(receptor)
    if payku.get("comision_clp") is not None:
        comision = payku["comision_clp"]
        neto = max(0, total_bruto - comision)

    return render(
        request,
        "cobros/mi_plata.html",
        {
            "receptor": receptor,
            "total_bruto": total_bruto,
            "total_pendiente": total_pendiente,
            "cantidad_pagos": cantidad,
            "ticket_prom": ticket_prom,
            "comision_clp": comision,
            "comision_real": payku.get("comision_clp") is not None,
            "payku": payku,
            "neto_vendedor": neto,
            "top_conceptos": top_conceptos,
            "pagos": pagos[:15],
            "saldo_supabase": saldo_supabase,
            "active_tab": "plata",
        },
    )


# --- Endpoints JSON simples para el servidor MCP (Dueño: Rol MCP) ---
def _check_mcp_token(request) -> bool:
    auth = request.headers.get("Authorization", "")
    return auth == f"Bearer {settings.MCP_API_TOKEN}"


@csrf_exempt
def mcp_cobros_api(request):
    if not _check_mcp_token(request):
        return JsonResponse({"detail": "Token MCP inválido."}, status=401)
    receptor = Receptor.objects.first()
    if not receptor:
        return JsonResponse({"detail": "No existe receptor configurado."}, status=404)

    if request.method == "GET":
        estado = request.GET.get("estado")
        qs = SolicitudCobro.objects.filter(receptor=receptor).prefetch_related("partes")
        if estado:
            qs = qs.filter(estado=estado)
        return JsonResponse(
            {
                "cobros": [
                    {
                        "id": s.id,
                        "codigo": s.codigo,
                        "concepto": s.concepto,
                        "monto_total_clp": s.monto_total_clp,
                        "monto_pagado_clp": s.monto_pagado_clp,
                        "estado": s.estado,
                        "public_pay_url": s.public_pay_url,
                    }
                    for s in qs[:20]
                ]
            }
        )

    if request.method == "POST":
        try:
            body = json.loads(request.body.decode("utf-8"))
            sol = crear_solicitud_cobro(
                receptor=receptor,
                concepto=body["concepto"],
                modo="single",
                monto_total_clp=int(body["monto_clp"]),
                estado_inicial="propuesta",  # Siempre 2 pasos desde MCP
                idempotency_key=body.get("idempotency_key"),
                origen="agente",
            )
            return JsonResponse(
                {
                    "solicitud_id": sol.id,
                    "codigo": sol.codigo,
                    "estado": sol.estado,
                    "monto_total_clp": sol.monto_total_clp,
                    "requiere_confirmacion_humana": True,
                },
                status=201,
            )
        except Exception as exc:
            return JsonResponse({"detail": str(exc)}, status=422)

    return JsonResponse({"detail": "Método no permitido."}, status=405)


@csrf_exempt
@require_http_methods(["POST"])
def mcp_confirmar_cobro_api(request, solicitud_id: int):
    if not _check_mcp_token(request):
        return JsonResponse({"detail": "Token MCP inválido."}, status=401)
    sol = get_object_or_404(SolicitudCobro, pk=solicitud_id)
    if sol.estado != "propuesta":
        return JsonResponse({"detail": f"Estado actual '{sol.estado}' no es 'propuesta'."}, status=409)
    sol.estado = "pendiente"
    sol.save(update_fields=["estado"])
    EventoPago.objects.create(origen="mcp", estado_reportado="confirmada_humano", payload_sanitizado={"solicitud_id": sol.id})
    sb_sol_id = sync_solicitud_cobro(sol, origen="agente")
    registrar_auditoria(actor_tipo="agente", accion="confirmar_cobro_humano", entidad="solicitud_cobro", entidad_id=sb_sol_id, detalle={"codigo": sol.codigo})
    return JsonResponse({"id": sol.id, "codigo": sol.codigo, "estado": sol.estado, "public_pay_url": sol.public_pay_url})


# --- PayOut: retirar lo cobrado a la cuenta del receptor ---

@login_required
def retirar_view(request):
    from cobros import payouts as po
    from cobros.models import Payout

    receptor = _get_receptor(request.user)
    if request.method == "POST":
        try:
            if request.POST.get("action") == "verificar":
                p = get_object_or_404(Payout, pk=request.POST.get("payout_id"), receptor=receptor)
                po.verificar_payout(p)
            else:
                # Mover plata exige el paso de revisión y que el monto no haya cambiado entre medio
                saldo_actual = po.calcular_saldo(receptor)["por_retirar_clp"]
                if request.POST.get("confirmado") != "1":
                    raise DomainError("Revisa y confirma el retiro antes de enviarlo.")
                if str(saldo_actual) != request.POST.get("monto_esperado", ""):
                    raise DomainError("Tu saldo cambió mientras confirmabas. Revísalo de nuevo.")
                p = po.retirar(receptor)
                if p.estado == "success":
                    messages.success(request, f"Listo: depositamos ${p.monto_clp:,} en {p.cuenta_enmascarada}.".replace(",", "."))
                elif p.estado in Payout.FALLIDOS:
                    messages.error(request, f"El retiro fue rechazado ({p.get_estado_display()}). Tu saldo sigue disponible.")
                else:
                    messages.success(request, "Retiro registrado en Payku. Se deposita en unos minutos.")
        except DomainError as exc:
            messages.error(request, str(exc))
        return redirect("cobros:retirar")

    return render(
        request,
        "cobros/retirar.html",
        {
            "receptor": receptor,
            "saldo": po.calcular_saldo(receptor),
            "cuenta": po.describir_cuenta(receptor) if po.cuenta_lista(receptor) else None,
            "payouts": receptor.payouts.prefetch_related("partes")[:20],
            "confirmar": request.GET.get("confirmar") == "1",
            "partes_retiro": list(po.partes_por_retirar(receptor)[:50]) if request.GET.get("confirmar") == "1" else [],
            "active_tab": "plata",
        },
    )


@csrf_exempt
@require_http_methods(["POST"])
def payout_webhook_view(request):
    """Aviso de Payku sobre un PayOut: solo gatilla una re-consulta del estado real."""
    from cobros import payouts as po
    from cobros.models import Payout

    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        data = request.POST.dict()
    pid = data.get("identifier_payout") or data.get("id")
    payout = None
    if data.get("order"):
        payout = Payout.objects.filter(provider_order=data["order"]).first()
    if payout is None and pid:
        payout = Payout.objects.filter(provider_payout_id=pid).first()
    if payout is None:
        return JsonResponse({"received": True, "matched": False})
    try:
        po.verificar_payout(payout)
    except DomainError:
        pass
    return JsonResponse({"received": True, "matched": True, "estado": payout.estado})
