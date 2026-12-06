import json
import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from boletas.parser import OCRError, scan_receipt_image
from cobros.consumo import RepartoError, crear_cobro_por_consumo
from cobros.views import _get_receptor

SESSION_KEY = "boleta_lectura"
MAX_FOTO_BYTES = 25 * 1024 * 1024


def _fecha_cl(valor) -> str:
    """'2026-12-06' → '06-12-2026'. Si no viene en ISO, se muestra tal cual."""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(valor or ""))
    return f"{m[3]}-{m[2]}-{m[1]}" if m else str(valor or "")


@login_required
def escanear_boleta_view(request):
    receptor = _get_receptor(request.user)
    lectura = None
    reintento = None

    if request.method == "POST":
        action = request.POST.get("action", "scan")

        if action in ("scan", "demo"):
            f = request.FILES.get("boleta")
            try:
                if action == "demo":
                    lectura = scan_receipt_image(b"", "image/jpeg", "ejemplo.jpg", sin_red=True)
                elif not f:
                    messages.error(request, "Elige una foto de la boleta.")
                elif f.size > MAX_FOTO_BYTES:
                    messages.error(request, "La foto pesa más de 25 MB. Prueba con una más liviana.")
                else:
                    lectura = scan_receipt_image(f.read(), f.content_type or "image/jpeg", f.name)
            except OCRError as exc:
                if exc.reintentar_foto:  # 422 del OCR: la foto no sirve, volver a la cámara con consejos
                    reintento = {"mensaje": str(exc), "consejos": exc.consejos}
                else:
                    messages.error(request, f"No pudimos leer la boleta: {exc}")
            except Exception as exc:
                messages.error(request, f"No pudimos leer la boleta: {exc}")
            if lectura:
                # La imagen no se guarda: solo el resultado, para el paso final
                request.session[SESSION_KEY] = lectura

        elif action == "emit":
            lectura = request.session.get(SESSION_KEY)
            try:
                data = json.loads(request.POST.get("payload") or "{}")
                sol = crear_cobro_por_consumo(
                    receptor=receptor,
                    concepto=request.POST.get("concepto", ""),
                    items_raw=data.get("items") or [],
                    personas=data.get("personas") or [],
                    asignaciones=data.get("asignaciones") or [],
                    propina_clp=int(data.get("propina_clp") or 0),
                    propina_modo=str(data.get("propina_modo") or "ninguna"),
                    contacto_ids=data.get("contacto_ids") or [],
                    yo_index=data.get("yo_index"),
                    lectura=lectura,
                )
                request.session.pop(SESSION_KEY, None)
                return redirect("cobros:detalle", solicitud_id=sol.id)
            except (ValueError, TypeError, RepartoError) as exc:
                messages.error(request, str(exc))

    return render(
        request,
        "boletas/escanear.html",
        {
            "receptor": receptor,
            "lectura": lectura,
            "reintento": reintento,
            "fecha_emision": _fecha_cl((lectura or {}).get("fecha_emision")),
            "yo_nombre": (request.user.first_name or "").strip().split(" ")[0] or receptor.alias or "Yo",
            "contactos_json": [{"id": c.id, "nombre": c.nombre} for c in receptor.contactos.all()] if lectura else [],
            "active_tab": "boletas",
        },
    )
