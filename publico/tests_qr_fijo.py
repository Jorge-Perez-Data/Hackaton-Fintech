from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings

from cobros.models import Parte, Receptor


@override_settings(PAYKU_ALLOW_SANDBOX_SIMULATOR=True)
class QrFijoTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user(username="v@x.cl", email="v@x.cl", password="x", first_name="Vale")
        self.r = Receptor.objects.create(user=self.u, alias="vale", rut="18456789-K", banco="BCI", tipo_cuenta="CuentaRUT",
                                         numero_cuenta="123456", telefono="+56911111111", limite_monto_clp=200_000, verificado=True)

    def test_pagador_ve_formulario_sin_qr(self):
        r = Client().get("/u/vale/")
        self.assertContains(r, "¿Cuánto le vas a pagar?")
        self.assertContains(r, 'name="pagador_alias"')
        self.assertNotContains(r, "<svg class=\"qr")
        self.assertNotContains(r, "cliente@demo.cl")

    def test_dueno_ve_su_qr_y_puede_ver_como_pagador(self):
        c = Client(); c.force_login(self.u)
        self.assertContains(c.get("/u/vale/"), "Tu QR fijo")
        self.assertContains(c.get("/u/vale/?vista=pagador"), "¿Cuánto le vas a pagar?")

    def test_paga_con_monto_nombre_y_motivo(self):
        r = Client().post("/u/vale/", {"monto_clp": "12.500", "pagador_alias": "  Ana  Soto ", "motivo": "Clase de yoga"})
        self.assertEqual(r.status_code, 302)
        p = Parte.objects.get()
        self.assertEqual((p.monto_clp, p.pagador_alias, p.solicitud.concepto), (12500, "Ana Soto", "Clase de yoga"))

    def test_sin_motivo_usa_el_nombre(self):
        Client().post("/u/vale/", {"monto_clp": "3000", "pagador_alias": "Beto"})
        self.assertEqual(Parte.objects.get().solicitud.concepto, "Pago de Beto")

    def test_valida_nombre_minimo_y_tope(self):
        for datos, msg in (({"monto_clp": "3000", "pagador_alias": ""}, "Escribe tu nombre"),
                           ({"monto_clp": "300", "pagador_alias": "Ana"}, "mínimo es $500"),
                           ({"monto_clp": "300000", "pagador_alias": "Ana"}, "máximo es $200.000")):
            r = Client().post("/u/vale/", datos)
            self.assertContains(r, msg)
        self.assertFalse(Parte.objects.exists())

    def test_receptor_sin_alta_no_recibe(self):
        self.r.numero_cuenta = ""; self.r.save()
        self.assertContains(Client().get("/u/vale/"), "todavía no recibe pagos")
