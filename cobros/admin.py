from django.contrib import admin

from cobros.models import EventoPago, ItemBoleta, Parte, Receptor, SolicitudCobro


@admin.register(Receptor)
class ReceptorAdmin(admin.ModelAdmin):
    list_display = ("alias", "user", "rut", "banco", "telefono", "limite_monto_clp", "verificado")
    search_fields = ("alias", "rut", "telefono", "user__email")


@admin.register(SolicitudCobro)
class SolicitudCobroAdmin(admin.ModelAdmin):
    list_display = ("codigo", "concepto", "receptor", "modo", "monto_total_clp", "estado", "vence_en")
    list_filter = ("estado", "modo")
    search_fields = ("codigo", "concepto", "token_publico")


@admin.register(Parte)
class ParteAdmin(admin.ModelAdmin):
    list_display = ("id", "solicitud", "pagador_alias", "monto_clp", "estado", "medio_pago", "paid_at")
    list_filter = ("estado", "provider_name")


@admin.register(ItemBoleta)
class ItemBoletaAdmin(admin.ModelAdmin):
    list_display = ("descripcion", "solicitud", "monto_clp", "estado")


@admin.register(EventoPago)
class EventoPagoAdmin(admin.ModelAdmin):
    list_display = ("origen", "parte", "estado_reportado", "provider_event_key", "created_at")
    list_filter = ("origen", "estado_reportado")


from cobros.models import Contacto  # noqa: E402


@admin.register(Contacto)
class ContactoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "telefono", "email", "receptor", "favorito")
    search_fields = ("nombre", "telefono", "email")
