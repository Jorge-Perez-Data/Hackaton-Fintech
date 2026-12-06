import re
import secrets

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.shortcuts import redirect, render
from django.urls import reverse

from cobros.models import Receptor
from cobros.utils import make_qr_svg
from cuentas import legal
from cobros.supabase_sync import registrar_auditoria, sync_receptor
from cobros.bancos import bancos_payku
from cobros.utils import TIPOS_CUENTA, normalize_phone, normalize_rut, validate_chilean_rut


def _unique_alias(base: str) -> str:
    slug = re.sub(r"[^a-z0-9]", "", (base or "usuario").lower())[:20] or "usuario"
    if not Receptor.objects.filter(alias=slug).exists():
        return slug
    return f"{slug}{secrets.randbelow(900) + 100}"


def login_view(request):
    if request.user.is_authenticated:
        return redirect("cobros:lista")
    if request.method == "POST":
        identifier = request.POST.get("identifier", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=identifier, password=password)
        if user is not None:
            login(request, user)
            return redirect(request.GET.get("next") or "cobros:lista")
        messages.error(request, "Credenciales inválidas. Revisa tu correo o RUT y la contraseña.")
    return render(request, "cuentas/login.html", {"hide_nav": True})


def sso_login_view(request, provider: str):
    """Google / Apple no están integrados: la ruta queda cerrada para no abrir sesiones sin verificar."""
    messages.info(request, "Por ahora entra con tu correo o RUT.")
    return redirect("cuentas:login")


def logout_view(request):
    logout(request)
    return redirect("cuentas:login")


def registro_view(request):
    if request.user.is_authenticated:
        return redirect("cobros:lista")
    if request.method == "POST":
        nombre = request.POST.get("nombre", "").strip()
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        if not nombre or not email or len(password) < 6:
            messages.error(request, "Completa nombre, correo y una contraseña de al menos 6 caracteres.")
        elif not (request.POST.get("acepta_terminos") and request.POST.get("acepta_privacidad")):
            messages.error(request, "Para crear tu cuenta debes aceptar los Términos y Condiciones y la Política de Privacidad.")
        elif User.objects.filter(email__iexact=email).exists() or User.objects.filter(username__iexact=email).exists():
            messages.error(request, "Ya existe una cuenta registrada con ese correo.")
        else:
            partes = nombre.split(" ", 1)
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                first_name=partes[0],
                last_name=partes[1] if len(partes) > 1 else "",
            )
            receptor = Receptor.objects.create(user=user, alias=_unique_alias(nombre))
            legal.registrar(request, user, "terminos")
            legal.registrar(request, user, "privacidad")
            if request.POST.get("acepta_comunicaciones"):
                legal.registrar(request, user, "comunicaciones")
            sb_rec_id = sync_receptor(receptor)
            registrar_auditoria(actor_tipo="usuario", accion="registro_usuario", entidad="receptor", entidad_id=sb_rec_id, detalle={"alias": receptor.alias})
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, "Cuenta creada. Completa tus datos de receptor para empezar a cobrar.")
            return redirect("cuentas:alta_receptor")
    return render(request, "cuentas/registro.html", {"hide_nav": True, "form": request.POST})


@login_required
def alta_receptor_view(request):
    receptor, _ = Receptor.objects.get_or_create(
        user=request.user,
        defaults={"alias": _unique_alias(request.user.first_name or request.user.username)},
    )
    if request.method == "POST":
        rut_raw = request.POST.get("rut", "").strip()
        banco = request.POST.get("banco", "").strip()
        tipo_cuenta = request.POST.get("tipo_cuenta", "").strip()
        numero_cuenta = request.POST.get("numero_cuenta", "").strip()
        alias = re.sub(r"[^a-z0-9_-]", "", request.POST.get("alias", "").strip().lower())
        telefono = normalize_phone(request.POST.get("telefono", "").strip())

        if not validate_chilean_rut(rut_raw):
            messages.error(request, "El RUT ingresado no es válido (revisa el dígito verificador, ej. 18.456.789-K).")
        elif not alias:
            messages.error(request, "Ingresa un alias válido (solo letras, números o guion).")
        elif Receptor.objects.exclude(pk=receptor.pk).filter(alias=alias).exists():
            messages.error(request, f"El alias @{alias} ya está ocupado. Elige otro.")
        elif banco and banco not in {n for n, _ in bancos_payku()} and banco != receptor.banco:
            messages.error(request, "Elige un banco de la lista.")
        elif not banco or not (numero_cuenta or receptor.numero_cuenta) or not telefono:
            messages.error(request, "Completa banco, número de cuenta y teléfono.")
        else:
            receptor.rut = normalize_rut(rut_raw)
            receptor.banco = banco
            receptor.tipo_cuenta = tipo_cuenta or "Cuenta Vista"
            if numero_cuenta:  # vacío = mantener la cuenta guardada (no se muestra completa)
                receptor.numero_cuenta = re.sub(r"[^0-9]", "", numero_cuenta)
            receptor.alias = alias
            receptor.telefono = telefono
            receptor.verificado = True
            receptor.limite_monto_clp = 2_000_000
            receptor.save()
            sb_rec_id = sync_receptor(receptor)
            registrar_auditoria(actor_tipo="usuario", accion="alta_receptor", entidad="receptor", entidad_id=sb_rec_id, detalle={"alias": receptor.alias, "banco": receptor.banco})
            messages.success(request, "Perfil de receptor guardado. Ya puedes cobrar con QR.")
            return redirect("cobros:crear")

    qr_fijo_url = request.build_absolute_uri(reverse("publico:qr_fijo", args=[receptor.alias]))
    return render(
        request,
        "cuentas/alta_receptor.html",
        {
            "receptor": receptor,
            "qr_fijo_url": qr_fijo_url,
            "qr_fijo_svg": make_qr_svg(qr_fijo_url),
            "bancos": [(n, n) for n, _ in bancos_payku()],
            "tipos_cuenta": TIPOS_CUENTA,
            "active_tab": "perfil",
        },
    )
