"""
Dividir una boleta según lo que consumió cada persona.

El navegador solo propone (quién marcó qué); el monto de cada parte se recalcula
siempre aquí, en enteros CLP, y la suma de las partes debe dar exactamente el total.
"""

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from cobros.models import AsignacionItem, Boleta, Contacto, ItemBoleta, Parte, Receptor, SolicitudCobro
from cobros.supabase_sync import registrar_auditoria, sync_solicitud_cobro
from cobros.utils import generate_codigo, generate_public_token

MAX_PERSONAS = 20
MAX_ITEMS = 60


class RepartoError(ValueError):
    pass


def _repartir_igual(monto: int, n: int) -> list[int]:
    """Divide en n enteros que suman exactamente monto (el resto, $1 a los primeros)."""
    base, resto = divmod(monto, n)
    return [base + (1 if i < resto else 0) for i in range(n)]


def _repartir_proporcional(monto: int, pesos: list[int]) -> list[int]:
    """Método del mayor resto: enteros proporcionales a los pesos que suman exactamente monto."""
    total_pesos = sum(pesos)
    if total_pesos <= 0:
        return _repartir_igual(monto, len(pesos))
    exactos = [monto * p / total_pesos for p in pesos]
    pisos = [int(x) for x in exactos]
    faltan = monto - sum(pisos)
    orden = sorted(range(len(pesos)), key=lambda i: (exactos[i] - pisos[i], -i), reverse=True)
    for i in orden[:faltan]:
        pisos[i] += 1
    return pisos


def normalizar_items(items_raw: list) -> list[dict]:
    items = []
    for it in (items_raw or [])[:MAX_ITEMS]:
        desc = str(it.get("descripcion") or "").strip()[:200]
        try:
            cantidad = max(1, int(it.get("cantidad") or 1))
            monto = int(it.get("monto_clp"))
        except (TypeError, ValueError):
            raise RepartoError("Hay un producto con un monto inválido.")
        if not desc or monto <= 0:
            raise RepartoError("Cada producto necesita nombre y un monto mayor a $0.")
        precio = it.get("precio_unitario_clp")
        try:
            precio = int(precio) if precio not in (None, "") else None
        except (TypeError, ValueError):
            precio = None
        items.append({"descripcion": desc, "cantidad": cantidad, "precio_unitario_clp": precio, "monto_clp": monto})
    if not items:
        raise RepartoError("La boleta no tiene productos.")
    return items


def calcular_reparto(*, items: list[dict], personas: list[str], asignaciones: list[list[int]],
                     propina_clp: int, propina_modo: str) -> list[dict]:
    """Devuelve una fila por persona: consumo, propina, total y el detalle de ítems."""
    nombres = [str(p).strip()[:120] for p in personas]
    if len(nombres) < 1 or len(nombres) > MAX_PERSONAS:
        raise RepartoError(f"Agrega entre 1 y {MAX_PERSONAS} personas.")
    if any(not n for n in nombres) or len({n.lower() for n in nombres}) != len(nombres):
        raise RepartoError("Los nombres de las personas no pueden repetirse ni estar vacíos.")
    if len(asignaciones) != len(items):
        raise RepartoError("Falta indicar quién consumió algunos productos.")
    if propina_modo not in ("ninguna", "igual", "proporcional"):
        raise RepartoError("Modo de propina inválido.")
    subtotal = sum(i["monto_clp"] for i in items)
    propina_clp = 0 if propina_modo == "ninguna" else int(propina_clp or 0)
    if propina_clp < 0 or propina_clp > subtotal // 2:
        raise RepartoError("La propina no puede superar el 50% del consumo.")

    filas = [{"nombre": n, "consumo_clp": 0, "propina_clp": 0, "total_clp": 0, "detalle": []} for n in nombres]
    for idx, (item, quienes) in enumerate(zip(items, asignaciones)):
        quienes = sorted({int(q) for q in (quienes or [])})
        if not quienes:
            raise RepartoError(f"Nadie marcó «{item['descripcion']}». Asígnalo a alguien.")
        if any(q < 0 or q >= len(nombres) for q in quienes):
            raise RepartoError("Asignación inválida.")
        for q, monto in zip(quienes, _repartir_igual(item["monto_clp"], len(quienes))):
            filas[q]["consumo_clp"] += monto
            filas[q]["detalle"].append({"item": idx, "monto_clp": monto, "compartido_entre": len(quienes)})

    if propina_clp:
        if propina_modo == "igual":
            props = _repartir_igual(propina_clp, len(filas))
        else:
            props = _repartir_proporcional(propina_clp, [f["consumo_clp"] for f in filas])
        for f, p in zip(filas, props):
            f["propina_clp"] = p

    for f in filas:
        f["total_clp"] = f["consumo_clp"] + f["propina_clp"]
        if f["total_clp"] < 1:
            raise RepartoError(f"{f['nombre']} no tiene nada que pagar. Quítalo o asígnale algo.")

    assert sum(f["total_clp"] for f in filas) == subtotal + propina_clp
    return filas


