"""
Puente oficial entre Django y las 12 tablas + vista saldo_receptor de Supabase (public.*).

Opera sobre HTTPS PostgREST usando SUPABASE_URL + SUPABASE_SECRET_KEY (sin depender de IPv6
ni de abrir puerto 5432). Todas las operaciones respetan estrictamente los CHECK y UNIQUE
constraints del esquema Postgres en Supabase y son idempotentes vía natural keys.
"""

import logging
import re

from cobros.supabase_client import SupabaseRestClient, get_supabase_client, is_supabase_enabled

logger = logging.getLogger(__name__)

# Mapeo a receptor.tipo_cuenta CHECK (1, 2, 3)
TIPO_CUENTA_TO_INT = {
    "Cuenta Corriente": 1,
    "Cuenta Vista": 2,
    "CuentaRUT": 2,
    "Cuenta de Ahorro": 3,
}

# Mapeo a solicitud_cobro.estado CHECK
SOLICITUD_ESTADO_MAP = {
    "propuesta": "borrador",
    "borrador": "borrador",
    "pendiente": "pendiente",
    "parcial": "parcial",
    "pagada": "pagada",
    "vencida": "vencida",
    "cancelada": "cancelada",
    "reembolsada": "reembolsada",
}

# Mapeo a parte.estado CHECK
PARTE_ESTADO_MAP = {
    "pendiente": "pendiente",
    "iniciada": "pendiente",
    "pagada": "pagada",
    "rechazada": "rechazada",
    "vencida": "vencida",
    "reembolsada": "reembolsada",
}

# Mapeo a evento_pago.origen CHECK
EVENTO_ORIGEN_MAP = {
    "webhook": "webhook",
    "polling": "sondeo",
    "sondeo": "sondeo",
    "manual": "manual",
    "mcp": "manual",
}


def sanitize_alias_for_supabase(alias: str) -> str:
    """Cumple estrictamente CHECK (alias ~ '^[a-z0-9_]{3,30}$')."""
    clean = re.sub(r"[^a-z0-9_]", "_", (alias or "usr").lower())
    clean = re.sub(r"_+", "_", clean).strip("_") or "usr"
    if len(clean) < 3:
        clean = f"usr_{clean}"
    return clean[:30]


def mask_account(numero: str) -> str:
    digits = (numero or "").strip()
    if len(digits) <= 4:
        return f"****{digits or '0000'}"
    return f"****{digits[-4:]}"


def map_solicitud_origen(solicitud, explicit_origen: str | None = None) -> str:
    if explicit_origen in ("manual", "boleta", "mensaje", "agente", "qr_fijo"):
        return explicit_origen
    if solicitud.categoria == "qr_fijo":
        return "qr_fijo"
    if solicitud.modo == "receipt":
        return "boleta"
    if solicitud.estado == "propuesta":
        return "agente"
    return "manual"


def parte_public_token(parte) -> str:
    return f"{parte.solicitud.token_publico}-p{parte.id}"


def _client_or_none(client: SupabaseRestClient | None = None) -> SupabaseRestClient | None:
    if client is not None:
        return client
    if not is_supabase_enabled():
        return None
    return get_supabase_client()


def sync_usuario(user, telefono: str | None = None, *, client: SupabaseRestClient | None = None, raise_errors: bool = False) -> int | None:
    sb = _client_or_none(client)
    if sb is None:
        return None
    try:
        email = (user.email or user.username or "").strip().lower()
        nombre = (user.get_full_name() or user.first_name or user.username or "Usuario").strip()
        payload = {
            "email": email,
            "nombre": nombre,
            "telefono": (telefono or "").strip() or None,
        }
        rows = sb.upsert("usuario", payload, on_conflict="email")
        return rows[0]["id"] if rows else None
    except Exception as exc:
        logger.warning("Supabase sync_usuario falló para %s: %s", getattr(user, "email", "?"), exc)
        if raise_errors:
            raise
        return None


