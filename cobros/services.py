import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from cobros.models import Contacto, EventoPago, ItemBoleta, Parte, Receptor, SolicitudCobro
from cobros.providers.base import PaymentProvider, PaymentProviderError
from cobros.eventos import emitir_pago_confirmado
from cobros.providers.payku import get_payment_provider
from cobros.supabase_sync import (
    registrar_auditoria,
    sync_boleta_e_items,
    sync_evento_pago,
    sync_parte,
    sync_solicitud_cobro,
)
from cobros.utils import comprobante_url, generate_codigo, generate_public_token


class DomainError(Exception):
    pass


def crear_solicitud_cobro(
    *,
    receptor: Receptor,
    concepto: str,
    modo: str = "single",
    monto_total_clp: int | None = None,
    categoria: str = "general",
    incluir_propina_10: bool = False,
    cantidad_pagadores: int = 1,
    items: list[dict] | None = None,
    minutos_vencimiento: int = 30,
    estado_inicial: str = "pendiente",
    idempotency_key: str | None = None,
    origen: str | None = None,
    boleta_meta: dict | None = None,
    contactos: list[Contacto] | None = None,
) -> SolicitudCobro:
    if idempotency_key:
        existing = SolicitudCobro.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return existing

    if modo == "receipt":
        if not items:
            raise DomainError("El modo boleta requiere al menos un ítem.")
        subtotal = sum(int(i["monto_clp"]) for i in items)
    else:
        if not monto_total_clp or int(monto_total_clp) < 500:
            raise DomainError("El monto debe ser un entero mayor o igual a $500 CLP.")
        subtotal = int(monto_total_clp)

    propina = round(subtotal * 0.10) if incluir_propina_10 else 0
    total = subtotal + propina

    max_allowed = min(settings.MAX_SINGLE_CHARGE_CLP, receptor.limite_monto_clp)
    if total > max_allowed:
        raise DomainError(
            f"Bloqueado por límite antifraude: ${total:,} supera el tope actual de tu cuenta (${max_allowed:,} CLP).".replace(",", ".")
        )

    codigo = generate_codigo()
    token_publico = generate_public_token(codigo)
    vence_en = timezone.now() + timedelta(minutes=max(5, int(minutos_vencimiento)))

    with transaction.atomic():
        sol = SolicitudCobro.objects.create(
            codigo=codigo,
            receptor=receptor,
            modo=modo,
            concepto=concepto.strip()[:200],
            categoria=(categoria or "general").strip()[:64],
            subtotal_clp=subtotal,
            propina_clp=propina,
            monto_total_clp=total,
            estado=estado_inicial,
            token_publico=token_publico,
            idempotency_key=idempotency_key or None,
            vence_en=vence_en,
        )

        if modo == "receipt":
            for it in items or []:
                ItemBoleta.objects.create(
                    solicitud=sol,
                    descripcion=str(it["descripcion"]).strip()[:200],
                    monto_clp=int(it["monto_clp"]),
                    estado="disponible",
                )
        elif modo == "equal" and contactos:
            # Una parte por contacto: así cada persona recibe su propio link de cobro
            if any(c.receptor_id != receptor.id for c in contactos):
                raise DomainError("Solo puedes dividir con tus propios contactos.")
            n = len(contactos)
            base = total // n
            rem = total - (base * n)
            for idx, c in enumerate(contactos):
                Parte.objects.create(
                    solicitud=sol,
                    contacto=c,
                    pagador_alias=c.nombre[:120],
                    pagador_email=c.email or settings.DEFAULT_PAGADOR_EMAIL,
                    monto_clp=base + (rem if idx == n - 1 else 0),
                    estado="pendiente",
                )
        elif modo == "equal":
            n = max(2, int(cantidad_pagadores))
            base = total // n
            rem = total - (base * n)
            for idx in range(n):
                Parte.objects.create(
                    solicitud=sol,
                    pagador_alias=f"Persona {idx + 1}",
                    pagador_email=f"pagador{idx + 1}@{settings.APP_DOMAIN}",
                    monto_clp=base + (rem if idx == n - 1 else 0),
                    estado="pendiente",
                )
        else:
            Parte.objects.create(
                solicitud=sol,
                pagador_alias="Cliente",
                pagador_email=settings.DEFAULT_CLIENTE_EMAIL,
                monto_clp=total,
                estado="pendiente",
            )

    sb_sol_id = sync_solicitud_cobro(sol, origen=origen, boleta_meta=boleta_meta)
    registrar_auditoria(
        actor_tipo="agente" if origen == "agente" else "usuario",
        accion="crear_solicitud_cobro",
        entidad="solicitud_cobro",
        entidad_id=sb_sol_id,
        detalle={"codigo": sol.codigo, "modo": sol.modo, "monto_total": sol.monto_total_clp},
    )
    return sol


