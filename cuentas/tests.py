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


import re as _re

from django.core import mail
from django.test import override_settings as _ovr


@_ovr(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class RecuperarClaveTests(_TC):
    def setUp(self):
        User.objects.create_user(username="ana@demo.cl", email="ana@demo.cl", password="vieja123")

    def test_flujo_completo(self):
        r = self.client.post("/cuentas/clave/olvide/", {"email": "ana@demo.cl"})
        self.assertRedirects(r, "/cuentas/clave/enviada/")
        self.assertEqual(len(mail.outbox), 1)
        link = _re.search(r"https?://[^/]+(/cuentas/clave/nueva/\S+)", mail.outbox[0].body).group(1)
        r = self.client.get(link, follow=True)
        self.assertContains(r, "Crea tu nueva contraseña")
        r = self.client.post(r.redirect_chain[-1][0], {"new_password1": "nuevaClave99", "new_password2": "nuevaClave99"})
        self.assertRedirects(r, "/cuentas/clave/lista/")
        self.assertTrue(User.objects.get().check_password("nuevaClave99"))
        # El enlace sirve una sola vez
        self.assertContains(self.client.get(link, follow=True), "El enlace ya no sirve")

    def test_correo_inexistente_no_revela_nada(self):
        r = self.client.post("/cuentas/clave/olvide/", {"email": "nadie@demo.cl"})
        self.assertRedirects(r, "/cuentas/clave/enviada/")
        self.assertEqual(len(mail.outbox), 0)
