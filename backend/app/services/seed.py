from datetime import datetime, timedelta, timezone
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.security import hash_password, sign_public_token
from app.models.domain import EventoPago, ItemBoleta, Parte, SolicitudCobro, Usuario


def seed_demo_data(db: Session) -> Usuario:
    """Crea un usuario demo (Camila Rojas) y cobros iniciales si la DB está vacía."""
    existing = db.execute(select(Usuario).where(Usuario.email == "camila@altiro.cl")).scalar_one_or_none()
    if existing:
        return existing

    camila = Usuario(
        nombre="Camila Rojas",
        email="camila@altiro.cl",
        rut="18456789-K",
        telefono="+56987654321",
        alias="camilarojas",
        password_hash=hash_password("altiro2026"),
        auth_provider="local",
        estado_verificacion="verificado",
        limite_monto_clp=2_000_000,
    )
    db.add(camila)
    db.flush()

    now = datetime.now(timezone.utc)

    # Cobro 1: Boleta en curso (parcialmente pagada por Sofía)
    code1 = "ALT-2026-8842"
    sol1 = SolicitudCobro(
        codigo=code1,
        receptor_id=camila.id,
        modo="receipt",
        concepto="Mesa en La Fuente",
        categoria="restaurante",
        subtotal_clp=44000,
        propina_clp=4400,
        monto_total_clp=48400,
        estado="parcial",
        public_token=sign_public_token(code1),
        expires_at=now + timedelta(hours=12),
        created_at=now - timedelta(minutes=25),
    )
    db.add(sol1)
    db.flush()

    parte_sofia = Parte(
        solicitud_id=sol1.id,
        pagador_alias="Sofía",
        pagador_email="sofia@demo.cl",
        monto_clp=15400,
        estado="pagada",
        provider_order=f"{code1}-P1-SEED",
        provider_tx_id="seed_tx_sofia",
        medio_pago="Fintoc",
        paid_at=now - timedelta(minutes=12),
        created_at=now - timedelta(minutes=14),
    )
    db.add(parte_sofia)
    db.flush()

    seed_items = [
        ("Churrasco italiano", 9800, "pagado", parte_sofia.id),
        ("Limonada menta jengibre", 4200, "pagado", parte_sofia.id),
        ("Barros Luco", 10500, "disponible", None),
        ("Shop Kunstmann 500cc", 5500, "disponible", None),
        ("Papas bravas compartidas", 7000, "disponible", None),
        ("Empanadas de queso (x3)", 7000, "disponible", None),
    ]
    for desc, monto, est, pid in seed_items:
        db.add(ItemBoleta(solicitud_id=sol1.id, parte_id=pid, descripcion=desc, monto_clp=monto, estado=est))

    # Cobro 2: Venta completada hoy (servicio independiente)
    code2 = "ALT-2026-8810"
    sol2 = SolicitudCobro(
        codigo=code2,
        receptor_id=camila.id,
        modo="single",
        concepto="Corte de pelo + barba",
        categoria="servicios",
        subtotal_clp=15000,
        propina_clp=0,
        monto_total_clp=15000,
        estado="pagada",
        public_token=sign_public_token(code2),
        expires_at=now + timedelta(hours=6),
        created_at=now - timedelta(hours=3),
    )
    db.add(sol2)
    db.flush()
    db.add(
        Parte(
            solicitud_id=sol2.id,
            pagador_alias="Diego M.",
            pagador_email="diego@demo.cl",
            monto_clp=15000,
            estado="pagada",
            provider_order=f"{code2}-P1-SEED",
            provider_tx_id="seed_tx_diego",
            medio_pago="Apple Pay",
            paid_at=now - timedelta(hours=2, minutes=58),
            created_at=now - timedelta(hours=3),
        )
    )

    db.commit()
    return camila


def reset_demo_data(db: Session) -> Usuario:
    db.execute(delete(EventoPago))
    db.execute(delete(ItemBoleta))
    db.execute(delete(Parte))
    db.execute(delete(SolicitudCobro))
    db.execute(delete(Usuario))
    db.commit()
    return seed_demo_data(db)
