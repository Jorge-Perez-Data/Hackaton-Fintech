from django.apps import AppConfig


class CobrosConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'cobros'

    def ready(self):
        from cobros import correo, push
        from cobros.eventos import pago_confirmado

        pago_confirmado.connect(push.al_confirmar_pago, dispatch_uid="push_pago")
        pago_confirmado.connect(correo.al_confirmar_pago, dispatch_uid="correo_pago")
