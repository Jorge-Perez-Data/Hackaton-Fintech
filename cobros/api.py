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
from django.core import signing
from django.http import JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from boletas.parser import OCRError, scan_receipt_image
from cobros.consumo import RepartoError, crear_cobro_por_consumo
import unicodedata

from cobros.models import Contacto, LlaveApi, Receptor, SolicitudCobro
from cobros.services import DomainError, cancelar_solicitud, crear_solicitud_cobro, vencer_cobros_de

MAX_FOTO_BYTES = 25 * 1024 * 1024  # igual que la pantalla de boletas
PREFIJO = "sdp_"
PREFIJO_CHAT = "sdpt_"
SALT_CHAT = "sdpay.api.chat"
TTL_CHAT_SEG = 60 * 60  # el token del chat de la app vive una hora


def token_chat(receptor) -> str:
    """Token temporal y firmado para que el agente del chat actúe por este receptor durante la conversación.
    No se guarda en la base: vence solo. No sirve para cancelar cobros."""
    return PREFIJO_CHAT + signing.dumps({"r": receptor.pk}, salt=SALT_CHAT, compress=True)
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
        request.via_chat = False
        if llave.startswith(PREFIJO_CHAT):
            try:
                rid = signing.loads(llave[len(PREFIJO_CHAT):], salt=SALT_CHAT, max_age=TTL_CHAT_SEG)["r"]
            except (signing.BadSignature, KeyError, TypeError):
                return _error("La sesión del chat venció. Recarga el asistente.", 401)
            receptor = Receptor.objects.select_related("user").filter(pk=rid).first()
            if receptor is None or not receptor.user.is_active:
                return _error("La sesión del chat venció. Recarga el asistente.", 401)
            request.receptor, request.via_chat = receptor, True
            return vista(request, *args, **kwargs)
        obj = None
        if llave.startswith(PREFIJO):
            obj = LlaveApi.objects.select_related("receptor__user").filter(hash=hash_llave(llave), revocada=False).first()
        if obj is None or not obj.receptor.user.is_active:
            return _error("Llave inválida o revocada. Crea una nueva en tu perfil de SD Pay.", 401)
        LlaveApi.objects.filter(pk=obj.pk).update(ultimo_uso=timezone.now())
        request.receptor = obj.receptor
        return vista(request, *args, **kwargs)
    return envoltura


def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(t.replace("@", " ").split())


ES_YO = {"yo", "me", "mi", "yo mismo", "yo misma"}


def resolver_personas(receptor, personas: list, omitir: set | None = None) -> list:
    """Cada nombre se busca en los contactos del receptor: nombre completo, luego primer nombre o
    inicio del nombre si hay uno solo que calce. Si hay más de uno, pide precisar (el asistente pregunta)."""
    contactos = list(Contacto.objects.filter(receptor=receptor))
    salida = []
    for k, nombre in enumerate(personas):
        n = _norm(nombre)
        if (omitir and k in omitir) or not n or n in ES_YO:
            salida.append(None)
            continue
        exactos = [c for c in contactos if _norm(c.nombre) == n]
        cands = exactos or [c for c in contactos if _norm(c.nombre).split(" ")[0] == n.split(" ")[0] and
                            all(p in _norm(c.nombre).split(" ") for p in n.split(" "))]
        cands = cands or [c for c in contactos if _norm(c.nombre).startswith(n)]
        if len(cands) > 1:
            favs = [c for c in cands if c.favorito]
            if len(favs) == 1:
                cands = favs
            else:
                raise DomainError(f"«{nombre}» calza con varios contactos: {', '.join(c.nombre for c in cands)}. ¿Cuál es?")
        salida.append(cands[0] if cands else None)
    return salida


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
            {"nombre": p.pagador_alias, "monto_clp": p.monto_clp, "estado": p.estado, "es_contacto": bool(p.contacto_id),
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
    """Contactos del receptor: base para saber a quién cobrarle. No expone teléfonos ni correos."""
    qs = request.receptor.contactos.all()
    q = _norm(request.GET.get("q", ""))
    lista = [c for c in qs if not q or q in _norm(c.nombre)]
    return JsonResponse({"contactos": [{"id": c.id, "nombre": c.nombre, "favorito": c.favorito,
                                        "tiene_telefono": bool(c.telefono), "tiene_correo": bool(c.email),
                                        "usa_sdpay": bool(c.receptor_vinculado_id)} for c in lista]})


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
    return JsonResponse(resumen_lectura(lectura))


def resumen_lectura(lectura: dict) -> dict:
    items = [{"indice": k, "descripcion": i.get("descripcion"), "cantidad": i.get("cantidad"),
              "monto_clp": i.get("monto_clp")} for k, i in enumerate(lectura.get("items") or [])]
    return {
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
    }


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
        contactos = resolver_personas(r, personas)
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
            for p, nombre, c in zip(sol.partes.order_by("id"), personas, contactos):
                p.pagador_alias = (c.nombre if c else str(nombre).strip())[:120] or p.pagador_alias
                p.contacto = c
                if c and c.email:
                    p.pagador_email = c.email
                p.save(update_fields=["pagador_alias", "contacto", "pagador_email"])
    except (DomainError, ValueError, TypeError) as exc:
        return _error(str(exc) if isinstance(exc, DomainError) else "Datos inválidos: revisa monto_clp y personas.")
    return JsonResponse(_cobro(request, sol, detalle=True), status=201)


@require_http_methods(["POST"])
@con_llave
def dividir_boleta_view(request):
    """Ítems + personas + quién consumió qué → cobro dividido en estado propuesta."""
    try:
        data = _json(request)
        personas = data.get("personas") or []
        ids = data.get("contacto_ids") or []
        if not ids and isinstance(personas, list):
            yo = {int(data["yo_index"])} if str(data.get("yo_index", "")).lstrip("-").isdigit() else set()
            encontrados = resolver_personas(request.receptor, personas, omitir=yo)
            ids = [c.id if c else None for c in encontrados]
            personas = [c.nombre if c else p for c, p in zip(encontrados, personas)]
        sol = crear_cobro_por_consumo(
            receptor=request.receptor,
            concepto=str(data.get("concepto") or "Boleta compartida"),
            items_raw=data.get("items") or [],
            personas=personas,
            asignaciones=data.get("asignaciones") or [],
            propina_clp=int(data.get("propina_clp") or 0),
            propina_modo=str(data.get("propina_modo") or "ninguna"),
            contacto_ids=ids,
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
    if request.via_chat:
        return _error("Desde el chat no se cancelan cobros: hazlo en la app.", 403)
    c = SolicitudCobro.objects.filter(pk=solicitud_id, receptor=request.receptor).first()
    if c is None:
        return _error("No existe ese cobro.", 404)
    try:
        cancelar_solicitud(receptor=request.receptor, solicitud=c)
    except DomainError as exc:
        return _error(str(exc))
    c.refresh_from_db()
    return JsonResponse(_cobro(request, c))
