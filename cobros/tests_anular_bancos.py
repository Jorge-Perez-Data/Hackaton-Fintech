from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from cobros import bancos
from cobros.models import Parte, Payout, PayoutParte, Receptor, SolicitudCobro
from cobros.providers.base import ChargeStatusResult, PaymentProviderError
from cobros.services import DomainError, anular_pago, verificar_y_aplicar_estado_parte


@override_settings(PAYKU_PUBLIC_TOKEN="", PAYKU_ALLOW_SANDBOX_SIMULATOR=True, SUPABASE_SYNC_ENABLED=False)
class AnularPagoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="r@demo.cl", email="r@demo.cl", password="x")
        self.receptor = Receptor.objects.create(user=self.user, rut="18456789-K", alias="r")
        self.sol = SolicitudCobro.objects.create(
            codigo="A-1", receptor=self.receptor, concepto="Asado", modo="split", subtotal_clp=6000,
            monto_total_clp=6000, estado="pagada", token_publico="tok-a1", vence_en=timezone.now(),
        )
        self.p1 = Parte.objects.create(solicitud=self.sol, pagador_alias="Ana", monto_clp=3000, estado="pagada",
                                       provider_order="o-1", provider_tx_id="sim_tx_1")
        self.p2 = Parte.objects.create(solicitud=self.sol, pagador_alias="Beto", monto_clp=3000, estado="pagada",
                                       provider_order="o-2", provider_tx_id="sim_tx_2")
        self.client.force_login(self.user)

    def test_anula_y_recalcula_estado(self):
        anular_pago(receptor=self.receptor, parte=self.p1)
        self.p1.refresh_from_db(); self.sol.refresh_from_db()
        self.assertEqual((self.p1.estado, self.sol.estado), ("reembolsada", "parcial"))
        anular_pago(receptor=self.receptor, parte=self.p2)
        self.sol.refresh_from_db()
        self.assertEqual(self.sol.estado, "reembolsada")

    def test_webhook_atrasado_no_revive_pago_anulado(self):
        anular_pago(receptor=self.receptor, parte=self.p1)
        prov = mock.Mock()
        prov.consultar_estado.return_value = ChargeStatusResult(provider_tx_id="sim_tx_1", order="o-1", status="success", amount_clp=3000)
        verificar_y_aplicar_estado_parte(self.p1, origen="webhook", provider=prov)
        self.p1.refresh_from_db()
        self.assertEqual(self.p1.estado, "reembolsada")

    def test_no_anula_pago_ya_retirado(self):
        po = Payout.objects.create(receptor=self.receptor, monto_clp=3000, provider_order="PO-1", estado="success")
        PayoutParte.objects.create(payout=po, parte=self.p1)
        with self.assertRaisesMessage(DomainError, "retiraste"):
            anular_pago(receptor=self.receptor, parte=self.p1)

    def test_otro_receptor_no_puede(self):
        otro = Receptor.objects.create(user=User.objects.create_user(username="o@x.cl", password="x"), alias="o")
        with self.assertRaises(DomainError):
            anular_pago(receptor=otro, parte=self.p1)

    def test_si_payku_falla_no_cambia_nada(self):
        prov = mock.Mock()
        prov.reembolsar.side_effect = PaymentProviderError("rechazado")
        with self.assertRaises(DomainError):
            anular_pago(receptor=self.receptor, parte=self.p1, provider=prov)
        self.p1.refresh_from_db()
        self.assertEqual(self.p1.estado, "pagada")

    def test_vista_exige_confirmacion(self):
        url = f"/cobros/{self.sol.id}/partes/{self.p1.id}/anular/"
        self.client.post(url)
        self.p1.refresh_from_db()
        self.assertEqual(self.p1.estado, "pagada")
        r = self.client.get(f"/cobros/{self.sol.id}/")
        self.assertContains(r, "Pagos recibidos")
        self.client.post(url, {"confirmado": "1"})
        self.p1.refresh_from_db()
        self.assertEqual(self.p1.estado, "reembolsada")


class BancosTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_lista_de_payku_sin_duplicados(self):
        resp = {"banks": [{"code": "0012", "name": "Banco Estado", "currency": "CLP"},
                          {"code": "0056", "name": "Banco Penta", "currency": "CLP"},
                          {"code": "0056", "name": "Banco Penta", "currency": "CLP"}]}
        with override_settings(PAYKU_PUBLIC_TOKEN="pub"), \
             mock.patch("cobros.providers.payku.PaykuAdapter.is_simulator", False), \
             mock.patch("cobros.providers.payku.PaykuAdapter._signed", return_value=resp):
            lista = bancos.bancos_payku()
        self.assertEqual(lista, [("Banco Estado", "0012"), ("Banco Penta", "0056")])
        self.assertEqual(bancos.codigo_banco("banco estado"), "0012")  # desde la caché

    def test_respaldo_y_valores_antiguos(self):
        with mock.patch("cobros.bancos._desde_payku", side_effect=PaymentProviderError("caído")):
            self.assertTrue(bancos.bancos_payku())
            self.assertEqual(bancos.codigo_banco("BancoEstado"), "0012")