def vencer_si_corresponde(solicitud: SolicitudCobro) -> bool:
    """Si ya pasó la fecha, el cobro queda vencido: no acepta más pagos. Lo ya pagado no se toca.
    Los pagos "iniciada" (alguien está en el checkout de Payku) se dejan: si Payku los aprueba, cuentan."""
    if not solicitud.esta_vencida:
        return False
    with transaction.atomic():
        sol = SolicitudCobro.objects.select_for_update().get(pk=solicitud.pk)
        if not sol.esta_vencida:
            return False
        sol.estado = "vencida"
        sol.save(update_fields=["estado"])
        Parte.objects.filter(solicitud=sol, estado__in=["pendiente", "rechazada"]).update(estado="vencida")
        ItemBoleta.objects.filter(solicitud=sol, estado__in=["disponible", "reservado"]).update(estado="disponible", parte=None)
    solicitud.estado = "vencida"
    sb_sol_id = sync_solicitud_cobro(sol)
    if sb_sol_id:
        for p in sol.partes.all():
            sync_parte(p, sb_solicitud_id=sb_sol_id)
    return True


def vencer_cobros_de(receptor: Receptor) -> int:
    ids = SolicitudCobro.objects.filter(
        receptor=receptor, estado__in=["pendiente", "parcial"], vence_en__lt=timezone.now()
    ).values_list("id", flat=True)
    return sum(vencer_si_corresponde(s) for s in SolicitudCobro.objects.filter(id__in=list(ids)))


