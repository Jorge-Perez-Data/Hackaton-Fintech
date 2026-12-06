"""API JSON de SD Pay para asistentes (MCP) con llave personal del receptor.

Reglas:
- Se autentica con `Authorization: Bearer sdp_...` (llave creada y revocable en el perfil). Solo se guarda su hash.
- Todo cobro que crea un asistente queda en estado "propuesta": no genera QR ni link de pago hasta que la
  persona lo confirma en la app. Los agentes no mueven plata sin confirmación en pantalla.
- La API no expone datos bancarios.
"""
import base64
import binascii
import hashlib
import json
import secrets
from functools import wraps

from django.conf import settings
from django.http import JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from boletas.parser import OCRError, scan_receipt_image
from cobros.consumo import RepartoError, crear_cobro_por_consumo
from cobros.models import LlaveApi, SolicitudCobro
from cobros.services import DomainError, cancelar_solicitud, crear_solicitud_cobro, vencer_cobros_de

MAX_FOTO_BYTES = 25 * 1024 * 1024  # igual que la pantalla de boletas
PREFIJO = "sdp_"
ESTADOS_ABIERTOS = ["propuesta", "pendiente", "parcial"]


def nueva_llave() -> tuple[str, str]:
    """Devuelve (llave completa, hash). La llave completa no se guarda."""
    llave = PREFIJO + secrets.token_urlsafe(32)
    return llave, hash_llave(llave)


def hash_llave(llave: str) -> str:
    return hashlib.sha256(llave.encode()).hexdigest()


def _error(msg: str, status: int = 400, **extra) -> JsonResponse:
    return JsonResponse({"error": msg, **extra}, status=status)


def con_llave(vista):
    @csrf_exempt  # sin cookies: la llave va en el encabezado, no hay CSRF posible
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        auth = request.headers.get("Authorization", "")
        llave = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        obj = None
        if llave.startswith(PREFIJO):
            obj = LlaveApi.objects.select_related("receptor__user").filter(hash=hash_llave(llave), revocada=False).first()
        if obj is None or not obj.receptor.user.is_active:
            return _error("Llave inválida o revocada. Crea una nueva en tu perfil de SD Pay.", 401)
        LlaveApi.objects.filter(pk=obj.pk).update(ultimo_uso=timezone.now())
        request.receptor = obj.receptor
        return vista(request, *args, **kwargs)
    return envoltura


def _json(request) -> dict:
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        raise DomainError("El cuerpo debe ser JSON.")
    if not isinstance(data, dict):
        raise DomainError("El cuerpo debe ser un objeto JSON.")
    return data


def _abs(request, path: str) -> str:
    return request.build_absolute_uri(path)


def _cobro(request, c: SolicitudCobro, detalle: bool = False) -> dict:
    out = {
        "id": c.id,
        "concepto": c.concepto,
        "estado": c.estado,
        "modo": c.modo,
        "monto_total_clp": c.monto_total_clp,
        "monto_pagado_clp": c.monto_pagado_clp,
        "creado": c.created_at.isoformat() if c.created_at else None,
        "vence_en": c.vence_en.isoformat() if c.vence_en else None,
        # Donde la persona revisa y confirma (o comparte) el cobro
        "url_en_app": _abs(request, reverse("cobros:detalle", args=[c.id])),
    }
    if c.estado == "propuesta":
        out["siguiente_paso"] = "La persona debe abrir url_en_app y tocar «Confirmar cobro». Recién ahí se genera el link de pago."
    elif c.estado in ("pendiente", "parcial"):
        out["link_pago"] = c.public_pay_url + "/"
    if detalle:
        out["personas"] = [
            {"nombre": p.pagador_alias, "monto_clp": p.monto_clp, "estado": p.estado,
             **({"link_pago": f"{c.public_pay_url}/?parte={p.id}"} if c.estado in ("pendiente", "parcial") and c.modo != "single" else {})}
            for p in c.partes.all()
        ]
        if c.modo in ("receipt", "consumo"):
            out["items"] = [{"descripcion": i.descripcion, "monto_clp": i.monto_clp, "estado": i.estado} for i in c.items.all()]
    return out