def sync_receptor(receptor, *, client: SupabaseRestClient | None = None, raise_errors: bool = False) -> int | None:
    sb = _client_or_none(client)
    if sb is None:
        return None
    try:
        usuario_id = sync_usuario(receptor.user, telefono=receptor.telefono, client=sb, raise_errors=raise_errors)
        if not usuario_id:
            return None
        numero = (receptor.numero_cuenta or "0000").strip()
        payload = {
            "usuario_id": usuario_id,
            "alias": sanitize_alias_for_supabase(receptor.alias),
            "rut": (receptor.rut or "pendiente").strip(),
            "titular": (receptor.user.get_full_name() or receptor.user.username or receptor.alias).strip(),
            "banco_codigo": (receptor.banco or "pendiente").strip(),
            "tipo_cuenta": TIPO_CUENTA_TO_INT.get(receptor.tipo_cuenta, 2),
            "numero_cuenta": numero,
            "cuenta_enmascarada": mask_account(numero),
            "estado_verificacion": "verificado" if receptor.verificado else "pendiente",
            "situacion_tributaria": "no_declarada",
            "limite_por_cobro": max(1, int(receptor.limite_monto_clp or 100_000)),
            "limite_diario": max(300_000, int(receptor.limite_monto_clp or 300_000)),
        }
        rows = sb.upsert("receptor", payload, on_conflict="usuario_id")
        return rows[0]["id"] if rows else None
    except Exception as exc:
        logger.warning("Supabase sync_receptor falló para @%s: %s", receptor.alias, exc)
        if raise_errors:
            raise
        return None


def sync_solicitud_cobro(
    solicitud,
    *,
    origen: str | None = None,
    boleta_meta: dict | None = None,
    client: SupabaseRestClient | None = None,
    raise_errors: bool = False,
) -> int | None:
    sb = _client_or_none(client)
    if sb is None:
        return None
    try:
        receptor_id = sync_receptor(solicitud.receptor, client=sb, raise_errors=raise_errors)
        if not receptor_id:
            return None
        clave_idem = solicitud.idempotency_key or solicitud.codigo
        payload = {
            "receptor_id": receptor_id,
            "concepto": solicitud.concepto or "",
            "categoria": solicitud.categoria or "general",
            "monto_total": max(1, int(solicitud.monto_total_clp)),
            "moneda": "CLP",
            "estado": SOLICITUD_ESTADO_MAP.get(solicitud.estado, "pendiente"),
            "origen": map_solicitud_origen(solicitud, origen),
            "vence_en": solicitud.vence_en.isoformat() if solicitud.vence_en else None,
            "clave_idempotencia": clave_idem,
            "propina_modo": getattr(solicitud, "propina_modo", "ninguna") or "ninguna",
        }
        rows = sb.upsert("solicitud_cobro", payload, on_conflict="clave_idempotencia")
        sb_sol_id = rows[0]["id"] if rows else None
        if not sb_sol_id:
            return None

        # Sincronizar partes asociadas
        parte_id_map: dict[int, int] = {}
        for parte in solicitud.partes.all():
            sb_pid = sync_parte(parte, sb_solicitud_id=sb_sol_id, client=sb, raise_errors=raise_errors)
            if sb_pid:
                parte_id_map[parte.id] = sb_pid

        # Sincronizar boleta + items + item_parte si aplica
        if solicitud.modo == "receipt" or solicitud.items.exists():
            sync_boleta_e_items(
                solicitud,
                sb_solicitud_id=sb_sol_id,
                parte_id_map=parte_id_map,
                boleta_meta=boleta_meta,
                client=sb,
                raise_errors=raise_errors,
            )

        return sb_sol_id
    except Exception as exc:
        logger.warning("Supabase sync_solicitud_cobro falló para %s: %s", solicitud.codigo, exc)
        if raise_errors:
            raise
        return None


def sync_contacto(contacto, *, client: SupabaseRestClient | None = None, raise_errors: bool = False) -> int | None:
    sb = _client_or_none(client)
    if sb is None:
        return None
    try:
        sb_receptor_id = sync_receptor(contacto.receptor, client=sb, raise_errors=raise_errors)
        if not sb_receptor_id:
            return None
        vinculado = None
        if contacto.receptor_vinculado_id:
            vinculado = sync_receptor(contacto.receptor_vinculado, client=sb, raise_errors=raise_errors)
        payload = {
            "receptor_id": sb_receptor_id,
            "nombre": contacto.nombre,
            "telefono": contacto.telefono or None,
            "email": contacto.email or None,
            "receptor_vinculado_id": vinculado,
            "favorito": contacto.favorito,
        }
        if contacto.telefono:
            rows = sb.upsert("contacto", payload, on_conflict="receptor_id,telefono")
        else:
            existing = sb.select("contacto", {"select": "id", "receptor_id": f"eq.{sb_receptor_id}", "email": f"eq.{contacto.email}"})
            rows = sb.update("contacto", {"id": f"eq.{existing[0]['id']}"}, payload) if existing else sb.insert("contacto", payload)
        return rows[0]["id"] if rows else None
    except Exception as exc:
        logger.warning("Supabase sync_contacto falló para contacto #%s: %s", contacto.id, exc)
        if raise_errors:
            raise
        return None


