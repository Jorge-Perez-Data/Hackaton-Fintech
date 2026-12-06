import re
import secrets

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from cuentas import pin as pin_mod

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


def _siguiente(request) -> str:
    destino = request.GET.get("next") or ""
    return destino if url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}) else reverse("cobros:lista")


def login_view(request):
    if request.user.is_authenticated:
        return redirect("cobros:lista")
    identifier = ""
    if request.method == "POST":
        identifier = request.POST.get("identifier", "").strip()
        clave = request.POST.get("pin", "").strip()
        espera = pin_mod.bloqueado(request, identifier)
        if espera:
            messages.error(request, f"Demasiados intentos. Por seguridad, espera {espera} minutos o recupera tu PIN.")
        else:
            user = authenticate(request, username=identifier, password=clave)
            if user is not None:
                pin_mod.limpiar_fallos(request, identifier)
                login(request, user)
                if not pin_mod.PIN_RE.match(clave):
                    # Cuenta antigua que entró con contraseña: debe crear su PIN antes de seguir
                    request.session[pin_mod.SESION_CREAR_PIN] = True
                    return redirect("cuentas:crear_pin")
                return redirect(_siguiente(request))
            quedan = pin_mod.registrar_fallo(request, identifier)
            if quedan:
                messages.error(request, "Correo, RUT o PIN incorrecto. " + ("Te queda 1 intento." if quedan == 1 else f"Te quedan {quedan} intentos."))
            else:
                messages.error(request, f"Demasiados intentos. Por seguridad, espera {pin_mod.BLOQUEO_SEG // 60} minutos o recupera tu PIN.")
    return render(request, "cuentas/login.html", {"hide_nav": True, "identifier": identifier})


@login_required
def crear_pin_view(request):
    """PIN obligatorio para cuentas creadas con contraseña. También sirve para cambiar el PIN (pide el actual)."""
    obligatorio = bool(request.session.get(pin_mod.SESION_CREAR_PIN))
    if request.method == "POST":
        actual = request.POST.get("pin_actual", "")
        nuevo, repetido = request.POST.get("pin", "").strip(), request.POST.get("pin2", "").strip()
        motivo = None
        if not obligatorio and not request.user.check_password(actual):
            motivo = "Tu PIN actual no es correcto."
        else:
            motivo = pin_mod.validar_pin(nuevo, **pin_mod.datos_personales(request.user))
            if not motivo and nuevo != repetido:
                motivo = "Los PIN no coinciden."
            if not motivo and request.user.check_password(nuevo):
                motivo = "El PIN nuevo debe ser distinto al actual."
        if motivo:
            messages.error(request, motivo)
        else:
            request.user.set_password(nuevo)
            request.user.save(update_fields=["password"])
            update_session_auth_hash(request, request.user)  # no cerrar esta sesión
            request.session.pop(pin_mod.SESION_CREAR_PIN, None)
            registrar_auditoria(actor_tipo="usuario", accion="pin_creado" if obligatorio else "pin_cambiado",
                                entidad="usuario", entidad_id=None, detalle={})
            messages.success(request, "Listo, desde ahora entras con tu PIN." if obligatorio else "Cambiaste tu PIN.")
            return redirect("cobros:lista" if obligatorio else "cuentas:alta_receptor")
    return render(request, "cuentas/crear_pin.html", {"obligatorio": obligatorio, "hide_nav": obligatorio,
                                                       "active_tab": "perfil"})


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
        pin = request.POST.get("pin", "").strip()
        motivo_pin = pin_mod.validar_pin(pin)
        if not nombre or not email:
            messages.error(request, "Completa tu nombre y tu correo.")
        elif motivo_pin:
            messages.error(request, motivo_pin)
        elif pin != request.POST.get("pin2", "").strip():
            messages.error(request, "Los PIN no coinciden.")
        elif not (request.POST.get("acepta_terminos") and request.POST.get("acepta_privacidad")):
            messages.error(request, "Para crear tu cuenta debes aceptar los Términos y Condiciones y la Política de Privacidad.")
        elif User.objects.filter(email__iexact=email).exists() or User.objects.filter(username__iexact=email).exists():
            messages.error(request, "Ya existe una cuenta registrada con ese correo.")
        else:
            partes = nombre.split(" ", 1)
            user = User.objects.create_user(
                username=email,
                email=email,
                password=pin,  # el PIN se guarda con el hash de contraseñas de Django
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


@login_required
def llaves_api_view(request):
    """Llaves personales para conectar un asistente (MCP). La llave completa se muestra una sola vez."""
    from cobros import api as api_mod
    from cobros.models import LlaveApi

    receptor = Receptor.objects.filter(user=request.user).first()
    if receptor is None:
        return redirect("cuentas:alta_receptor")
    nueva = None
    if request.method == "POST":
        accion = request.POST.get("accion")
        if accion == "revocar":
            LlaveApi.objects.filter(receptor=receptor, pk=request.POST.get("id") or 0).update(revocada=True)
            registrar_auditoria(actor_tipo="usuario", accion="llave_api_revocada", entidad="usuario", entidad_id=None, detalle={})
            messages.success(request, "Llave revocada. El asistente que la usaba ya no puede entrar.")
            return redirect("cuentas:llaves_api")
        if not request.user.check_password(request.POST.get("pin", "")):
            messages.error(request, "PIN incorrecto.")
        elif receptor.llaves_api.filter(revocada=False).count() >= 5:
            messages.error(request, "Tienes 5 llaves activas. Revoca una antes de crear otra.")
        else:
            llave, hash_ = api_mod.nueva_llave()
            nombre = (request.POST.get("nombre") or "Asistente").strip()[:60] or "Asistente"
            LlaveApi.objects.create(receptor=receptor, nombre=nombre, prefijo=llave[:10], hash=hash_)
            registrar_auditoria(actor_tipo="usuario", accion="llave_api_creada", entidad="usuario", entidad_id=None, detalle={})
            nueva = llave
    return render(request, "cuentas/llaves_api.html", {
        "llaves": receptor.llaves_api.filter(revocada=False),
        "nueva": nueva,
        "api_url": request.build_absolute_uri("/api/v1/"),
        "active_tab": "perfil",
    })