def iniciar_pago_publico(
    *,
    solicitud: SolicitudCobro,
    pagador_alias: str,
    pagador_email: str,
    item_ids: list[int] | None = None,
    incluir_propina_10: bool = False,
    parte_id: int | None = None,
    provider: PaymentProvider | None = None,
) -> Parte:
    provider = provider or get_payment_provider()

    vencer_si_corresponde(solicitud)
    if solicitud.estado in ("cancelada", "vencida", "pagada", "reembolsada"):
        raise DomainError(f"Este cobro ya no acepta pagos (estado: {solicitud.estado}).")
    if solicitud.estado == "propuesta":
        raise DomainError("Este cobro aún espera confirmación del receptor.")

    locked_items: list[ItemBoleta] = []
    with transaction.atomic():
        if solicitud.modo == "receipt":
            if not item_ids:
                raise DomainError("Selecciona al menos un ítem de la boleta.")
            locked_items = list(
                ItemBoleta.objects.select_for_update().filter(solicitud=solicitud, id__in=item_ids)
            )
            if len(locked_items) != len(set(item_ids)):
                raise DomainError("Ítem inválido para esta boleta.")
            busy = [i.descripcion for i in locked_items if i.estado != "disponible"]
            if busy:
                raise DomainError(f"Ítems ya reservados o pagados: {', '.join(busy)}")
            sub = sum(i.monto_clp for i in locked_items)
            amount = sub + (round(sub * 0.10) if incluir_propina_10 else 0)
            parte = Parte.objects.create(
                solicitud=solicitud,
                pagador_alias=pagador_alias.strip() or "Pagador",
                pagador_email=pagador_email.strip() or settings.DEFAULT_PAGADOR_EMAIL,
                monto_clp=amount,
                estado="iniciada",
                provider_name=provider.name,
            )
            for it in locked_items:
                it.estado = "reservado"
                it.parte = parte
                it.save(update_fields=["estado", "parte"])
        else:
            libres = Parte.objects.select_for_update().filter(solicitud=solicitud, estado__in=["pendiente", "rechazada"])
            if solicitud.modo == "consumo" or parte_id:
                # Cada persona tiene su propio link (?parte=); en "consumo" es obligatorio elegir
                if not parte_id:
                    raise DomainError("Elige tu nombre para ver cuánto te toca.")
                parte = libres.filter(id=parte_id).first()
                if not parte:
                    raise DomainError("Esa parte ya fue pagada o no pertenece a este cobro.")
            else:
                parte = libres.first()
            if not parte:
                raise DomainError("No quedan partes pendientes en este cobro.")
            parte.pagador_alias = pagador_alias.strip() or parte.pagador_alias
            parte.pagador_email = pagador_email.strip() or parte.pagador_email
            parte.estado = "iniciada"
            parte.save(update_fields=["pagador_alias", "pagador_email", "estado"])

        order_code = f"{solicitud.codigo}-P{parte.id}-{secrets.token_hex(2).upper()}"
        parte.provider_order = order_code
        parte.save(update_fields=["provider_order"])

    urlreturn = comprobante_url(parte.id)  # firmado: no expone el id correlativo de la parte
    urlnotify = f"{settings.PUBLIC_BASE_URL}/webhooks/payku/"

    try:
        res = provider.crear_cobro(
            order=order_code,
            order_ext=solicitud.codigo,
            email=parte.pagador_email,
            subject=f"{solicitud.concepto} ({parte.pagador_alias})",
            amount_clp=int(parte.monto_clp),
            urlreturn=urlreturn,
            urlnotify=urlnotify,
            vence_en=solicitud.vence_en,
            marketplace_token=solicitud.receptor.payku_marketplace_token or None,
        )
    except PaymentProviderError as exc:
        with transaction.atomic():
            ItemBoleta.objects.filter(parte=parte).update(estado="disponible", parte=None)
            parte.estado = "rechazada"
            parte.save(update_fields=["estado"])
        raise DomainError(str(exc)) from exc

    parte.provider_tx_id = res.provider_tx_id
    parte.payment_url = res.payment_url
    parte.save(update_fields=["provider_tx_id", "payment_url"])
    sb_pid = sync_parte(parte)
    if solicitud.modo == "receipt":
        sb_sol_id = sync_solicitud_cobro(solicitud)
        if sb_sol_id:
            sync_boleta_e_items(solicitud, sb_solicitud_id=sb_sol_id, parte_id_map={parte.id: sb_pid} if sb_pid else None)
    return parte