def borrar_contacto_supabase(receptor, *, telefono: str = "", email: str = "", client: SupabaseRestClient | None = None) -> None:
    """Quita el espejo de un contacto borrado (o cuyo teléfono cambió)."""
    sb = _client_or_none(client)
    if sb is None:
        return
    try:
        sb_receptor_id = sync_receptor(receptor, client=sb)
        if not sb_receptor_id:
            return
        filtros = {"receptor_id": f"eq.{sb_receptor_id}"}
        if telefono:
            filtros["telefono"] = f"eq.{telefono}"
        elif email:
            filtros["email"] = f"eq.{email}"
        else:
            return
        sb.delete("contacto", filtros)
    except Exception as exc:
        logger.warning("Supabase borrar_contacto falló: %s", exc)


def sync_parte(
    parte,
    *,
    sb_solicitud_id: int | None = None,
    client: SupabaseRestClient | None = None,
    raise_errors: bool = False,
) -> int | None:
    sb = _client_or_none(client)
    if sb is None:
        return None
    try:
        if sb_solicitud_id is None:
            clave_idem = parte.solicitud.idempotency_key or parte.solicitud.codigo
            existing = sb.select("solicitud_cobro", {"select": "id", "clave_idempotencia": f"eq.{clave_idem}"})
            if existing:
                sb_solicitud_id = existing[0]["id"]
            else:
                sb_solicitud_id = sync_solicitud_cobro(parte.solicitud, client=sb, raise_errors=raise_errors)
        if not sb_solicitud_id:
            return None

        payload = {
            "solicitud_id": sb_solicitud_id,
            "alias_pagador": parte.pagador_alias or "Pagador",
            "monto": max(1, int(parte.monto_clp)),
            "estado": PARTE_ESTADO_MAP.get(parte.estado, "pendiente"),
            "token_publico": parte_public_token(parte),
            "proveedor": parte.provider_name or "payku",
            "proveedor_tx_id": (parte.provider_tx_id or "").strip() or None,
            "proveedor_url_pago": (parte.payment_url or "").strip() or None,
            "orden_ext": (parte.provider_order or "").strip() or None,
            "medio_pago": (parte.medio_pago or "").strip() or None,
            "pagado_en": parte.paid_at.isoformat() if parte.paid_at else None,
        }
        if parte.contacto_id:
            payload["contacto_id"] = sync_contacto(parte.contacto, client=sb, raise_errors=raise_errors)
        rows = sb.upsert("parte", payload, on_conflict="token_publico")
        return rows[0]["id"] if rows else None
    except Exception as exc:
        logger.warning("Supabase sync_parte falló para parte #%s: %s", parte.id, exc)
        if raise_errors:
            raise
        return None


def _boleta_lectura_payload(boleta) -> dict:
    """Columnas de supabase/004_boleta_por_consumo.sql (solo si hay lectura guardada)."""
    if boleta is None:
        return {}
    return {
        "comercio": boleta.comercio or None,
        "fecha_emision": boleta.fecha_emision.isoformat() if boleta.fecha_emision else None,
        "tipo_documento": boleta.tipo_documento,
        "proveedor_ia": boleta.proveedor_ia or None,
        "modelo_ia": boleta.modelo_ia or None,
        "latencia_ms": boleta.latencia_ms,
        "advertencias": boleta.advertencias or [],
    }


