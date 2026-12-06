import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from boletas.parser import scan_receipt_image
from cobros.consumo import RepartoError, crear_cobro_por_consumo
from cobros.views import _get_receptor

SESSION_KEY = "boleta_lectura"
MAX_FOTO_BYTES = 8 * 1024 * 1024


@login_required
def escanear_boleta_view(request):
    receptor = _get_receptor(request.user)
    lectura = None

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
                    messages.error(request, "La foto pesa más de 8 MB. Prueba con una más liviana.")
                else:
                    lectura = scan_receipt_image(f.read(), f.content_type or "image/jpeg", f.name)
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
            "contactos_json": [{"id": c.id, "nombre": c.nombre} for c in receptor.contactos.all()] if lectura else [],
            "active_tab": "boletas",
        },
    )