@require_http_methods(["GET"])
@con_llave
def yo_view(request):
    r = request.receptor
    return JsonResponse({
        "alias": r.alias,
        "nombre": r.user.get_full_name() or r.alias,
        "perfil_completo": r.perfil_completo,
        "qr_fijo_url": _abs(request, reverse("publico:qr_fijo", args=[r.alias])),
        "tope_por_cobro_clp": min(settings.MAX_SINGLE_CHARGE_CLP, r.limite_monto_clp),
    })


@require_http_methods(["GET"])
@con_llave
def contactos_view(request):
    return JsonResponse({"contactos": [{"id": c.id, "nombre": c.nombre} for c in request.receptor.contactos.all()]})


@require_http_methods(["POST"])
@con_llave
def escanear_view(request):
    """Foto de la boleta → ítems. Acepta multipart (campo `boleta`) o JSON {imagen_base64, mime}."""
    f = request.FILES.get("boleta")
    try:
        if f:
            if f.size > MAX_FOTO_BYTES:
                return _error("La foto pesa más de 25 MB.", 413)
            contenido, mime, nombre = f.read(), f.content_type or "image/jpeg", f.name
        else:
            data = _json(request)
            crudo = str(data.get("imagen_base64") or "")
            if "," in crudo[:100] and crudo.startswith("data:"):
                crudo = crudo.split(",", 1)[1]
            try:
                contenido = base64.b64decode(crudo, validate=True)
            except (binascii.Error, ValueError):
                return _error("imagen_base64 no es base64 válido.")
            if not contenido:
                return _error("Envía la foto en `boleta` (multipart) o en `imagen_base64`.")
            if len(contenido) > MAX_FOTO_BYTES:
                return _error("La foto pesa más de 25 MB.", 413)
            mime, nombre = str(data.get("mime") or "image/jpeg"), "boleta.jpg"
        lectura = scan_receipt_image(contenido, mime, nombre)
    except DomainError as exc:
        return _error(str(exc))
    except OCRError as exc:
        return _error(str(exc), 422, reintentar_foto=bool(exc.reintentar_foto), consejos=exc.consejos or [])
    items = [{"indice": k, "descripcion": i.get("descripcion"), "cantidad": i.get("cantidad"),
              "monto_clp": i.get("monto_clp")} for k, i in enumerate(lectura.get("items") or [])]
    return JsonResponse({
        "comercio": lectura.get("comercio"),
        "fecha_emision": lectura.get("fecha_emision"),
        "items": items,
        "suma_items_clp": lectura.get("suma_items_clp"),
        "propina_sugerida_clp": lectura.get("propina_sugerida_clp") or 0,
        "total_clp": lectura.get("total_clp"),
        "suma_cuadrada": bool(lectura.get("suma_cuadrada")),
        "requiere_revision": bool(lectura.get("requiere_revision")),
        "reintentar_foto": bool(lectura.get("reintentar_foto")),
        "mensaje_usuario": lectura.get("mensaje_usuario") or "",
        "alerta_prompt_injection": bool(lectura.get("alerta_prompt_injection")),
        # Para dividir: reenvía esta lectura en POST /cobros/dividir-boleta/
        "lectura": {k: lectura.get(k) for k in ("comercio", "fecha_emision", "tipo_documento", "provider_usado", "modelo",
                                               "total_clp", "propina_sugerida_clp", "suma_cuadrada", "alerta_prompt_injection")},
    })