def sync_boleta_e_items(
    solicitud,
    *,
    sb_solicitud_id: int,
    parte_id_map: dict[int, int] | None = None,
    boleta_meta: dict | None = None,
    client: SupabaseRestClient | None = None,
    raise_errors: bool = False,
) -> int | None:
    sb = _client_or_none(client)
    if sb is None:
        return None
    try:
        existing_boletas = sb.select("boleta", {"select": "id", "solicitud_id": f"eq.{sb_solicitud_id}"})
        if existing_boletas:
            sb_boleta_id = existing_boletas[0]["id"]
        else:
            usuario_id = sync_usuario(solicitud.receptor.user, telefono=solicitud.receptor.telefono, client=sb, raise_errors=raise_errors)
            if not usuario_id:
                return None
            meta = boleta_meta or {}
            b_rows = sb.insert(
                "boleta",
                {
                    "usuario_id": usuario_id,
                    "referencia_imagen": meta.get("referencia_imagen") or f"boleta:{solicitud.codigo}",
                    "extraccion_json": meta.get("extraccion_json") or {"concepto": solicitud.concepto},
                    "total_extraido": int(meta.get("total_extraido") or solicitud.monto_total_clp),
                    "suma_items": int(meta.get("suma_items") or solicitud.subtotal_clp),
                    "propina": int(solicitud.propina_clp or 0),
                    "validada": bool(meta.get("validada", True)),
                    "solicitud_id": sb_solicitud_id,
                    **_boleta_lectura_payload(meta.get("boleta")),
                },
            )
            sb_boleta_id = b_rows[0]["id"] if b_rows else None

        # Se emparejan por orden: una boleta puede repetir el mismo producto y precio
        existing_items = sb.select("item", {"select": "id", "solicitud_id": f"eq.{sb_solicitud_id}", "order": "id.asc"})
        existing_ids = [row["id"] for row in existing_items]

        for pos, it in enumerate(solicitud.items.all()):
            sb_item_id = existing_ids[pos] if pos < len(existing_ids) else None
            if not sb_item_id:
                inserted = sb.insert(
                    "item",
                    {
                        "boleta_id": sb_boleta_id,
                        "solicitud_id": sb_solicitud_id,
                        "descripcion": it.descripcion,
                        "cantidad": max(1, int(it.cantidad or 1)),
                        "precio_unitario": max(0, int(it.precio_unitario_clp if it.precio_unitario_clp is not None else it.monto_clp)),
                        "monto": max(0, int(it.monto_clp)),
                    },
                )
                sb_item_id = inserted[0]["id"] if inserted else None
            if not sb_item_id:
                continue

            asignaciones = [(a.parte, a.monto_asignado_clp) for a in it.asignaciones.select_related("parte")]
            if not asignaciones and it.parte_id:
                asignaciones = [(it.parte, it.monto_clp)]
            for parte, monto in asignaciones:
                sb_parte_id = (parte_id_map or {}).get(parte.id)
                if not sb_parte_id:
                    sb_parte_id = sync_parte(parte, sb_solicitud_id=sb_solicitud_id, client=sb, raise_errors=raise_errors)
                if sb_parte_id:
                    sb.upsert(
                        "item_parte",
                        {"item_id": sb_item_id, "parte_id": sb_parte_id, "monto_asignado": max(0, int(monto))},
                        on_conflict="item_id,parte_id",
                    )
        return sb_boleta_id
    except Exception as exc:
        logger.warning("Supabase sync_boleta_e_items falló para %s: %s", solicitud.codigo, exc)
        if raise_errors:
            raise
        return None


def sync_evento_pago(evento, *, client: SupabaseRestClient | None = None, raise_errors: bool = False) -> int | None:
    sb = _client_or_none(client)
    if sb is None or not evento.parte_id:
        return None
    try:
        sb_parte_id = sync_parte(evento.parte, client=sb, raise_errors=raise_errors)
        if not sb_parte_id:
            return None
        vkey = (evento.provider_event_key or "").strip() or f"django-ev-{evento.id}"
        existing = sb.select("evento_pago", {"select": "id", "verification_key": f"eq.{vkey}"})
        if existing:
            return existing[0]["id"]
        rows = sb.insert(
            "evento_pago",
            {
                "parte_id": sb_parte_id,
                "origen": EVENTO_ORIGEN_MAP.get(evento.origen, "manual"),
                "estado_reportado": evento.estado_reportado or "unknown",
                "verification_key": vkey,
                "payload": evento.payload_sanitizado or {},
            },
        )
        return rows[0]["id"] if rows else None
    except Exception as exc:
        logger.warning("Supabase sync_evento_pago falló para evento #%s: %s", evento.id, exc)
        if raise_errors:
            raise
        return None


