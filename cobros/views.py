import json
import re

import httpx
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
from cobros.services import DomainError, anular_pago, cancelar_solicitud, confirmar_propuesta, editar_solicitud, vencer_cobros_de, vencer_si_corresponde, crear_solicitud_cobro, verificar_y_aplicar_estado_parte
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


FILTROS_COBROS = {
    "abiertos": ("Por cobrar", ["pendiente", "parcial", "propuesta"]),
    "pagados": ("Pagados", ["pagada"]),
    "cerrados": ("Cerrados", ["vencida", "cancelada", "reembolsada"]),
    "todos": ("Todos", None),
}
ESTADO_HUMANO = {
    "pendiente": ("Por cobrar", "wait"), "parcial": ("Pago parcial", "wait"), "propuesta": ("Por confirmar", "wait"),
    "pagada": ("Pagado", "ok"), "vencida": ("Vencido", "bad"), "cancelada": ("Cancelado", "off"),
    "reembolsada": ("Reembolsado", "off"), "borrador": ("Borrador", "off"),
}


def _grupo_fecha(fecha, hoy) -> str:
    dias = (hoy - fecha).days
    if dias <= 0:
        return "Hoy"
    if dias == 1:
        return "Ayer"
    if dias < 7:
        return "Esta semana"
    if fecha.year == hoy.year and fecha.month == hoy.month:
        return "Este mes"
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    return f"{meses[fecha.month - 1].capitalize()} {fecha.year}"


def _nombres_pagadores(partes) -> str:
    """Nombres reales de quienes pagan ("Ana, Beto y 2 más"), sin los genéricos."""
    nombres = [p.pagador_alias for p in partes if p.pagador_alias and not re.match(r"^(Persona|Cliente|Pagador)\b", p.pagador_alias, re.I)]
    if not nombres:
        return ""
    return ", ".join(nombres[:3]) + (f" y {len(nombres) - 3} más" if len(nombres) > 3 else "")


