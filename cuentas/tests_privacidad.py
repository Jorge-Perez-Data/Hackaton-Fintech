import json
from datetime import timedelta

from django.utils import timezone

from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings

from cobros.models import Consentimiento, Contacto, Parte, Receptor, SolicitudCobro
from cuentas import legal


def _cobro(receptor, estado, token):
    return SolicitudCobro.objects.create(receptor=receptor, concepto="Asado", subtotal_clp=5000, monto_total_clp=5000,
                                         estado=estado, token_publico=token, vence_en=timezone.now() + timedelta(hours=1))


def _registro(c, **extra):
    data = {"nombre": "Ana Soto", "email": "ana@correo.cl", "pin": "582039", "pin2": "582039"}
    data.update(extra)
    return c.post("/cuentas/registro/", data)


class RegistroConsentimientoTests(TestCase):
    def test_sin_aceptar_no_crea_cuenta(self):
        r = _registro(Client(), acepta_terminos="1")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "debes aceptar")
        self.assertFalse(User.objects.filter(email="ana@correo.cl").exists())

    def test_registro_guarda_consentimientos_con_version_e_ip_parcial(self):
        r = _registro(Client(REMOTE_ADDR="190.22.33.44", HTTP_USER_AGENT="Pixel"), acepta_terminos="1", acepta_privacidad="1")
        self.assertEqual(r.status_code, 302)
        u = User.objects.get(email="ana@correo.cl")
        tipos = set(u.consentimientos.values_list("tipo", flat=True))
        self.assertEqual(tipos, {"terminos", "privacidad"})  # comunicaciones es opcional y no se marcó
        c = u.consentimientos.get(tipo="privacidad")
        self.assertEqual(c.ip_parcial, "190.22.33.0")
        self.assertEqual(c.user_agent, "Pixel")
        self.assertEqual(legal.pendientes(u), [])

    def test_paginas_legales_publicas(self):
        for url, texto in (("/privacidad/", "Ley N° 21.719"), ("/terminos/", "no es un banco")):
            self.assertContains(Client().get(url), texto)


@override_settings(EXIGIR_CONSENTIMIENTO=True)
class ReaceptacionTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user(username="b@x.cl", email="b@x.cl", password="582039")
        Receptor.objects.create(user=self.u, alias="bx")
        self.c = Client(); self.c.force_login(self.u)

    def test_sin_version_vigente_pide_aceptar_y_luego_deja_pasar(self):
        r = self.c.get("/cobros/")
        self.assertRedirects(r, "/cuentas/consentimiento/?next=/cobros/", fetch_redirect_response=False)
        self.assertEqual(self.c.get("/privacidad/").status_code, 200)  # puede leer los documentos
        r = self.c.post("/cuentas/consentimiento/", {"terminos": "1", "privacidad": "1", "next": "/cobros/"})
        self.assertRedirects(r, "/cobros/", fetch_redirect_response=False)
        self.assertEqual(self.c.get("/cobros/").status_code, 200)

    def test_cambio_de_version_vuelve_a_pedir(self):
        Consentimiento.objects.create(user=self.u, tipo="terminos", version="2020-01-01")
        Consentimiento.objects.create(user=self.u, tipo="privacidad", version=legal.versiones()["privacidad"])
        self.assertEqual(legal.pendientes(self.u), ["terminos"])

    def test_next_externo_no_redirige_fuera(self):
        r = self.c.post("/cuentas/consentimiento/", {"terminos": "1", "privacidad": "1", "next": "https://malo.com/"})
        self.assertEqual(r["Location"], "/cobros/")


class DerechosTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user(username="d@x.cl", email="d@x.cl", password="582039", first_name="Dani")
        self.r = Receptor.objects.create(user=self.u, alias="dani", rut="11111111-1", banco="BCI", numero_cuenta="123456", telefono="+56911111111")
        Contacto.objects.create(receptor=self.r, nombre="Ana", telefono="+56922222222")
        self.c = Client(); self.c.force_login(self.u)

    def test_descargar_datos_pide_clave_y_entrega_json(self):
        self.assertEqual(self.c.post("/cuentas/privacidad/descargar/", {"pin": "000000"}).status_code, 302)
        r = self.c.post("/cuentas/privacidad/descargar/", {"pin": "582039", "pin2": "582039"})
        self.assertIn("attachment", r["Content-Disposition"])
        d = json.loads(r.content)
        self.assertEqual(d["perfil"]["rut"], "11111111-1")
        self.assertEqual(d["contactos"][0]["nombre"], "Ana")

    def test_eliminar_cuenta_anonimiza_y_conserva_pagos(self):
        sol = _cobro(self.r, "pendiente", "t1")
        r = self.c.post("/cuentas/privacidad/eliminar/", {"pin": "582039", "confirmacion": "eliminar"})
        self.assertRedirects(r, "/cuentas/login/", fetch_redirect_response=False)
        self.u.refresh_from_db(); self.r.refresh_from_db(); sol.refresh_from_db()
        self.assertFalse(self.u.is_active)
        self.assertEqual((self.u.email, self.u.first_name), ("", ""))
        self.assertEqual((self.r.rut, self.r.numero_cuenta, self.r.telefono), ("", "", ""))
        self.assertTrue(self.r.alias.startswith("eliminado-"))
        self.assertFalse(Contacto.objects.filter(receptor=self.r).exists())
        self.assertEqual(sol.estado, "cancelada")  # el registro queda, el link ya no cobra
        self.assertFalse(Client().login(username="d@x.cl", password="582039"))

    def test_no_elimina_con_saldo_por_retirar(self):
        sol = _cobro(self.r, "pagada", "t2")
        Parte.objects.create(solicitud=sol, monto_clp=5000, estado="pagada")
        r = self.c.post("/cuentas/privacidad/eliminar/", {"pin": "582039", "confirmacion": "ELIMINAR"}, follow=True)
        self.assertContains(r, "por retirar")
        self.u.refresh_from_db()
        self.assertTrue(self.u.is_active)

    def test_eliminar_exige_escribir_eliminar(self):
        self.c.post("/cuentas/privacidad/eliminar/", {"pin": "582039", "confirmacion": "si"})
        self.u.refresh_from_db()
        self.assertTrue(self.u.is_active)


class PrivacidadConPinYLlavesTests(TestCase):
    def setUp(self):
        from cobros.api import nueva_llave
        from cobros.models import LlaveApi, Receptor
        self.u = User.objects.create_user(username="e@x.cl", email="e@x.cl", password="582039")
        self.r = Receptor.objects.create(user=self.u, alias="eva")
        self.llave, h = nueva_llave()
        LlaveApi.objects.create(receptor=self.r, nombre="Claude", prefijo=self.llave[:10], hash=h)
        self.c = Client(); self.c.force_login(self.u)

    def test_descarga_incluye_llaves_sin_hash(self):
        r = self.c.post("/cuentas/privacidad/descargar/", {"pin": "582039"})
        self.assertEqual(r.status_code, 200)
        txt = r.content.decode()
        self.assertIn('"llaves_asistente"', txt)
        self.assertIn("Claude", txt)
        self.assertNotIn(self.llave[10:], txt)

    def test_eliminar_borra_llaves(self):
        from cobros.models import LlaveApi
        self.c.post("/cuentas/privacidad/eliminar/", {"pin": "582039", "confirmacion": "ELIMINAR"})
        self.assertFalse(LlaveApi.objects.exists())
        self.assertEqual(Client().get("/api/v1/yo/", HTTP_AUTHORIZATION=f"Bearer {self.llave}").status_code, 401)


@override_settings(EXIGIR_CONSENTIMIENTO=True)
class OrdenPinConsentimientoTests(TestCase):
    def test_primero_crea_pin_y_despues_acepta_terminos(self):
        User.objects.create_user(username="v@x.cl", email="v@x.cl", password="clave-antigua")
        c = Client()
        r = c.post("/cuentas/login/", {"identifier": "v@x.cl", "pin": "clave-antigua"})
        self.assertEqual(r.headers["Location"], "/cuentas/pin/")
        self.assertEqual(c.get("/cobros/").headers["Location"], "/cuentas/pin/")
        c.post("/cuentas/pin/", {"pin": "582039", "pin2": "582039"})
        self.assertTrue(c.get("/cobros/").headers["Location"].startswith("/cuentas/consentimiento/"))