@require_http_methods(["GET", "POST"])
@con_llave
def cobros_view(request):
    r = request.receptor
    if request.method == "GET":
        vencer_cobros_de(r)
        qs = SolicitudCobro.objects.filter(receptor=r).order_by("-id")
        if request.GET.get("estado", "abiertos") == "abiertos":
            qs = qs.filter(estado__in=ESTADOS_ABIERTOS)
        elif request.GET.get("estado") != "todos":
            qs = qs.filter(estado=request.GET["estado"])
        lim = request.GET.get("limite", "20")
        lim = max(1, min(50, int(lim))) if lim.isdigit() else 20
        return JsonResponse({"cobros": [_cobro(request, c) for c in qs[:lim]]})

    try:
        data = _json(request)
        personas = data.get("personas") or []
        if not isinstance(personas, list):
            raise DomainError("`personas` debe ser una lista.")
        sol = crear_solicitud_cobro(
            receptor=r,
            concepto=str(data.get("concepto") or "").strip() or "Cobro",
            modo="equal" if len(personas) >= 2 or int(data.get("cantidad_personas") or 1) >= 2 else "single",
            monto_total_clp=int(data.get("monto_clp") or 0),
            cantidad_pagadores=max(len(personas), int(data.get("cantidad_personas") or 1)),
            minutos_vencimiento=int(data.get("minutos_vencimiento") or 120),
            estado_inicial="propuesta",
            origen="agente",
            idempotency_key=(f"api:{r.id}:{data['idempotency_key']}"[:64] if data.get("idempotency_key") else None),
        )
        if personas and sol.modo == "equal":
            for p, nombre in zip(sol.partes.order_by("id"), personas):
                p.pagador_alias = str(nombre).strip()[:120] or p.pagador_alias
                p.save(update_fields=["pagador_alias"])
    except (DomainError, ValueError, TypeError) as exc:
        return _error(str(exc) if isinstance(exc, DomainError) else "Datos inválidos: revisa monto_clp y personas.")
    return JsonResponse(_cobro(request, sol, detalle=True), status=201)


@require_http_methods(["POST"])
@con_llave
def dividir_boleta_view(request):
    """Ítems + personas + quién consumió qué → cobro dividido en estado propuesta."""
    try:
        data = _json(request)
        sol = crear_cobro_por_consumo(
            receptor=request.receptor,
            concepto=str(data.get("concepto") or "Boleta compartida"),
            items_raw=data.get("items") or [],
            personas=data.get("personas") or [],
            asignaciones=data.get("asignaciones") or [],
            propina_clp=int(data.get("propina_clp") or 0),
            propina_modo=str(data.get("propina_modo") or "ninguna"),
            contacto_ids=data.get("contacto_ids") or [],
            yo_index=data.get("yo_index"),
            lectura=data.get("lectura") if isinstance(data.get("lectura"), dict) else None,
            estado_inicial="propuesta",
            origen="agente",
        )
    except (DomainError, RepartoError) as exc:
        return _error(str(exc))
    except (ValueError, TypeError, KeyError):
        return _error("Datos inválidos: revisa items, personas y asignaciones.")
    return JsonResponse(_cobro(request, sol, detalle=True), status=201)


@require_http_methods(["GET"])
@con_llave
def cobro_view(request, solicitud_id: int):
    c = SolicitudCobro.objects.filter(pk=solicitud_id, receptor=request.receptor).prefetch_related("partes", "items").first()
    if c is None:
        return _error("No existe ese cobro.", 404)
    from cobros.services import vencer_si_corresponde
    vencer_si_corresponde(c)
    return JsonResponse(_cobro(request, c, detalle=True))


@require_http_methods(["POST"])
@con_llave
def cancelar_view(request, solicitud_id: int):
    c = SolicitudCobro.objects.filter(pk=solicitud_id, receptor=request.receptor).first()
    if c is None:
        return _error("No existe ese cobro.", 404)
    try:
        cancelar_solicitud(receptor=request.receptor, solicitud=c)
    except DomainError as exc:
        return _error(str(exc))
    c.refresh_from_db()
    return JsonResponse(_cobro(request, c))
