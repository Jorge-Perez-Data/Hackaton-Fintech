from django.test import TestCase

# Create your tests here.


from django.contrib.auth.models import User
from django.test import TestCase as _TC

from cobros.models import Receptor


class LoginCorreoORutTests(_TC):
    def setUp(self):
        u = User.objects.create_user(username="ana@demo.cl", email="ana@demo.cl", password="clave123")
        Receptor.objects.create(user=u, rut="18456789-K", alias="ana", telefono="+56911112222")

    def _entra(self, ident):
        r = self.client.post("/cuentas/login/", {"identifier": ident, "password": "clave123"})
        ok = "_auth_user_id" in self.client.session
        self.client.logout()
        return ok

    def test_correo(self):
        self.assertTrue(self._entra("ANA@demo.cl"))

    def test_rut_en_cualquier_formato(self):
        for rut in ["18456789-K", "18.456.789-k", "18456789k"]:
            self.assertTrue(self._entra(rut), rut)

    def test_telefono_ya_no(self):
        self.assertFalse(self._entra("+56911112222"))

    def test_rut_invalido_o_clave_mala(self):
        self.assertFalse(self._entra("18456789-1"))
        r = self.client.post("/cuentas/login/", {"identifier": "ana@demo.cl", "password": "mala"})
        self.assertNotIn("_auth_user_id", self.client.session)
