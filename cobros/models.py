from django.conf import settings
from django.db import models
from django.utils import timezone

from cobros.utils import TIPOS_CUENTA


def default_pagador_email() -> str:
    return settings.DEFAULT_PAGADOR_EMAIL


class Receptor(models.Model):
    """Perfil de quien cobra (y también puede pagar). Ligado a django.contrib.auth.User."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="receptor")
    rut = models.CharField(max_length=20, blank=True, db_index=True)
    banco = models.CharField(max_length=60, blank=True)  # nombre según GET /banks de Payku
    tipo_cuenta = models.CharField(max_length=40, choices=TIPOS_CUENTA, blank=True)
    numero_cuenta = models.CharField(max_length=40, blank=True)
    alias = models.SlugField(max_length=64, unique=True, db_index=True)
    telefono = models.CharField(max_length=24, blank=True, db_index=True)
    payku_maclient_id = models.CharField(max_length=128, blank=True)
    payku_marketplace_token = models.CharField(max_length=255, blank=True)
    limite_monto_clp = models.BigIntegerField(default=150_000)
    verificado = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Receptor"
        verbose_name_plural = "Receptores"

    def __str__(self) -> str:
        return f"{self.user.get_full_name() or self.user.username} (@{self.alias})"

    @property
    def perfil_completo(self) -> bool:
        return bool(self.rut and self.banco and self.numero_cuenta and self.alias and self.telefono)


class Contacto(models.Model):
    """Persona con la que el receptor divide cuentas; cada parte de un cobro dividido puede apuntar a uno."""

    receptor = models.ForeignKey(Receptor, on_delete=models.CASCADE, related_name="contactos")
    nombre = models.CharField(max_length=120)
    telefono = models.CharField(max_length=24, blank=True, db_index=True)  # +569XXXXXXXX
    email = models.EmailField(blank=True)
    # Si el contacto también usa la app, se enlaza a su receptor (para cobrarle por su @alias)
    receptor_vinculado = models.ForeignKey(
        Receptor, on_delete=models.SET_NULL, null=True, blank=True, related_name="como_contacto"
    )
    favorito = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-favorito", "nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["receptor", "telefono"],
                condition=~models.Q(telefono=""),
                name="contacto_unico_por_telefono",
            ),
            models.CheckConstraint(
                condition=~(models.Q(telefono="") & models.Q(email="")),
                name="contacto_requiere_telefono_o_email",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.telefono or self.email})"


class SolicitudCobro(models.Model):
    """Modelo central único: soporta cobro 1 a 1, partes iguales y boleta escaneada por ítem."""

    MODO_CHOICES = [
        ("single", "Cobro 1 a 1"),
        ("equal", "Partes iguales"),
        ("receipt", "Boleta escaneada"),
        ("consumo", "Boleta por consumo"),
    ]
    PROPINA_MODO_CHOICES = [
        ("ninguna", "Sin propina"),
        ("igual", "En partes iguales"),
        ("proporcional", "Según lo que consumió cada uno"),
    ]
    ESTADO_CHOICES = [
        ("borrador", "Borrador"),
        ("propuesta", "Propuesta (espera confirmación)"),
        ("pendiente", "Pendiente"),
        ("parcial", "Parcial"),
        ("pagada", "Pagada"),
        ("vencida", "Vencida"),
        ("cancelada", "Cancelada"),
        ("reembolsada", "Reembolsada"),
    ]

    codigo = models.CharField(max_length=32, unique=True, db_index=True)
    receptor = models.ForeignKey(Receptor, on_delete=models.CASCADE, related_name="solicitudes")
    modo = models.CharField(max_length=24, choices=MODO_CHOICES, default="single")
    concepto = models.CharField(max_length=200)
    categoria = models.CharField(max_length=64, default="general")
    subtotal_clp = models.BigIntegerField()
    propina_clp = models.BigIntegerField(default=0)
    propina_modo = models.CharField(max_length=16, choices=PROPINA_MODO_CHOICES, default="ninguna")
    monto_total_clp = models.BigIntegerField()
    estado = models.CharField(max_length=24, choices=ESTADO_CHOICES, default="pendiente", db_index=True)
    token_publico = models.CharField(max_length=80, unique=True, db_index=True)
    idempotency_key = models.CharField(max_length=128, unique=True, null=True, blank=True)
    vence_en = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Solicitud de cobro"
        verbose_name_plural = "Solicitudes de cobro"

    def __str__(self) -> str:
        return f"{self.codigo} · {self.concepto} (${self.monto_total_clp})"

    @property
    def monto_pagado_clp(self) -> int:
        return sum(p.monto_clp for p in self.partes.all() if p.estado == "pagada")

    @property
    def monto_pendiente_clp(self) -> int:
        return max(0, self.monto_total_clp - self.monto_pagado_clp)

    @property
    def esta_vencida(self) -> bool:
        return self.estado in ("pendiente", "parcial") and timezone.now() > self.vence_en

    @property
    def public_pay_url(self) -> str:
        return f"{settings.PUBLIC_BASE_URL}/p/{self.token_publico}"


class Parte(models.Model):
    """Cada pagador o sub-pago asociado a una SolicitudCobro."""

    ESTADO_CHOICES = [
        ("pendiente", "Pendiente"),
        ("iniciada", "Iniciada"),
        ("pagada", "Pagada"),
        ("rechazada", "Rechazada"),
        ("vencida", "Vencida"),
        ("reembolsada", "Reembolsada"),
    ]

    solicitud = models.ForeignKey(SolicitudCobro, on_delete=models.CASCADE, related_name="partes")
    contacto = models.ForeignKey("Contacto", on_delete=models.SET_NULL, null=True, blank=True, related_name="partes")
    pagador_alias = models.CharField(max_length=120, default="Pagador")
    pagador_email = models.EmailField(default=default_pagador_email)
    monto_clp = models.BigIntegerField()
    estado = models.CharField(max_length=24, choices=ESTADO_CHOICES, default="pendiente", db_index=True)
    provider_name = models.CharField(max_length=32, default="payku")
    provider_order = models.CharField(max_length=96, unique=True, null=True, blank=True, db_index=True)
    provider_tx_id = models.CharField(max_length=128, blank=True, db_index=True)
    payment_url = models.TextField(blank=True)
    medio_pago = models.CharField(max_length=64, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"Parte #{self.id} ({self.pagador_alias} - ${self.monto_clp} - {self.estado})"


class ItemBoleta(models.Model):
    """Ítems individuales de una boleta escaneada (usado por la app boletas/OCR)."""

    ESTADO_CHOICES = [
        ("disponible", "Disponible"),
        ("reservado", "Reservado"),
        ("pagado", "Pagado"),
    ]

    solicitud = models.ForeignKey(SolicitudCobro, on_delete=models.CASCADE, related_name="items")
    parte = models.ForeignKey(Parte, on_delete=models.SET_NULL, null=True, blank=True, related_name="items")
    descripcion = models.CharField(max_length=200)
    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario_clp = models.BigIntegerField(null=True, blank=True)
    monto_clp = models.BigIntegerField()
    estado = models.CharField(max_length=24, choices=ESTADO_CHOICES, default="disponible")

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.descripcion} (${self.monto_clp})"


class Boleta(models.Model):
    """Lo que se leyó de la foto. No guardamos la imagen: solo el resultado validado."""

    TIPO_CHOICES = [
        ("boleta", "Boleta"),
        ("precuenta", "Pre-cuenta"),
        ("voucher", "Voucher"),
        ("otro", "Otro"),
    ]

    receptor = models.ForeignKey(Receptor, on_delete=models.CASCADE, related_name="boletas")
    solicitud = models.OneToOneField(SolicitudCobro, on_delete=models.SET_NULL, null=True, blank=True, related_name="boleta")
    comercio = models.CharField(max_length=120, blank=True)
    fecha_emision = models.DateField(null=True, blank=True)
    tipo_documento = models.CharField(max_length=16, choices=TIPO_CHOICES, default="boleta")
    proveedor_ia = models.CharField(max_length=32, blank=True)  # gemini | anthropic | mock
    modelo_ia = models.CharField(max_length=64, blank=True)
    latencia_ms = models.PositiveIntegerField(null=True, blank=True)
    advertencias = models.JSONField(default=list, blank=True)
    suma_items_clp = models.BigIntegerField(default=0)
    propina_leida_clp = models.BigIntegerField(default=0)
    total_leido_clp = models.BigIntegerField(default=0)
    suma_cuadrada = models.BooleanField(default=False)
    alerta_prompt_injection = models.BooleanField(default=False)
    extraccion_json = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Boleta {self.comercio or 'sin nombre'} (${self.total_leido_clp})"


class AsignacionItem(models.Model):
    """Quién consumió qué: un ítem compartido se reparte entre varias partes."""

    item = models.ForeignKey(ItemBoleta, on_delete=models.CASCADE, related_name="asignaciones")
    parte = models.ForeignKey(Parte, on_delete=models.CASCADE, related_name="asignaciones")
    monto_asignado_clp = models.BigIntegerField()

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["item", "parte"], name="asignacion_item_parte_unica")]

    def __str__(self) -> str:
        return f"{self.item.descripcion} → {self.parte.pagador_alias} (${self.monto_asignado_clp})"


class EventoPago(models.Model):
    """Auditoría e idempotencia de webhooks, consultas a Payku y acciones MCP (cero datos bancarios del pagador)."""

    parte = models.ForeignKey(Parte, on_delete=models.CASCADE, null=True, blank=True, related_name="eventos")
    origen = models.CharField(max_length=32)  # webhook | polling | mcp | guardrail
    provider_event_key = models.CharField(max_length=160, unique=True, null=True, blank=True)
    estado_reportado = models.CharField(max_length=48)
    payload_sanitizado = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.origen}:{self.estado_reportado} ({self.created_at:%H:%M:%S})"


class Payout(models.Model):
    """Retiro del receptor: Payku paga desde la wallet a su cuenta bancaria (POST /api/wallet/payout)."""

    ESTADO_CHOICES = [
        ("pending", "Registrado"),
        ("processing", "En proceso"),
        ("success", "Depositado"),
        ("banking_error", "Rechazado por el banco"),
        ("fraud_prevention", "Rechazado por control de fraude"),
    ]
    EN_PROCESO = ("pending", "processing")
    FALLIDOS = ("banking_error", "fraud_prevention")

    receptor = models.ForeignKey(Receptor, on_delete=models.CASCADE, related_name="payouts")
    monto_clp = models.BigIntegerField()
    estado = models.CharField(max_length=24, choices=ESTADO_CHOICES, default="pending", db_index=True)
    provider_order = models.CharField(max_length=50, unique=True)
    provider_payout_id = models.CharField(max_length=128, unique=True, null=True, blank=True)
    cuenta_enmascarada = models.CharField(max_length=80, blank=True)
    detalle = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Payout {self.provider_order} ${self.monto_clp} ({self.estado})"


class PayoutParte(models.Model):
    """Qué cobros pagados se liquidaron en cada retiro. parte única = no se retira dos veces."""

    payout = models.ForeignKey(Payout, on_delete=models.CASCADE, related_name="partes")
    parte = models.OneToOneField(Parte, on_delete=models.CASCADE, related_name="payout_link")


class PushSuscripcion(models.Model):
    """Dispositivo que pidió avisos cuando le pagan al receptor (Web Push). No guarda datos de pago."""

    user = models.ForeignKey("auth.User", on_delete=models.CASCADE, related_name="push_suscripciones")
    endpoint = models.URLField(max_length=600, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=60)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Push de {self.user_id} ({self.endpoint[:40]}…)"


class Consentimiento(models.Model):
    """
    Registro de cada aceptación o retiro de consentimiento (Ley 21.719): qué documento,
    qué versión, cuándo y desde dónde. Es evidencia: no se edita, se agrega una fila nueva.
    """

    TIPOS = [
        ("terminos", "Términos y Condiciones"),
        ("privacidad", "Tratamiento de datos personales"),
        ("comunicaciones", "Novedades por correo"),
    ]

    user = models.ForeignKey("auth.User", on_delete=models.CASCADE, related_name="consentimientos")
    tipo = models.CharField(max_length=20, choices=TIPOS)
    version = models.CharField(max_length=20)
    aceptado = models.BooleanField(default=True)
    ip_parcial = models.CharField(max_length=45, blank=True)  # IP truncada (sin el último bloque)
    user_agent = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "tipo", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.user_id} {self.tipo} v{self.version} {'✓' if self.aceptado else '✗'}"


class LlaveApi(models.Model):
    """Llave personal para que un asistente (MCP) use la API de SD Pay en nombre del receptor.
    Solo guardamos el hash: la llave completa se muestra una sola vez al crearla."""

    receptor = models.ForeignKey(Receptor, on_delete=models.CASCADE, related_name="llaves_api")
    nombre = models.CharField(max_length=60, default="Asistente")
    prefijo = models.CharField(max_length=16)
    hash = models.CharField(max_length=64, unique=True)
    creada = models.DateTimeField(auto_now_add=True)
    ultimo_uso = models.DateTimeField(null=True, blank=True)
    revocada = models.BooleanField(default=False)

    class Meta:
        ordering = ["-creada"]

    def __str__(self):
        return f"{self.nombre} ({self.prefijo}…)"