@login_required
def lista_cobros_view(request):
    from django.db.models import Count, Q

    receptor = _get_receptor(request.user)
    vencer_cobros_de(receptor)
    filtro = request.GET.get("f", "todos")
    filtro = filtro if filtro in FILTROS_COBROS else "todos"
    q = request.GET.get("q", "").strip()[:80]

    base = SolicitudCobro.objects.filter(receptor=receptor)
    if q:
        base = base.filter(Q(concepto__icontains=q) | Q(codigo__icontains=q) | Q(partes__pagador_alias__icontains=q)).distinct()
    # Contadores por grupo, respetando la búsqueda
    conteo = dict(base.values_list("estado").annotate(n=Count("id", distinct=True)).values_list("estado", "n"))
    filtros = [
        {"clave": k, "nombre": nombre, "n": sum(conteo.values()) if est is None else sum(conteo.get(e, 0) for e in est),
         "on": k == filtro}
        for k, (nombre, est) in FILTROS_COBROS.items()
    ]
    qs = base if FILTROS_COBROS[filtro][1] is None else base.filter(estado__in=FILTROS_COBROS[filtro][1])
    qs = qs.prefetch_related("partes").order_by("-created_at")[:60]

    hoy = timezone.localdate()
    grupos: list[dict] = []
    for c in qs:
        etiqueta = _grupo_fecha(timezone.localtime(c.created_at).date(), hoy)
        if not grupos or grupos[-1]["titulo"] != etiqueta:
            grupos.append({"titulo": etiqueta, "cobros": []})
        partes = list(c.partes.all())
        pagado = sum(p.monto_clp for p in partes if p.estado == "pagada")
        humano, tono = ESTADO_HUMANO.get(c.estado, (c.estado, "wait"))
        grupos[-1]["cobros"].append({
            "c": c, "estado": humano, "tono": tono, "pagado": pagado,
            "avance": min(100, round(100 * pagado / c.monto_total_clp)) if c.monto_total_clp else 0,
            "personas": sum(1 for p in partes if p.estado != "vencida" or c.estado == "vencida") if c.modo != "single" else 0,
            "abierto": c.estado in ("pendiente", "parcial", "propuesta"),
            "quienes": _nombres_pagadores(partes) if c.modo != "single" else "",
        })

    total_cobrado = sum(p.monto_clp for p in Parte.objects.filter(solicitud__receptor=receptor, estado="pagada"))
    por_cobrar = sum(
        p.monto_clp for p in Parte.objects.filter(solicitud__receptor=receptor, solicitud__estado__in=["pendiente", "parcial"],
                                                  estado__in=["pendiente", "rechazada", "iniciada"]))
    return render(
        request,
        "cobros/lista.html",
        {
            "receptor": receptor,
            "grupos": grupos,
            "filtros": filtros,
            "filtro": filtro,
            "query": q,
            "total_cobrado": total_cobrado,
            "por_cobrar": por_cobrar,
            "pendientes_count": SolicitudCobro.objects.filter(receptor=receptor, estado__in=["pendiente", "parcial"]).count(),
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
    vencer_si_corresponde(cobro)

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
    # Recordatorio para el grupo: un solo mensaje con quién falta y el link de cada uno
    faltan = [lp for lp in links_personas if lp["parte"].estado in ("pendiente", "rechazada")] if abierto else []
    recordatorio = None
    if faltan:
        lineas = "\n".join(f"• {lp['parte'].pagador_alias}: {monto(lp['parte'].monto_clp)} → {lp['link']}" for lp in faltan)
        recordatorio = {
            "cuantos": len(faltan),
            "monto": sum(lp["parte"].monto_clp for lp in faltan),
            "whatsapp": whatsapp_link(f"Recordatorio de «{cobro.concepto}» 🙌 Faltan por pagar:\n{lineas}\nSe paga en un minuto con {settings.APP_NAME}."),
        }
    return render(
        request,
        "cobros/detalle.html",
        {
            "links_personas": links_personas,
            "pagos_anulables": [p for p in cobro.partes.select_related("payout_link") if p.estado == "pagada"
                                and p.provider_tx_id and not hasattr(p, "payout_link")],
            "whatsapp_general": whatsapp_general,
            "recordatorio": recordatorio,
            "editable": _editable(cobro),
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
    vencer_si_corresponde(cobro)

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
def confirmar_propuesta_view(request, solicitud_id: int):
    receptor = _get_receptor(request.user)
    cobro = get_object_or_404(SolicitudCobro, pk=solicitud_id, receptor=receptor)
    try:
        confirmar_propuesta(receptor=receptor, solicitud=cobro)
        messages.success(request, "Cobro confirmado. Ya puedes compartir el QR o el link.")
    except DomainError as exc:
        messages.error(request, str(exc))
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


def _editable(cobro) -> bool:
    return cobro.modo in ("single", "equal") and cobro.estado in ("pendiente", "propuesta") and not any(
        p.estado in ("pagada", "iniciada") for p in cobro.partes.all())


@login_required
@require_http_methods(["POST"])
def push_suscripcion_view(request):
    """Guarda o borra la suscripción push de este dispositivo (JSON del navegador, con CSRF)."""
    from cobros import push
    from cobros.models import PushSuscripcion

    try:
        data = json.loads(request.body or b"{}")
        endpoint = str(data.get("endpoint") or "")
        if not endpoint.startswith("https://") or len(endpoint) > 600:
            raise ValueError
    except ValueError:
        return JsonResponse({"detail": "Suscripción inválida."}, status=400)
    if data.get("borrar"):
        PushSuscripcion.objects.filter(user=request.user, endpoint=endpoint).delete()
        return JsonResponse({"ok": True, "activo": False})
    keys = data.get("keys") or {}
    if not keys.get("p256dh") or not keys.get("auth"):
        return JsonResponse({"detail": "Faltan las claves de la suscripción."}, status=400)
    PushSuscripcion.objects.update_or_create(
        endpoint=endpoint,
        defaults={"user": request.user, "p256dh": str(keys["p256dh"])[:200], "auth": str(keys["auth"])[:60]},
    )
    push.avisar(request.user.id, titulo="Avisos activados", cuerpo="Te avisaremos aquí cada vez que te paguen.",
                url="/cobros/", tag="bienvenida", sincrono=True)
    return JsonResponse({"ok": True, "activo": True})


@login_required
def editar_cobro_view(request, solicitud_id: int):
    receptor = _get_receptor(request.user)
    cobro = get_object_or_404(SolicitudCobro.objects.prefetch_related("partes"), pk=solicitud_id, receptor=receptor)
    vencer_si_corresponde(cobro)
    if not _editable(cobro):
        messages.error(request, "Este cobro ya no se puede editar.")
        return redirect("cobros:detalle", solicitud_id=cobro.id)
    partes = list(cobro.partes.order_by("id"))
    if request.method == "POST":
        try:
            editar_solicitud(
                receptor=receptor, solicitud=cobro,
                concepto=request.POST.get("concepto", ""),
                monto_total_clp=int(request.POST.get("monto_total_clp") or 0),
                nombres=request.POST.getlist("nombres") if cobro.modo == "equal" else None,
                minutos_vencimiento=int(request.POST.get("minutos_vencimiento") or 0) or None,
            )
            messages.success(request, "Cobro actualizado. Los links y el QR siguen siendo los mismos.")
            return redirect("cobros:detalle", solicitud_id=cobro.id)
        except (ValueError, DomainError) as exc:
            messages.error(request, str(exc))
    return render(request, "cobros/editar.html", {"cobro": cobro, "partes": partes, "active_tab": "lista"})


@login_required
@require_http_methods(["POST"])
def anular_pago_view(request, solicitud_id: int, parte_id: int):
    receptor = _get_receptor(request.user)
    parte = get_object_or_404(Parte, pk=parte_id, solicitud_id=solicitud_id, solicitud__receptor=receptor)
    if request.POST.get("confirmado") != "1":
        messages.error(request, "Confirma la anulación antes de enviarla.")
    else:
        try:
            anular_pago(receptor=receptor, parte=parte)
            messages.success(request, f"Pago de {parte.pagador_alias} anulado en Payku. Se le devuelve a su medio de pago.")
        except DomainError as exc:
            messages.error(request, str(exc))
    return redirect("cobros:detalle", solicitud_id=solicitud_id)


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