def verificar_y_aplicar_estado_parte(
    parte: Parte,
    *,
    origen: str,
    event_key: str | None = None,
    provider: PaymentProvider | None = None,
) -> Parte:
    """Re-consulta al proveedor y aplica el cambio de estado de manera idempotente y atómica."""
    provider = provider or get_payment_provider()
    if event_key and EventoPago.objects.filter(provider_event_key=event_key).exists():
        return parte
    if not parte.provider_tx_id:
        return parte

    status_res = provider.consultar_estado(parte.provider_tx_id)
    reported = status_res.status.lower()

    with transaction.atomic():
        locked = Parte.objects.select_for_update().get(pk=parte.pk)
        if locked.estado in ("pagada", "reembolsada"):  # un aviso atrasado no revive un pago anulado
            return locked

        evento = EventoPago.objects.create(
            parte=locked,
            origen=origen,
            provider_event_key=event_key,
            estado_reportado=reported,
            payload_sanitizado=status_res.raw_sanitized or {},
        )

        if reported == "success":
            if status_res.amount_clp is not None and status_res.amount_clp != locked.monto_clp:
                raise DomainError("Discrepancia de monto entre Payku y el registro interno.")
            locked.estado = "pagada"
            locked.medio_pago = status_res.payment_method or "payku"
            locked.paid_at = timezone.now()
            locked.save(update_fields=["estado", "medio_pago", "paid_at"])
            ItemBoleta.objects.filter(parte=locked).update(estado="pagado")
            emitir_pago_confirmado(locked.id)  # push + correo, cuando se confirma la transacción
        elif reported in ("failed", "rejected"):
            locked.estado = "rechazada"
            locked.save(update_fields=["estado"])
            ItemBoleta.objects.filter(parte=locked).update(estado="disponible", parte=None)

        sol = SolicitudCobro.objects.select_for_update().get(pk=locked.solicitud_id)
        if sol.modo == "receipt":
            items = list(sol.items.all())
            if items and all(i.estado == "pagado" for i in items):
                sol.estado = "pagada"
            elif any(i.estado == "pagado" for i in items):
                sol.estado = "parcial"
        else:
            paid_sum = sum(p.monto_clp for p in sol.partes.all() if p.estado == "pagada")
            if paid_sum >= sol.monto_total_clp and paid_sum > 0:
                sol.estado = "pagada"
            elif paid_sum > 0:
                sol.estado = "parcial"
        sol.save(update_fields=["estado"])

    sync_solicitud_cobro(sol)
    sb_ev_id = sync_evento_pago(evento)
    registrar_auditoria(
        actor_tipo="sistema",
        accion=f"pago_{reported}",
        entidad="evento_pago",
        entidad_id=sb_ev_id,
        detalle={"codigo": sol.codigo, "parte_id": locked.id, "estado": locked.estado, "origen": origen},
    )
    return locked


def guardar_contacto(
    *, receptor: Receptor, nombre: str, telefono: str = "", email: str = "", favorito: bool = False,
    contacto: Contacto | None = None,
) -> Contacto:
    """Crea o actualiza un contacto (único por teléfono) y lo enlaza si esa persona ya usa la app."""
    from cobros.supabase_sync import borrar_contacto_supabase, sync_contacto
    from cobros.utils import normalize_phone

    nombre = (nombre or "").strip()[:120]
    telefono = normalize_phone(telefono) if telefono else ""
    email = (email or "").strip().lower()
    if not nombre:
        raise DomainError("El contacto necesita un nombre.")
    if not telefono and not email:
        raise DomainError("Agrega al menos un teléfono o un correo.")
    if contacto is not None and contacto.receptor_id != receptor.id:
        raise DomainError("Contacto no encontrado.")

    duplicado = Contacto.objects.filter(receptor=receptor, telefono=telefono).first() if telefono else None
    if contacto is None:
        contacto = duplicado or Contacto(receptor=receptor)
    elif duplicado and duplicado.pk != contacto.pk:
        raise DomainError(f"Ya tienes a {duplicado.nombre} con ese teléfono.")

    antes = (contacto.telefono, contacto.email) if contacto.pk else None
    contacto.nombre, contacto.telefono, contacto.email, contacto.favorito = nombre, telefono, email, favorito
    vinculado = Receptor.objects.filter(telefono=telefono).exclude(pk=receptor.pk).first() if telefono else None
    contacto.receptor_vinculado = vinculado
    contacto.save()
    if antes and antes != (telefono, email):
        borrar_contacto_supabase(receptor, telefono=antes[0], email=antes[1])
    sync_contacto(contacto)
    return contacto


def eliminar_contacto(*, receptor: Receptor, contacto: Contacto) -> None:
    from cobros.supabase_sync import borrar_contacto_supabase

    if contacto.receptor_id != receptor.id:
        raise DomainError("Contacto no encontrado.")
    tel, mail = contacto.telefono, contacto.email
    contacto.delete()  # las partes antiguas conservan el nombre (contacto queda en NULL)
    borrar_contacto_supabase(receptor, telefono=tel, email=mail)


