import json

from django.conf import settings
from django.contrib.auth.models import User
from django.test import Client, TestCase

from cobros.models import Contacto, Parte, Receptor, SolicitudCobro
from cobros.services import DomainError, cancelar_solicitud, crear_solicitud_cobro


class PantallasTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="cami@x.cl", password="x12345678")
        self.receptor = Receptor.objects.create(
            user=self.user, rut="18456789-K", banco="BancoEstado", tipo_cuenta="CuentaRUT",
            numero_cuenta="18456789", alias="cami", telefono="+56987654321", limite_monto_clp=2_000_000, verificado=True,
        )
        self.c = Client()
        self.c.force_login(self.user)

    def test_contactos_crear_editar_favorito_y_borrar(self):
        r = self.c.post("/cobros/contactos/", {"nombre": "Ana", "telefono": "+56 9 1111 2222"})
        self.assertEqual(r.status_code, 302)
        ana = Contacto.objects.get(nombre="Ana")
        self.assertContains(self.c.get("/cobros/contactos/"), "Ana")
        self.c.post("/cobros/contactos/", {"action": "fav", "contacto_id": ana.id})
        ana.refresh_from_db()
        self.assertTrue(ana.favorito)
        self.c.post(f"/cobros/contactos/{ana.id}/", {"nombre": "Ana P", "telefono": "+56 9 1111 2222", "favorito": "on"})
        ana.refresh_from_db()
        self.assertEqual(ana.nombre, "Ana P")
        self.c.post(f"/cobros/contactos/{ana.id}/", {"action": "delete"})
        self.assertFalse(Contacto.objects.exists())

    def test_no_se_ven_ni_editan_contactos_ajenos(self):
        otro = User.objects.create_user(username="otro@x.cl", password="x")
        rec2 = Receptor.objects.create(user=otro, alias="otro")
        ajeno = Contacto.objects.create(receptor=rec2, nombre="Secreto", telefono="+56911112223")
        self.assertNotContains(self.c.get("/cobros/contactos/"), "Secreto")
        self.assertEqual(self.c.get(f"/cobros/contactos/{ajeno.id}/").status_code, 404)

    def test_nuevo_cobro_dividido_con_contactos(self):
        a = Contacto.objects.create(receptor=self.receptor, nombre="Ana", telefono="+56911112222")
        b = Contacto.objects.create(receptor=self.receptor, nombre="Beto", email="beto@x.cl")
        r = self.c.post("/cobros/nuevo/", {"concepto": "Asado", "monto_total_clp": "9000", "modo": "equal", "contacto_ids": [a.id, b.id]})
        self.assertEqual(r.status_code, 302)
        partes = Parte.objects.order_by("id")
        self.assertEqual([p.pagador_alias for p in partes], ["Ana", "Beto"])
        self.assertEqual(partes[1].pagador_email, "beto@x.cl")

    def test_boleta_con_contacto(self):
        a = Contacto.objects.create(receptor=self.receptor, nombre="Ana", telefono="+56911112222")
        self.c.post("/boletas/escanear/", {"action": "demo"})
        payload = {"items": [{"descripcion": "Pizza", "monto_clp": 1000}], "personas": ["Ana", "Yo"],
                   "contacto_ids": [a.id, None], "asignaciones": [[0, 1]], "propina_clp": 0, "propina_modo": "ninguna"}
        self.c.post("/boletas/escanear/", {"action": "emit", "concepto": "x", "payload": json.dumps(payload)})
        self.assertEqual(Parte.objects.get(pagador_alias="Ana").contacto_id, a.id)
        self.assertIsNone(Parte.objects.get(pagador_alias="Yo").contacto_id)

    def test_cancelar_cobro_sin_pagos(self):
        sol = crear_solicitud_cobro(receptor=self.receptor, concepto="X", monto_total_clp=1000)
        r = self.c.post(f"/cobros/{sol.id}/cancelar/")
        self.assertEqual(r.status_code, 302)
        sol.refresh_from_db()
        self.assertEqual(sol.estado, "cancelada")
        resp = Client().get(f"/p/{sol.token_publico}/")
        self.assertContains(resp, "Cobro cancelado")

    def test_no_cancela_si_alguien_pago(self):
        sol = crear_solicitud_cobro(receptor=self.receptor, concepto="X", monto_total_clp=1000)
        sol.partes.update(estado="pagada")
        with self.assertRaises(DomainError):
            cancelar_solicitud(receptor=self.receptor, solicitud=sol)

    def test_login_sin_sso_y_perfil_enmascara_cuenta(self):
        login = Client().get("/cuentas/login/")
        self.assertNotContains(login, "Continuar con Google")
        perfil = self.c.get("/cuentas/receptor/")
        self.assertContains(perfil, "****6789")
        self.assertNotContains(perfil, 'value="18456789"')

    def test_whatsapp_por_persona_con_telefono_del_contacto(self):
        a = Contacto.objects.create(receptor=self.receptor, nombre="Ana", telefono="+56911112222")
        b = Contacto.objects.create(receptor=self.receptor, nombre="Beto", email="beto@x.cl")
        sol = crear_solicitud_cobro(receptor=self.receptor, concepto="Asado", modo="equal", monto_total_clp=9000, contactos=[a, b])
        r = self.c.get(f"/cobros/{sol.id}/")
        self.assertContains(r, "https://wa.me/56911112222?text=Hola%20Ana")
        self.assertContains(r, "https://wa.me/?text=Hola%20Beto")
        self.assertContains(r, f"%3Fparte%3D{sol.partes.get(pagador_alias='Ana').id}")
