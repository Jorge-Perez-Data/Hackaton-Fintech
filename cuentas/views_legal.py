"""Documentos legales y consentimientos (Ley 21.719)."""

import json
from datetime import date

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from cuentas import legal


def _fecha(version: str) -> str:
    """'2026-12-06' → '06.12.2026'."""
    try:
        return date.fromisoformat(version).strftime("%d.%m.%Y")
    except ValueError:
        return version


def _ctx(version: str, **extra) -> dict:
    return {"version": _fecha(version), "responsable": settings.LEGAL_RESPONSABLE,
            "correo_privacidad": settings.LEGAL_CORREO_PRIVACIDAD, "hide_nav": True, **extra}


def privacidad_view(request):
    return render(request, "legal/privacidad.html", _ctx(settings.LEGAL_VERSION_PRIVACIDAD))


def terminos_view(request):
    return render(request, "legal/terminos.html", _ctx(settings.LEGAL_VERSION_TERMINOS))


@login_required
def consentimiento_view(request):
    """Aceptar la versión vigente de términos y privacidad (al registrarse antes de esta versión o si cambió)."""
    destino = request.GET.get("next") or request.POST.get("next") or "/cobros/"
    if not url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}):
        destino = "/cobros/"
    falta = legal.pendientes(request.user)
    if not falta:
        return redirect(destino)
    if request.method == "POST":
        if request.POST.get("terminos") and request.POST.get("privacidad"):
            for tipo in falta:
                legal.registrar(request, request.user, tipo)
            return redirect(destino)
        messages.error(request, "Para seguir usando la app debes aceptar ambos documentos.")
    return render(request, "cuentas/consentimiento.html", {"next": destino, "hide_nav": True, "falta": falta})


@login_required
def privacidad_datos_view(request):
    """Panel 'Privacidad y datos': consentimientos, comunicaciones, descargar datos y eliminar cuenta."""
    u = request.user
    if request.method == "POST" and request.POST.get("accion") == "comunicaciones":
        quiere = request.POST.get("comunicaciones") == "1"
        if quiere != legal.acepta_comunicaciones(u):
            legal.registrar(request, u, "comunicaciones", aceptado=quiere, version=settings.LEGAL_VERSION_PRIVACIDAD)
        messages.success(request, "Preferencia guardada." if quiere else "Ya no te enviaremos novedades.")
        return redirect("cuentas:privacidad_datos")
    from django.urls import reverse

    documentos = []
    for tipo, nombre, url in (("terminos", "Términos y Condiciones", "legal_terminos"),
                              ("privacidad", "Política de Privacidad", "legal_privacidad")):
        c = legal.vigente(u, tipo)
        documentos.append({"nombre": nombre, "url": reverse(url), "c": c if c and c.aceptado else None,
                           "version": _fecha(c.version) if c else ""})
    return render(request, "cuentas/privacidad_datos.html", {
        "documentos": documentos,
        "comunicaciones": legal.acepta_comunicaciones(u), "historial": u.consentimientos.all()[:20],
        "active_tab": "perfil",
    })


def _pin_ok(request) -> bool:
    if request.user.check_password(request.POST.get("pin", "")):
        return True
    messages.error(request, "El PIN no es correcto.")
    return False


@login_required
@require_POST
def descargar_datos_view(request):
    """Derecho de acceso y portabilidad: todos tus datos en JSON. Pide el PIN de nuevo."""
    if not _pin_ok(request):
        return redirect("cuentas:privacidad_datos")
    u = request.user
    r = getattr(u, "receptor", None)
    datos = {
        "generado": timezone.now().isoformat(),
        "aplicacion": settings.APP_NAME,
        "cuenta": {"nombre": u.get_full_name(), "correo": u.email, "creada": u.date_joined.isoformat()},
        "perfil": r and {"alias": r.alias, "rut": r.rut, "telefono": r.telefono, "banco": r.banco,
                         "tipo_cuenta": r.tipo_cuenta, "numero_cuenta": r.numero_cuenta, "verificado": r.verificado},
        "contactos": [{"nombre": c.nombre, "telefono": c.telefono, "correo": c.email} for c in r.contactos.all()] if r else [],
        "cobros": [{
            "codigo": s.codigo, "concepto": s.concepto, "monto_clp": s.monto_total_clp, "estado": s.estado,
            "creado": s.created_at.isoformat(),
            "partes": [{"pagador": p.pagador_alias, "monto_clp": p.monto_clp, "estado": p.estado,
                        "pagado": p.paid_at.isoformat() if p.paid_at else None} for p in s.partes.all()],
        } for s in r.solicitudes.prefetch_related("partes").all()] if r else [],
        "retiros": [{"monto_clp": p.monto_clp, "estado": p.estado, "creado": p.created_at.isoformat()}
                    for p in r.payouts.all()] if r else [],
        "llaves_asistente": [{"nombre": k.nombre, "creada": k.creada.isoformat(), "revocada": k.revocada,
                              "ultimo_uso": k.ultimo_uso.isoformat() if k.ultimo_uso else None}
                             for k in r.llaves_api.all()] if r else [],
        "consentimientos": [{"documento": c.get_tipo_display(), "version": c.version, "aceptado": c.aceptado,
                             "fecha": c.created_at.isoformat()} for c in u.consentimientos.all()],
    }
    resp = HttpResponse(json.dumps(datos, ensure_ascii=False, indent=2), content_type="application/json; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="mis-datos-{settings.APP_SLUG}.json"'
    from cobros.supabase_sync import registrar_auditoria
    registrar_auditoria(actor_tipo="usuario", accion="descarga_datos_personales", entidad="usuario", entidad_id=None, detalle={})
    return resp


@login_required
@require_POST
def eliminar_cuenta_view(request):
    """Derecho de supresión. Los registros de pagos se conservan por obligación legal, desvinculados de tu identidad."""
    from cuentas.borrado import BorradoBloqueado, eliminar_cuenta

    if not _pin_ok(request):
        return redirect("cuentas:privacidad_datos")
    if request.POST.get("confirmacion", "").strip().upper() != "ELIMINAR":
        messages.error(request, "Escribe ELIMINAR para confirmar.")
        return redirect("cuentas:privacidad_datos")
    try:
        eliminar_cuenta(request.user)
    except BorradoBloqueado as exc:
        messages.error(request, str(exc))
        return redirect("cuentas:privacidad_datos")
    logout(request)
    messages.success(request, "Eliminamos tu cuenta y tus datos personales. Gracias por usar " + settings.APP_NAME + ".")
    return redirect("cuentas:login")