def crear_cobro_por_consumo(*, receptor: Receptor, concepto: str, items_raw: list, personas: list[str],
                            asignaciones: list[list[int]], propina_clp: int, propina_modo: str,
                            lectura: dict | None = None, minutos_vencimiento: int = 120,
                            contacto_ids: list | None = None, yo_index: int | None = None,
                            estado_inicial: str = "pendiente", origen: str = "boleta") -> SolicitudCobro:
    """yo_index: la persona que es el receptor ("Yo"). Su consumo entra al reparto, pero no se le cobra:
    ya pagó la cuenta en el local. El cobro es solo por lo que deben los demás."""
    items = normalizar_items(items_raw)
    if yo_index is not None:
        try:
            yo_index = int(yo_index)
        except (TypeError, ValueError):
            raise RepartoError("Persona «Yo» inválida.")
        if not 0 <= yo_index < len(personas):
            raise RepartoError("Persona «Yo» inválida.")
    # Cada persona puede venir de tus contactos (misma posición que en "personas")
    ids = [int(x) if str(x).isdigit() else None for x in (contacto_ids or [])][: len(personas)]
    ids += [None] * (len(personas) - len(ids))
    propios = {c.id: c for c in Contacto.objects.filter(receptor=receptor, id__in=[i for i in ids if i])}
    if any(i and i not in propios for i in ids):
        raise RepartoError("Solo puedes dividir con tus propios contactos.")
    contactos = [propios.get(i) if i else None for i in ids]
    filas = calcular_reparto(items=items, personas=personas, asignaciones=asignaciones,
                             propina_clp=propina_clp, propina_modo=propina_modo)
    subtotal_boleta = sum(i["monto_clp"] for i in items)
    yo = filas[yo_index] if yo_index is not None else None
    a_cobrar = [(f, c) for k, (f, c) in enumerate(zip(filas, contactos)) if k != yo_index]
    if not a_cobrar:
        raise RepartoError("Agrega al menos a una persona a quien cobrarle.")
    # El cobro es solo por lo de los demás; lo tuyo ya lo pagaste en el local
    subtotal = sum(f["consumo_clp"] for f, _ in a_cobrar)
    propina = sum(f["propina_clp"] for f, _ in a_cobrar)
    total = subtotal + propina
    assert sum(f["total_clp"] for f, _ in a_cobrar) == total

    max_allowed = min(settings.MAX_SINGLE_CHARGE_CLP, receptor.limite_monto_clp)
    if total > max_allowed:
        raise RepartoError(f"Bloqueado por límite antifraude: ${total:,} supera tu tope (${max_allowed:,} CLP).".replace(",", "."))

    lectura = lectura or {}
    codigo = generate_codigo()
    with transaction.atomic():
        sol = SolicitudCobro.objects.create(
            codigo=codigo,
            receptor=receptor,
            modo="consumo",
            concepto=(concepto or "Boleta compartida").strip()[:200],
            categoria="restaurante",
            subtotal_clp=subtotal,
            propina_clp=propina,
            propina_modo=propina_modo if propina else "ninguna",
            monto_total_clp=total,
            estado=estado_inicial,
            token_publico=generate_public_token(codigo),
            vence_en=timezone.now() + timedelta(minutes=max(5, int(minutos_vencimiento))),
        )
        item_objs = [
            ItemBoleta.objects.create(
                solicitud=sol, descripcion=i["descripcion"], cantidad=i["cantidad"],
                precio_unitario_clp=i["precio_unitario_clp"], monto_clp=i["monto_clp"], estado="reservado",
            )
            for i in items
        ]
        for f, contacto in a_cobrar:
            parte = Parte.objects.create(
                solicitud=sol, contacto=contacto, pagador_alias=f["nombre"],
                pagador_email=(contacto.email if contacto and contacto.email else settings.DEFAULT_PAGADOR_EMAIL),
                monto_clp=f["total_clp"], estado="pendiente",
            )
            AsignacionItem.objects.bulk_create([
                AsignacionItem(item=item_objs[d["item"]], parte=parte, monto_asignado_clp=d["monto_clp"])
                for d in f["detalle"]
            ])
        Boleta.objects.create(
            receptor=receptor,
            solicitud=sol,
            comercio=str(lectura.get("comercio") or "")[:120],
            fecha_emision=lectura.get("fecha_emision") or None,
            tipo_documento=lectura.get("tipo_documento") if lectura.get("tipo_documento") in dict(Boleta.TIPO_CHOICES) else "otro",
            proveedor_ia=str(lectura.get("provider_usado") or "")[:32],
            modelo_ia=str(lectura.get("modelo") or "")[:64],
            latencia_ms=lectura.get("latencia_ms"),
            advertencias=list(lectura.get("advertencias") or [])[:10],
            suma_items_clp=subtotal_boleta,
            propina_leida_clp=int(lectura.get("propina_sugerida_clp") or 0),
            total_leido_clp=int(lectura.get("total_clp") or 0),
            suma_cuadrada=bool(lectura.get("suma_cuadrada")),
            alerta_prompt_injection=bool(lectura.get("alerta_prompt_injection")),
            extraccion_json={
                "items": items, "personas": [f["nombre"] for f in filas], "asignaciones": asignaciones,
                "yo": {"indice": yo_index, "consumo_clp": yo["consumo_clp"], "propina_clp": yo["propina_clp"],
                       "total_clp": yo["total_clp"]} if yo else None,
            },
        )

    boleta = sol.boleta
    sb_sol_id = sync_solicitud_cobro(sol, origen=origen, boleta_meta={
        "referencia_imagen": f"boleta:{sol.codigo}",
        "extraccion_json": boleta.extraccion_json,
        "total_extraido": boleta.total_leido_clp or total,
        "suma_items": subtotal_boleta,
        "validada": True,
        "boleta": boleta,
    })
    registrar_auditoria(
        actor_tipo="agente" if origen == "agente" else "usuario", accion="crear_cobro_por_consumo", entidad="solicitud_cobro", entidad_id=sb_sol_id,
        detalle={"codigo": sol.codigo, "personas": len(a_cobrar), "monto_total": total, "propina_modo": sol.propina_modo,
                 "incluye_yo": yo is not None},
    )
    return sol
