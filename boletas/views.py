from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from boletas.parser import scan_receipt_image
from cobros.services import DomainError, crear_solicitud_cobro
from cobros.views import _get_receptor


@login_required
def escanear_boleta_view(request):
    receptor = _get_receptor(request.user)
    scanned = None

    if request.method == "POST":
        action = request.POST.get("action", "scan")
        if action == "scan" and request.FILES.get("boleta"):
            f = request.FILES["boleta"]
            try:
                scanned = scan_receipt_image(f.read(), f.content_type or "image/jpeg", f.name)
            except Exception as exc:
                messages.error(request, f"Error leyendo boleta: {exc}")
        elif action == "emit":
            descs = request.POST.getlist("item_desc")
            montos = request.POST.getlist("item_monto")
            items = [
                {"descripcion": d.strip(), "monto_clp": int(m)}
                for d, m in zip(descs, montos)
                if d.strip() and str(m).isdigit() and int(m) > 0
            ]
            incluir_propina = request.POST.get("incluir_propina_10") == "on"
            concepto = request.POST.get("concepto", "Boleta compartida").strip()
            try:
                sol = crear_solicitud_cobro(
                    receptor=receptor,
                    concepto=concepto,
                    modo="receipt",
                    categoria="restaurante",
                    items=items,
                    incluir_propina_10=incluir_propina,
                    origen="boleta",
                    boleta_meta={
                        "referencia_imagen": f"boleta:{concepto[:40]}",
                        "extraccion_json": {"concepto": concepto, "items": items},
                        "suma_items": sum(i["monto_clp"] for i in items),
                        "validada": True,
                    },
                )
                return redirect("cobros:detalle", solicitud_id=sol.id)
            except (ValueError, DomainError) as exc:
                messages.error(request, str(exc))

    return render(
        request,
        "boletas/escanear.html",
        {"receptor": receptor, "scanned": scanned, "active_tab": "boletas"},
    )
