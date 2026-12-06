from datetime import datetime, timezone
from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Usuario(Base):
    """Rol agnóstico: una misma cuenta puede cobrar hoy y pagar mañana."""

    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    rut: Mapped[str | None] = mapped_column(String(20), unique=True, index=True, nullable=True)
    telefono: Mapped[str | None] = mapped_column(String(24), unique=True, index=True, nullable=True)
    alias: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    auth_provider: Mapped[str] = mapped_column(String(32), default="local", nullable=False)
    payku_maclient_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payku_marketplace_token: Mapped[str | None] = mapped_column(String(255), nullable=True)
    estado_verificacion: Mapped[str] = mapped_column(String(32), default="pendiente", nullable=False)
    limite_monto_clp: Mapped[int] = mapped_column(BigInteger, default=150_000, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    solicitudes: Mapped[list["SolicitudCobro"]] = relationship(back_populates="receptor")


class SolicitudCobro(Base):
    """Entidad central única: soporta 1 a 1, partes iguales y boleta escaneada por ítem."""

    __tablename__ = "solicitudes_cobro"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    receptor_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True, nullable=False)
    modo: Mapped[str] = mapped_column(String(24), default="single", nullable=False)  # single | equal | receipt
    concepto: Mapped[str] = mapped_column(String(200), nullable=False)
    categoria: Mapped[str] = mapped_column(String(64), default="general", nullable=False)
    subtotal_clp: Mapped[int] = mapped_column(BigInteger, nullable=False)
    propina_clp: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    monto_total_clp: Mapped[int] = mapped_column(BigInteger, nullable=False)
    estado: Mapped[str] = mapped_column(
        String(24), default="pendiente", index=True, nullable=False
    )  # borrador | propuesta | pendiente | parcial | pagada | vencida | cancelada | reembolsada
    public_token: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    receptor: Mapped["Usuario"] = relationship(back_populates="solicitudes")
    partes: Mapped[list["Parte"]] = relationship(back_populates="solicitud", cascade="all, delete-orphan")
    items: Mapped[list["ItemBoleta"]] = relationship(back_populates="solicitud", cascade="all, delete-orphan")


class Parte(Base):
    """Cada pagador (o sub-pago) dentro de una solicitud de cobro."""

    __tablename__ = "partes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    solicitud_id: Mapped[int] = mapped_column(ForeignKey("solicitudes_cobro.id"), index=True, nullable=False)
    pagador_alias: Mapped[str] = mapped_column(String(120), default="Pagador", nullable=False)
    pagador_email: Mapped[str] = mapped_column(String(255), default="pagador@altiro.cl", nullable=False)
    monto_clp: Mapped[int] = mapped_column(BigInteger, nullable=False)
    estado: Mapped[str] = mapped_column(
        String(24), default="pendiente", index=True, nullable=False
    )  # pendiente | iniciada | pagada | rechazada | vencida | reembolsada
    provider_name: Mapped[str] = mapped_column(String(32), default="payku", nullable=False)
    provider_order: Mapped[str | None] = mapped_column(String(96), unique=True, index=True, nullable=True)
    provider_tx_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    payment_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    medio_pago: Mapped[str | None] = mapped_column(String(64), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    solicitud: Mapped["SolicitudCobro"] = relationship(back_populates="partes")
    items: Mapped[list["ItemBoleta"]] = relationship(back_populates="parte")
    eventos: Mapped[list["EventoPago"]] = relationship(back_populates="parte", cascade="all, delete-orphan")


class ItemBoleta(Base):
    """Ítems individuales extraídos de una boleta o factura."""

    __tablename__ = "items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    solicitud_id: Mapped[int] = mapped_column(ForeignKey("solicitudes_cobro.id"), index=True, nullable=False)
    parte_id: Mapped[int | None] = mapped_column(ForeignKey("partes.id"), index=True, nullable=True)
    descripcion: Mapped[str] = mapped_column(String(200), nullable=False)
    monto_clp: Mapped[int] = mapped_column(BigInteger, nullable=False)
    estado: Mapped[str] = mapped_column(
        String(24), default="disponible", nullable=False
    )  # disponible | reservado | pagado

    solicitud: Mapped["SolicitudCobro"] = relationship(back_populates="items")
    parte: Mapped["Parte | None"] = relationship(back_populates="items")


class EventoPago(Base):
    """Bitácora auditable e idempotente (sin datos bancarios del pagador)."""

    __tablename__ = "eventos_pago"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parte_id: Mapped[int | None] = mapped_column(ForeignKey("partes.id"), index=True, nullable=True)
    origen: Mapped[str] = mapped_column(String(32), nullable=False)  # webhook | polling | mcp | guardrail
    provider_event_key: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True)
    estado_reportado: Mapped[str] = mapped_column(String(48), nullable=False)
    payload_sanitizado: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    parte: Mapped["Parte | None"] = relationship(back_populates="eventos")
