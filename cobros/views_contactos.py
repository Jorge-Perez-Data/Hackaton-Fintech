from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from cobros.models import Contacto
from cobros.services import DomainError, eliminar_contacto, guardar_contacto
from cobros.views import _get_receptor


@login_required
@require_http_methods(["GET", "POST"])
def contactos_view(request):
    receptor = _get_receptor(request.user)
    if request.method == "POST":
        action = request.POST.get("action", "add")
        if action == "fav":
            c = get_object_or_404(Contacto, pk=request.POST.get("contacto_id"), receptor=receptor)
            c.favorito = not c.favorito
            guardar_contacto(receptor=receptor, nombre=c.nombre, telefono=c.telefono, email=c.email, favorito=c.favorito, contacto=c)
        else:
            try:
                c = guardar_contacto(
                    receptor=receptor,
                    nombre=request.POST.get("nombre", ""),
                    telefono=request.POST.get("telefono", ""),
                    email=request.POST.get("email", ""),
                    favorito=request.POST.get("favorito") == "on",
                )
                messages.success(request, f"{c.nombre} quedó en tus contactos.")
            except DomainError as exc:
                messages.error(request, str(exc))
        nxt = request.POST.get("next", "")
        if nxt.startswith("/") and not nxt.startswith("//"):
            return redirect(nxt)
        return redirect("cobros:contactos")

    q = request.GET.get("q", "").strip()
    contactos = receptor.contactos.select_related("receptor_vinculado")
    if q:
        contactos = contactos.filter(Q(nombre__icontains=q) | Q(telefono__icontains=q) | Q(email__icontains=q))
    return render(request, "cobros/contactos.html", {
        "receptor": receptor, "contactos": contactos, "query": q, "active_tab": "contactos",
    })


@login_required
@require_http_methods(["GET", "POST"])
def contacto_editar_view(request, contacto_id: int):
    receptor = _get_receptor(request.user)
    contacto = get_object_or_404(Contacto, pk=contacto_id, receptor=receptor)
    if request.method == "POST":
        try:
            if request.POST.get("action") == "delete":
                nombre = contacto.nombre
                eliminar_contacto(receptor=receptor, contacto=contacto)
                messages.success(request, f"Eliminaste a {nombre}.")
            else:
                guardar_contacto(
                    receptor=receptor, contacto=contacto,
                    nombre=request.POST.get("nombre", ""),
                    telefono=request.POST.get("telefono", ""),
                    email=request.POST.get("email", ""),
                    favorito=request.POST.get("favorito") == "on",
                )
                messages.success(request, "Contacto actualizado.")
            return redirect("cobros:contactos")
        except DomainError as exc:
            messages.error(request, str(exc))
    partes = contacto.partes.select_related("solicitud").order_by("-created_at")[:10]
    return render(request, "cobros/contacto_editar.html", {
        "receptor": receptor, "contacto": contacto, "partes": partes, "active_tab": "contactos",
    })