def registrar_auditoria(
    *,
    actor_tipo: str,
    accion: str,
    entidad: str,
    entidad_id: int | None = None,
    actor_id: int | None = None,
    detalle: dict | None = None,
    client: SupabaseRestClient | None = None,
) -> int | None:
    sb = _client_or_none(client)
    if sb is None:
        return None
    try:
        safe_actor = actor_tipo if actor_tipo in ("usuario", "agente", "sistema") else "sistema"
        rows = sb.insert(
            "auditoria",
            {
                "actor_tipo": safe_actor,
                "actor_id": actor_id,
                "accion": accion,
                "entidad": entidad,
                "entidad_id": entidad_id,
                "detalle": detalle or {},
            },
        )
        return rows[0]["id"] if rows else None
    except Exception as exc:
        logger.warning("Supabase registrar_auditoria falló (%s): %s", accion, exc)
        return None


def sync_payout(payout, *, client: SupabaseRestClient | None = None, raise_errors: bool = False) -> int | None:
    """Refleja un retiro en public.payout y public.payout_parte (alimenta la vista saldo_receptor)."""
    sb = _client_or_none(client)
    if sb is None:
        return None
    try:
        sb_receptor_id = sync_receptor(payout.receptor, client=sb, raise_errors=raise_errors)
        if not sb_receptor_id:
            return None
        rows = sb.upsert(
            "payout",
            {
                "receptor_id": sb_receptor_id,
                "monto": max(1, int(payout.monto_clp)),
                "estado": payout.estado,
                "proveedor_payout_id": payout.provider_payout_id or None,
                "orden": payout.provider_order,
                "motivo": "retiro",
            },
            on_conflict="orden",
        )
        sb_payout_id = rows[0]["id"] if rows else None
        if not sb_payout_id:
            return None
        sb.delete("payout_parte", {"payout_id": f"eq.{sb_payout_id}"})
        for link in payout.partes.select_related("parte__solicitud"):
            sb_parte_id = sync_parte(link.parte, client=sb, raise_errors=raise_errors)
            if sb_parte_id:
                sb.upsert("payout_parte", {"payout_id": sb_payout_id, "parte_id": sb_parte_id}, on_conflict="parte_id")
        return sb_payout_id
    except Exception as exc:
        logger.warning("Supabase sync_payout falló para %s: %s", payout.provider_order, exc)
        if raise_errors:
            raise
        return None


def get_saldo_receptor(receptor, *, client: SupabaseRestClient | None = None) -> dict | None:
    """Consulta en vivo la vista public.saldo_receptor de Supabase."""
    sb = _client_or_none(client)
    if sb is None:
        return None
    try:
        alias = sanitize_alias_for_supabase(receptor.alias)
        recs = sb.select("receptor", {"select": "id", "alias": f"eq.{alias}"})
        if not recs:
            return None
        sb_rec_id = recs[0]["id"]
        rows = sb.select("saldo_receptor", {"select": "receptor_id,por_retirar,retirado", "receptor_id": f"eq.{sb_rec_id}"})
        if not rows:
            return {"receptor_id": sb_rec_id, "por_retirar": 0, "retirado": 0}
        row = rows[0]
        return {
            "receptor_id": row["receptor_id"],
            "por_retirar": int(row.get("por_retirar") or 0),
            "retirado": int(row.get("retirado") or 0),
        }
    except Exception as exc:
        logger.warning("Supabase get_saldo_receptor falló para @%s: %s", receptor.alias, exc)
        return None


def sync_all_local_to_supabase(*, client: SupabaseRestClient | None = None) -> dict[str, int]:
    """Sincroniza de forma idempotente todos los registros locales Django hacia Supabase."""
    from cobros.models import EventoPago, Receptor, SolicitudCobro

    sb = client or get_supabase_client()
    counts = {"receptores": 0, "solicitudes": 0, "eventos": 0}

    for rec in Receptor.objects.select_related("user").all():
        if sync_receptor(rec, client=sb, raise_errors=True):
            counts["receptores"] += 1

    for sol in SolicitudCobro.objects.select_related("receptor__user").prefetch_related("partes", "items__parte").all():
        if sync_solicitud_cobro(sol, client=sb, raise_errors=True):
            counts["solicitudes"] += 1

    for ev in EventoPago.objects.select_related("parte__solicitud").filter(parte__isnull=False):
        if sync_evento_pago(ev, client=sb, raise_errors=True):
            counts["eventos"] += 1

    return counts
