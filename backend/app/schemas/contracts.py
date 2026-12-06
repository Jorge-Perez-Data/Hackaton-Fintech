from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator


# --- Auth & Users ---
class RegisterRequest(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255)
    rut: str | None = Field(default=None, max_length=20)
    telefono: str | None = Field(default=None, max_length=24)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=255, description="Correo, RUT o número de teléfono")
    password: str = Field(min_length=4, max_length=128)


class OAuthLoginRequest(BaseModel):
    email: str | None = None
    nombre: str | None = None


class UserOut(BaseModel):
    id: int
    nombre: str
    email: str
    rut: str | None
    telefono: str | None
    alias: str
    auth_provider: str
    estado_verificacion: str
    limite_monto_clp: int = 150_000
    payku_mode: str = "standard"


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Cobros, Partes, Items ---
class ItemCreate(BaseModel):
    descripcion: str = Field(min_length=1, max_length=200)
    monto_clp: int = Field(gt=0, le=5_000_000)


class ParteInput(BaseModel):
    pagador_alias: str = Field(default="Pagador", min_length=1, max_length=120)
    pagador_email: str = Field(default="pagador@altiro.cl", min_length=5, max_length=255)
    monto_clp: int | None = Field(default=None, gt=0)


class CobroCreate(BaseModel):
    modo: Literal["single", "equal", "receipt"] = "single"
    concepto: str = Field(min_length=2, max_length=200)
    categoria: str = Field(default="general", max_length=64)
    monto_total_clp: int | None = Field(default=None, gt=0, le=5_000_000)
    incluir_propina_10: bool = False
    cantidad_pagadores: int = Field(default=1, ge=1, le=30)
    partes: list[ParteInput] = Field(default_factory=list)
    items: list[ItemCreate] = Field(default_factory=list)
    minutos_vencimiento: int = Field(default=30, ge=5, le=10_080)
    estado_inicial: Literal["pendiente", "propuesta"] = "pendiente"
    idempotency_key: str | None = Field(default=None, max_length=128)


class ItemOut(BaseModel):
    id: int
    descripcion: str
    monto_clp: int
    estado: str
    parte_id: int | None


class ParteOut(BaseModel):
    id: int
    pagador_alias: str
    pagador_email: str
    monto_clp: int
    estado: str
    provider_order: str | None
    provider_tx_id: str | None
    payment_url: str | None
    medio_pago: str | None
    paid_at: datetime | None


class CobroOut(BaseModel):
    id: int
    codigo: str
    receptor_nombre: str
    modo: str
    concepto: str
    categoria: str
    subtotal_clp: int
    propina_clp: int
    monto_total_clp: int
    monto_pagado_clp: int
    monto_pendiente_clp: int
    estado: str
    public_token: str
    public_pay_url: str
    expires_at: datetime
    created_at: datetime
    partes: list[ParteOut]
    items: list[ItemOut]


# --- Public Payer Flow ---
class PublicPagarRequest(BaseModel):
    pagador_alias: str = Field(default="Pagador", min_length=1, max_length=120)
    pagador_email: str = Field(default="pagador@altiro.cl", min_length=5, max_length=255)
    item_ids: list[int] = Field(default_factory=list)
    parte_id: int | None = None
    incluir_propina_10: bool = False
    monto_libre_clp: int | None = Field(default=None, gt=0, le=5_000_000)
    payment_method: int | None = None


class PublicPagarResponse(BaseModel):
    parte_id: int
    monto_clp: int
    provider_order: str
    provider_tx_id: str
    payment_url: str
    simulator_mode: bool


# --- Payku Webhook ---
class PaykuWebhookPayload(BaseModel):
    """Acepta tanto el formato estándar urlnotify como el callback configurable de Payku."""

    transaction_id: str | None = None
    id_transaction: str | None = None
    payment_key: str | None = None
    transaction_key: str | None = None
    verification_key: str | None = None
    order: str | None = None
    ordencompra: str | None = None
    status: str

    @property
    def resolved_order(self) -> str:
        return (self.order or self.ordencompra or "").strip()

    @property
    def resolved_tx_id(self) -> str | None:
        return self.transaction_id or self.id_transaction


class ChatInterpretRequest(BaseModel):
    mensaje: str = Field(min_length=3, max_length=500)


class ReporteIngresosResponse(BaseModel):
    titular: str
    rut: str | None
    periodo: str
    cantidad_cobros_verificados: int
    total_bruto_clp: int
    comision_plataforma_pct: float
    comision_estimada_clp: int
    total_neto_vendedor_clp: int
    nota_privacidad: str


# --- Receipt Vision AI ---
class ScannedItem(BaseModel):
    descripcion: str
    monto_clp: int = Field(gt=0)


class ReceiptScanResponse(BaseModel):
    comercio: str
    items: list[ScannedItem]
    subtotal_clp: int
    propina_sugerida_clp: int
    total_clp: int
    suma_items_clp: int
    suma_cuadrada: bool
    alerta_prompt_injection: bool = False
    alerta_detalle: str | None = None
    provider_usado: str


# --- BI ---
class HoraVenta(BaseModel):
    hora: str
    total_clp: int
    cantidad: int


class TopConcepto(BaseModel):
    concepto: str
    total_clp: int
    cantidad: int


class BIResumenResponse(BaseModel):
    total_cobrado_clp: int
    total_pendiente_clp: int
    cantidad_pagos: int
    ticket_promedio_clp: int
    tiempo_promedio_pago_seg: int
    ventas_por_hora: list[HoraVenta]
    top_conceptos: list[TopConcepto]


class ClienteBI(BaseModel):
    pagador_alias: str
    pagador_email: str
    total_pagado_clp: int
    pagos_completados: int
    pagos_pendientes: int


class RecordatorioResponse(BaseModel):
    solicitud_codigo: str
    monto_pendiente_clp: int
    mensaje_sugerido: str
    link_pago: str
    requiere_envio_humano: bool = True