def cancelar_solicitud(*, receptor: Receptor, solicitud: SolicitudCobro) -> SolicitudCobro:
    """Cancela un cobro que nadie ha pagado. Con pagos hechos o en curso no se cancela (requeriría reembolso)."""
    if solicitud.receptor_id != receptor.id:
        raise DomainError("Cobro no encontrado.")
    with transaction.atomic():
        sol = SolicitudCobro.objects.select_for_update().get(pk=solicitud.pk)
        if sol.estado not in ("pendiente", "propuesta", "borrador"):
            raise DomainError(f"Este cobro no se puede cancelar (estado: {sol.estado}).")
        partes = list(Parte.objects.select_for_update().filter(solicitud=sol))
        if any(p.estado in ("pagada", "iniciada") for p in partes):
            raise DomainError("Alguien ya pagó o está pagando este cobro, así que no se puede cancelar.")
        Parte.objects.filter(solicitud=sol, estado__in=["pendiente", "rechazada"]).update(estado="vencida")
        ItemBoleta.objects.filter(solicitud=sol).update(estado="disponible", parte=None)
        sol.estado = "cancelada"
        sol.save(update_fields=["estado"])

    sb_sol_id = sync_solicitud_cobro(sol)
    if sb_sol_id:
        for p in sol.partes.all():
            sync_parte(p, sb_solicitud_id=sb_sol_id)
    registrar_auditoria(
        actor_tipo="usuario", accion="cancelar", entidad="solicitud_cobro", entidad_id=sb_sol_id,
        detalle={"codigo": sol.codigo, "monto_total": sol.monto_total_clp},
    )
    return sol


def anular_pago(*, receptor: Receptor, parte: Parte, provider: PaymentProvider | None = None) -> Parte:
    """Devuelve a quien pagó su parte (POST /nullification de Payku). Solo pagos no retirados."""
    provider = provider or get_payment_provider()
    with transaction.atomic():
        locked = Parte.objects.select_for_update().select_related("solicitud").get(pk=parte.pk)
        if locked.solicitud.receptor_id != receptor.id:
            raise DomainError("Pago no encontrado.")
        if locked.estado != "pagada" or not locked.provider_tx_id:
            raise DomainError("Solo se puede anular un pago confirmado.")
        if hasattr(locked, "payout_link"):
            raise DomainError("Este pago ya lo retiraste a tu cuenta, así que no se puede anular desde SD Pay.")
        try:
            resp = provider.reembolsar(locked.provider_tx_id, locked.monto_clp)
        except PaymentProviderError as exc:
            raise DomainError(f"Payku no pudo anular el pago: {exc}") from exc
        locked.estado = "reembolsada"
        locked.save(update_fields=["estado"])
        ItemBoleta.objects.filter(parte=locked).update(estado="disponible", parte=None)
        evento = EventoPago.objects.create(parte=locked, origen="anulacion", estado_reportado="refunded",
                                           payload_sanitizado=resp or {})
        sol = SolicitudCobro.objects.select_for_update().get(pk=locked.solicitud_id)
        partes = list(sol.partes.all())
        pagado = sum(p.monto_clp for p in partes if p.estado == "pagada")
        if pagado >= sol.monto_total_clp and pagado > 0:
            sol.estado = "pagada"
        elif pagado > 0:
            sol.estado = "parcial"
        elif all(p.estado == "reembolsada" for p in partes):
            sol.estado = "reembolsada"
        else:
            sol.estado = "pendiente"
        sol.save(update_fields=["estado"])

    sb_sol_id = sync_solicitud_cobro(sol)
    if sb_sol_id:
        sync_parte(locked, sb_solicitud_id=sb_sol_id)
    sync_evento_pago(evento)
    registrar_auditoria(
        actor_tipo="usuario", accion="anular_pago", entidad="solicitud_cobro", entidad_id=sb_sol_id,
        detalle={"codigo": sol.codigo, "parte_id": locked.id, "monto": locked.monto_clp},
    )
    return locked


