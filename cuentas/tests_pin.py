from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase

from cobros.models import Receptor
from cuentas.pin import validar_pin


class ValidarPinTests(TestCase):
    def test_reglas(self):
        self.assertIsNone(validar_pin("583920"))
        for malo in ("12345", "1234567", "12a456", "111111", "123456", "987654", "121212", "123123", "246810"):
            self.assertIsNotNone(validar_pin(malo), malo)
        self.assertIsNotNone(validar_pin("456789", rut="18.456.789-K"))
        self.assertIsNotNone(validar_pin("765432", telefono="+56987654321"))


class PinFlujoTests(TestCase):
    def setUp(self):
        cache.clear()
        self.u = User.objects.create_user(username="ana@demo.cl", email="ana@demo.cl", password="583920")
        Receptor.objects.create(user=self.u, rut="18456789-K", alias="ana", telefono="+56911112222")

    def test_registro_con_pin(self):
        c = Client()
        r = c.post("/cuentas/registro/", {"nombre": "Beto", "email": "beto@x.cl", "pin": "123456", "pin2": "123456"})
        self.assertContains(r, "secuencia")
        r = c.post("/cuentas/registro/", {"nombre": "Beto", "email": "beto@x.cl", "pin": "583920", "pin2": "583921"})
        self.assertContains(r, "no coinciden")
        r = c.post("/cuentas/registro/", {"nombre": "Beto", "email": "beto@x.cl", "pin": "583920", "pin2": "583920", "acepta_terminos": "1", "acepta_privacidad": "1"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(User.objects.get(email="beto@x.cl").check_password("583920"))

    def test_bloqueo_tras_5_intentos_aunque_cambie_el_formato_del_rut(self):
        c = Client()
        for ident in ("18456789-K", "18.456.789-k", "18456789k", "18456789-K"):
            r = c.post("/cuentas/login/", {"identifier": ident, "pin": "000001"})
        self.assertContains(r, "Te queda 1 intento")
        c.post("/cuentas/login/", {"identifier": "18.456.789-K", "pin": "000001"})
        r = c.post("/cuentas/login/", {"identifier": "18456789-K", "pin": "583920"})
        self.assertContains(r, "Demasiados intentos")  # ni con el PIN correcto mientras está bloqueado
        self.assertNotIn("_auth_user_id", c.session)

    def test_cuenta_antigua_entra_con_contrasena_y_debe_crear_pin(self):
        self.u.set_password("viejaClave99"); self.u.save()
        c = Client()
        r = c.post("/cuentas/login/", {"identifier": "ana@demo.cl", "pin": "viejaClave99"})
        self.assertRedirects(r, "/cuentas/pin/", fetch_redirect_response=False)
        self.assertRedirects(c.get("/cobros/"), "/cuentas/pin/", fetch_redirect_response=False)  # no puede seguir sin PIN
        r = c.post("/cuentas/pin/", {"pin": "583920", "pin2": "583920"})
        self.assertRedirects(r, "/cobros/", fetch_redirect_response=False)
        self.assertEqual(c.get("/cobros/").status_code, 200)
        self.u.refresh_from_db()
        self.assertTrue(self.u.check_password("583920"))

    def test_cambiar_pin_pide_el_actual(self):
        c = Client(); c.force_login(self.u)
        r = c.post("/cuentas/pin/", {"pin_actual": "000000", "pin": "750193", "pin2": "750193"}, follow=True)
        self.assertContains(r, "PIN actual no es correcto")
        r = c.post("/cuentas/pin/", {"pin_actual": "583920", "pin": "750193", "pin2": "750193"})
        self.assertRedirects(r, "/cuentas/receptor/", fetch_redirect_response=False)
        self.u.refresh_from_db()
        self.assertTrue(self.u.check_password("750193"))
        self.assertIn("_auth_user_id", c.session)  # cambiar el PIN no cierra esta sesión

    def test_next_externo_no_redirige_fuera(self):
        r = Client().post("/cuentas/login/?next=https://malo.com/", {"identifier": "ana@demo.cl", "pin": "583920"})
        self.assertEqual(r["Location"], "/cobros/")
