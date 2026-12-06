import io
import json
from functools import wraps

import segno
from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from web.services.api_client import FastAPIClient, FastAPIClientError


def _make_qr_svg(data: str) -> str:
    buf = io.BytesIO()
    qr = segno.make(data, error="m")
    qr.save(buf, kind="svg", xmldecl=False, scale=5, border=1, dark="#0F172A")
    return buf.getvalue().decode("utf-8")


def _require_auth(view_func):
    @wraps(view_func)
    def wrapped(request: HttpRequest, *args, **kwargs):
        if not request.session.get("jwt_token"):
            return redirect("login")
        return view_func(request, *args, **kwargs)
    return wrapped


def _client(request: HttpRequest) -> FastAPIClient:
    return FastAPIClient(token=request.session.get("jwt_token"))


def login_view(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        identifier = request.POST.get("identifier", "").strip()
        password = request.POST.get("password", "")
        try:
            res = FastAPIClient().login(identifier, password)
            request.session["jwt_token"] = res["access_token"]
            request.session["user"] = res["user"]
            return redirect("home")
        except FastAPIClientError as exc:
            messages.error(request, str(exc))
    return render(request, "web/login.html", {"hide_nav": True, "route_label": "/login"})


def sso_login_view(request: HttpRequest, provider: str) -> HttpResponse:
    try:
        res = FastAPIClient().oauth_login(provider)
        request.session["jwt_token"] = res["access_token"]
        request.session["user"] = res["user"]
        messages.success(request, f"Sesión iniciada con {provider.title()}.")
        return redirect("home")
    except FastAPIClientError as exc:
        messages.error(request, str(exc))
        return redirect("login")


def logout_view(request: HttpRequest) -> HttpResponse:
    request.session.flush()
    return redirect("login")


def register_view(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        try:
            res = FastAPIClient().register(
                nombre=request.POST.get("nombre", ""),
                email=request.POST.get("email", ""),
                rut=request.POST.get("rut", ""),
                telefono=request.POST.get("telefono", ""),
                password=request.POST.get("password", ""),
            )
            request.session["jwt_token"] = res["access_token"]
            request.session["user"] = res["user"]
            return redirect("home")
        except FastAPIClientError as exc:
            messages.error(request, str(exc))
    return render(request, "web/register.html", {"hide_nav": True, "route_label": "/registro"})


@_require_auth
def home_view(request: HttpRequest) -> HttpResponse:
    client = _client(request)
    try:
        cobros = client.list_cobros()
        bi = client.get_bi_resumen()
    except FastAPIClientError as exc:
        if exc.status_code == 401:
            return redirect("logout")
        messages.error(request, f"No pudimos conectar con el backend FastAPI: {exc}")
        cobros, bi = [], {"total_cobrado_clp": 0, "total_pendiente_clp": 0, "cantidad_pagos": 0}
    return render(
        request,
        "web/home.html",
        {"user": request.session.get("user"), "cobros": cobros[:5], "bi": bi, "active_tab": "home", "route_label": "/"},
    )


@_require_auth
def create_charge_view(request: HttpRequest) -> HttpResponse:
    chat_proposal = None
    if request.method == "POST":
        action = request.POST.get("action", "create")
        if action == "interpret":
            mensaje = request.POST.get("mensaje_chat", "").strip()
            try:
                chat_proposal = _client(request).interpret_chat_charge(mensaje)
            except FastAPIClientError as exc:
                messages.error(request, str(exc))
        else:
            modo = request.POST.get("modo", "single")
            concepto = request.POST.get("concepto", "").strip()
            categoria = request.POST.get("categoria", "general").strip()
            monto = int(request.POST.get("monto_total_clp") or 0)
            cantidad = int(request.POST.get("cantidad_pagadores") or 1)
            minutos = int(request.POST.get("minutos_vencimiento") or 30)
            try:
                cobro = _client(request).create_cobro(
                    {
                        "modo": modo,
                        "concepto": concepto,
                        "categoria": categoria,
                        "monto_total_clp": monto,
                        "cantidad_pagadores": cantidad if modo == "equal" else 1,
                        "minutos_vencimiento": max(5, minutos),
                    }
                )
                return redirect("charge_detail", solicitud_id=cobro["id"])
            except (FastAPIClientError, ValueError) as exc:
                messages.error(request, str(exc))
    return render(
        request,
        "web/create_charge.html",
        {
            "user": request.session.get("user"),
            "chat_proposal": chat_proposal,
            "active_tab": "create",
            "route_label": "/cobros/nuevo",
        },
    )


@_require_auth
def scan_receipt_view(request: HttpRequest) -> HttpResponse:
    scanned = None
    if request.method == "POST":
        action = request.POST.get("action", "scan")
        if action == "scan" and request.FILES.get("boleta"):
            try:
                scanned = _client(request).scan_receipt(request.FILES["boleta"])
            except FastAPIClientError as exc:
                messages.error(request, str(exc))
        elif action == "emit":
            descs = request.POST.getlist("item_desc")
            montos = request.POST.getlist("item_monto")
            items = []
            for d, m in zip(descs, montos):
                if d.strip() and int(m or 0) > 0:
                    items.append({"descripcion": d.strip(), "monto_clp": int(m)})
            incluir_propina = request.POST.get("incluir_propina_10") == "on"
            concepto = request.POST.get("concepto", "Boleta compartida").strip()
            try:
                cobro = _client(request).create_cobro(
                    {
                        "modo": "receipt",
                        "concepto": concepto,
                        "categoria": "restaurante",
                        "items": items,
                        "incluir_propina_10": incluir_propina,
                    }
                )
                return redirect("charge_detail", solicitud_id=cobro["id"])
            except (FastAPIClientError, ValueError) as exc:
                messages.error(request, str(exc))
    return render(
        request,
        "web/scan_receipt.html",
        {
            "user": request.session.get("user"),
            "scanned": scanned,
            "active_tab": "create",
            "route_label": "/cobros/boleta",
        },
    )


@_require_auth
def charge_detail_view(request: HttpRequest, solicitud_id: int) -> HttpResponse:
    try:
        cobro = _client(request).get_cobro(solicitud_id)
    except FastAPIClientError as exc:
        messages.error(request, str(exc))
        return redirect("home")

    qr_svg = _make_qr_svg(cobro["public_pay_url"])
    return render(
        request,
        "web/charge_detail.html",
        {
            "user": request.session.get("user"),
            "cobro": cobro,
            "qr_svg": qr_svg,
            "active_tab": "collect",
            "route_label": f"/cobros/{solicitud_id}",
        },
    )


@_require_auth
def charge_status_partial(request: HttpRequest, solicitud_id: int) -> HttpResponse:
    cobro = _client(request).get_cobro(solicitud_id)
    return render(request, "web/partials/charge_status.html", {"cobro": cobro})


@_require_auth
def verify_charge_view(request: HttpRequest, solicitud_id: int) -> HttpResponse:
    try:
        _client(request).verify_cobro(solicitud_id)
        messages.success(request, "Estados verificados contra Payku.")
    except FastAPIClientError as exc:
        messages.error(request, str(exc))
    return redirect("charge_detail", solicitud_id=solicitud_id)


def payer_public_view(request: HttpRequest, public_token: str) -> HttpResponse:
    client = FastAPIClient()
    try:
        cobro = client.get_public_cobro(public_token)
    except FastAPIClientError as exc:
        return render(request, "web/error_public.html", {"error": str(exc), "hide_nav": True}, status=404)

    if request.method == "POST":
        item_ids = [int(x) for x in request.POST.getlist("item_ids") if x.isdigit()]
        parte_id_raw = request.POST.get("parte_id")
        payload = {
            "pagador_alias": request.POST.get("pagador_alias", "Pagador").strip() or "Pagador",
            "pagador_email": request.POST.get("pagador_email", "pagador@altiro.cl").strip() or "pagador@altiro.cl",
            "item_ids": item_ids,
            "parte_id": int(parte_id_raw) if parte_id_raw and parte_id_raw.isdigit() else None,
            "incluir_propina_10": request.POST.get("incluir_propina_10") == "on",
        }
        try:
            pay = client.start_public_payment(public_token, payload)
            return redirect(pay["payment_url"])
        except FastAPIClientError as exc:
            messages.error(request, str(exc))

    return render(
        request,
        "web/payer_public.html",
        {"cobro": cobro, "hide_nav": True, "route_label": f"/p/{public_token[:10]}"},
    )


def fixed_qr_view(request: HttpRequest, alias: str) -> HttpResponse:
    client = FastAPIClient()
    try:
        data = client.get_public_receptor(alias)
    except FastAPIClientError as exc:
        return render(request, "web/error_public.html", {"error": str(exc), "hide_nav": True}, status=404)

    if request.method == "POST":
        monto = int(request.POST.get("monto_libre_clp") or 0)
        try:
            pay = client.pay_fixed_qr(
                alias,
                {
                    "pagador_alias": request.POST.get("pagador_alias", "Cliente").strip() or "Cliente",
                    "pagador_email": request.POST.get("pagador_email", "cliente@altiro.cl").strip() or "cliente@altiro.cl",
                    "monto_libre_clp": monto,
                },
            )
            return redirect(pay["payment_url"])
        except FastAPIClientError as exc:
            messages.error(request, str(exc))

    qr_svg = _make_qr_svg(request.build_absolute_uri())
    return render(
        request,
        "web/fixed_qr.html",
        {"receptor": data, "qr_svg": qr_svg, "hide_nav": True, "route_label": f"/u/{alias}"},
    )


def payment_return_view(request: HttpRequest) -> HttpResponse:
    parte_id = request.GET.get("parte_id")
    parte = None
    if parte_id and parte_id.isdigit():
        try:
            parte = FastAPIClient().get_parte_estado(int(parte_id))
        except FastAPIClientError as exc:
            messages.error(request, str(exc))
    return render(
        request,
        "web/payment_return.html",
        {"parte": parte, "hide_nav": True, "route_label": "/pago/retorno"},
    )


def payku_simulator_view(request: HttpRequest, tx_id: str) -> HttpResponse:
    """Checkout simulado SOLO cuando aún no hay PAYKU_PUBLIC_TOKEN en .env."""
    order = request.GET.get("order", "")
    amount = request.GET.get("amount", "0")
    if request.method == "POST":
        outcome = request.POST.get("outcome", "success")
        method = request.POST.get("method", "Visa 4051 (Sandbox)")
        try:
            res = FastAPIClient().complete_simulated_payment(tx_id, outcome=outcome, method=method)
            return redirect(f"/pago/retorno?parte_id={res['parte_id']}")
        except FastAPIClientError as exc:
            messages.error(request, str(exc))
    return render(
        request,
        "web/payku_simulator.html",
        {"tx_id": tx_id, "order": order, "amount": amount, "hide_nav": True, "route_label": "/sim/payku"},
    )


@_require_auth
def insights_view(request: HttpRequest) -> HttpResponse:
    client = _client(request)
    try:
        bi = client.get_bi_resumen()
        reporte = client.get_reporte_ingresos()
        clientes = client.get_bi_clientes()
        cobros = client.list_cobros()
    except FastAPIClientError as exc:
        if exc.status_code == 401:
            return redirect("logout")
        messages.error(request, str(exc))
        bi = {"total_cobrado_clp": 0, "total_pendiente_clp": 0, "cantidad_pagos": 0, "ticket_promedio_clp": 0, "ventas_por_hora": [], "top_conceptos": []}
        reporte, clientes, cobros = None, [], []
    return render(
        request,
        "web/insights.html",
        {
            "user": request.session.get("user"),
            "bi": bi,
            "reporte": reporte,
            "clientes": clientes,
            "cobros": cobros,
            "active_tab": "insights",
            "route_label": "/mi-plata",
        },
    )