def editar_solicitud(*, receptor: Receptor, solicitud: SolicitudCobro, concepto: str, monto_total_clp: int,
                     nombres: list[str] | None = None, minutos_vencimiento: int | None = None) -> SolicitudCobro:
    """Edita un cobro mientras nadie haya pagado ni esté pagando. Los links y QR siguen siendo los mismos."""
    if solicitud.receptor_id != receptor.id:
        raise DomainError("Cobro no encontrado.")
    if solicitud.modo not in ("single", "equal"):
        raise DomainError("Los cobros de boleta no se editan: cancélalo y créalo de nuevo.")
    concepto = (concepto or "").strip()[:200]
    if not concepto:
        raise DomainError("El asunto no puede quedar vacío.")
    total = int(monto_total_clp or 0)
    if total < 500:
        raise DomainError("El monto debe ser un entero mayor o igual a $500 CLP.")
    if total > min(settings.MAX_SINGLE_CHARGE_CLP, receptor.limite_monto_clp):
        raise DomainError("Ese monto supera el tope de tu cuenta.")

    with transaction.atomic():
        sol = SolicitudCobro.objects.select_for_update().get(pk=solicitud.pk)
        if sol.estado not in ("pendiente", "propuesta"):
            raise DomainError(f"Este cobro ya no se puede editar (estado: {sol.estado}).")
        partes = list(Parte.objects.select_for_update().filter(solicitud=sol).order_by("id"))
        if any(p.estado in ("pagada", "iniciada") for p in partes):
            raise DomainError("Alguien ya pagó o está pagando: el cobro ya no se puede editar.")
        if nombres is not None:
            nombres = [str(n).strip()[:120] for n in nombres]
            if len(nombres) != len(partes) or any(not n for n in nombres):
                raise DomainError("Cada persona necesita un nombre.")
        if total < len(partes):
            raise DomainError("El monto es muy chico para dividirlo entre todos.")
        base, resto = divmod(total, len(partes) or 1)
        for idx, p in enumerate(partes):
            p.monto_clp = base + (resto if idx == len(partes) - 1 else 0)
            if nombres is not None:
                p.pagador_alias = nombres[idx]
            p.save(update_fields=["monto_clp", "pagador_alias"])
        sol.concepto = concepto
        sol.subtotal_clp, sol.propina_clp, sol.monto_total_clp = total, 0, total
        campos = ["concepto", "subtotal_clp", "propina_clp", "monto_total_clp"]
        if minutos_vencimiento:
            sol.vence_en = timezone.now() + timedelta(minutes=max(5, int(minutos_vencimiento)))
            campos.append("vence_en")
        sol.save(update_fields=campos)

    sb_sol_id = sync_solicitud_cobro(sol)
    if sb_sol_id:
        for p in partes:
            sync_parte(p, sb_solicitud_id=sb_sol_id)
    registrar_auditoria(actor_tipo="usuario", accion="editar_cobro", entidad="solicitud_cobro", entidad_id=sb_sol_id,
                        detalle={"codigo": sol.codigo, "monto_total": total})
    return sol


def confirmar_propuesta(*, receptor: Receptor, solicitud: SolicitudCobro) -> SolicitudCobro:
    """La persona aprueba en la app un cobro que propuso un asistente. Recién ahí acepta pagos."""
    with transaction.atomic():
        sol = SolicitudCobro.objects.select_for_update().get(pk=solicitud.pk, receptor=receptor)
        if sol.estado != "propuesta":
            raise DomainError("Este cobro ya no espera confirmación.")
        duracion = max(sol.vence_en - sol.created_at, timedelta(minutes=5))
        sol.estado = "pendiente"
        sol.vence_en = timezone.now() + duracion  # el plazo corre desde que se confirma
        sol.save(update_fields=["estado", "vence_en"])
    sb_sol_id = sync_solicitud_cobro(sol)
    registrar_auditoria(actor_tipo="usuario", accion="confirmar_propuesta", entidad="solicitud_cobro",
                        entidad_id=sb_sol_id, detalle={"codigo": sol.codigo, "monto_total": sol.monto_total_clp})
    return sol
