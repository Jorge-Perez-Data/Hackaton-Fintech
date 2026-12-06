from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from cobros.models import Parte, Receptor, SolicitudCobro
from cobros.services import DomainError, iniciar_pago_publico, vencer_cobros_de


@override_settings(PAYKU_PUBLIC_TOKEN="", PAYKU_ALLOW_SANDBOX_SIMULATOR=True, SUPABASE_SYNC_ENABLED=False)
class VencimientoTests(TestCase):
    def setUp(self):
        u = User.objects.create_user(username="v@demo.cl", password="x")
        self.receptor = Receptor.objects.create(user=u, alias="v")

    def _cobro(self, estado="pendiente", minutos=-5):
        n = SolicitudCobro.objects.count() + 1
        sol = SolicitudCobro.objects.create(
            codigo=f"V-{n}", receptor=self.receptor, concepto="x", modo="split", subtotal_clp=2000,
            monto_total_clp=2000, estado=estado, token_publico=f"tok-v{n}",
            vence_en=timezone.now() + timedelta(minutes=minutos),
        )
        Parte.objects.create(solicitud=sol, pagador_alias="A", monto_clp=1000, estado="pagada" if estado == "parcial" else "pendiente")
        Parte.objects.create(solicitud=sol, pagador_alias="B", monto_clp=1000, estado="pendiente")
        return sol

    def test_no_se_puede_pagar_un_cobro_vencido_aunque_nadie_lo_haya_listado(self):
        sol = self._cobro()
        with self.assertRaisesMessage(DomainError, "vencida"):
            iniciar_pago_publico(solicitud=sol, pagador_alias="B", pagador_email="b@x.cl",
                                 parte_id=sol.partes.get(pagador_alias="B").id)
        sol.refresh_from_db()
        self.assertEqual(sol.estado, "vencida")

    def test_parcial_tambien_vence_y_lo_pagado_se_mantiene(self):
        sol = self._cobro(estado="parcial")
        self.assertEqual(vencer_cobros_de(self.receptor), 1)
        estados = dict(sol.partes.values_list("pagador_alias", "estado"))
        self.assertEqual(estados, {"A": "pagada", "B": "vencida"})

    def test_vigente_no_cambia(self):
        sol = self._cobro(minutos=30)
        self.assertEqual(vencer_cobros_de(self.receptor), 0)
        sol.refresh_from_db()
        self.assertEqual(sol.estado, "pendiente")
