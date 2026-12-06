from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from cobros import payouts as po
from cobros.models import Parte, Payout, Receptor, SolicitudCobro
from cobros.providers.payku import PaykuAdapter
from cobros.services import DomainError


@override_settings(PAYKU_PUBLIC_TOKEN="", PAYKU_ALLOW_SANDBOX_SIMULATOR=True, SUPABASE_SYNC_ENABLED=False)
class PayoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="v@demo.cl", email="v@demo.cl", password="x", first_name="Rosa")
        self.receptor = Receptor.objects.create(
            user=self.user, rut="18456789-K", banco="BancoEstado", tipo_cuenta="CuentaRUT",
            numero_cuenta="18456789", alias="rosa",
        )

    def _pagado(self, monto: int) -> Parte:
        n = SolicitudCobro.objects.count() + 1
        sol = SolicitudCobro.objects.create(
            codigo=f"T-{n}", receptor=self.receptor, concepto="x", subtotal_clp=monto, monto_total_clp=monto,
            estado="pagada", token_publico=f"tok-{n}", vence_en=timezone.now(),
        )
        return Parte.objects.create(solicitud=sol, monto_clp=monto, estado="pagada", provider_order=f"o-{n}")

    def test_sign_excluye_objetos(self):
        a = PaykuAdapter()
        with override_settings(PAYKU_PRIVATE_TOKEN="x"):
            self.assertEqual(a.compute_sign("/api/x", {"a": 1, "o": {"k": 1}}), a.compute_sign("/api/x", {"a": 1}))

    def test_retiro_exitoso_y_no_duplica(self):
        self._pagado(1000)
        self.assertEqual(po.calcular_saldo(self.receptor)["por_retirar_clp"], 1000)
        p = po.retirar(self.receptor)
        self.assertEqual((p.estado, p.monto_clp), ("success", 1000))
        self.assertIn("****6789", p.cuenta_enmascarada)
        saldo = po.calcular_saldo(self.receptor)
        self.assertEqual((saldo["por_retirar_clp"], saldo["retirado_clp"]), (0, 1000))
        with self.assertRaises(DomainError):
            po.retirar(self.receptor)

    def test_rechazo_libera_saldo(self):
        self._pagado(1500)  # el sandbox rechaza este monto
        p = po.retirar(self.receptor)
        self.assertEqual(p.estado, "banking_error")
        self.assertEqual(po.calcular_saldo(self.receptor)["por_retirar_clp"], 1500)

    def test_sin_cuenta(self):
        self.receptor.numero_cuenta = ""
        self.receptor.save()
        self._pagado(1000)
        with self.assertRaises(DomainError):
            po.retirar(self.receptor)

    def test_vista_retirar(self):
        self._pagado(2000)
        c = Client()
        c.force_login(self.user)
        r = c.get("/cobros/retiros/")
        self.assertContains(r, "Retirar")
        # Sin confirmar no mueve plata
        c.post("/cobros/retiros/", follow=True)
        self.assertFalse(Payout.objects.exists())
        # Monto distinto al que vio en la revisión: tampoco
        c.post("/cobros/retiros/", {"confirmado": "1", "monto_esperado": "999"})
        self.assertFalse(Payout.objects.exists())
        r = c.get("/cobros/retiros/?confirmar=1")
        self.assertContains(r, "Confirmar y retirar")
        r = c.post("/cobros/retiros/", {"confirmado": "1", "monto_esperado": "2000"}, follow=True)
        self.assertEqual(Payout.objects.get().estado, "success")
        self.assertContains(r, "Depositado")
