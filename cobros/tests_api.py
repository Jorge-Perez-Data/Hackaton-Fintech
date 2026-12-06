import base64
import json
from unittest import mock

from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings

from cobros.api import hash_llave, nueva_llave
from cobros.models import LlaveApi, Receptor, SolicitudCobro

LECTURA = {"comercio": "Bar Uno", "fecha_emision": "2026-12-05", "provider_usado": "gemini", "total_clp": 11000,
           "items": [{"descripcion": "Shop 1 de 2", "cantidad": 1, "monto_clp": 3000},
                     {"descripcion": "Shop 2 de 2", "cantidad": 1, "monto_clp": 3000},
                     {"descripcion": "Papas", "cantidad": 1, "monto_clp": 5000}],
           "suma_items_clp": 11000, "suma_cuadrada": True}


@override_settings(PAYKU_ALLOW_SANDBOX_SIMULATOR=True)
class ApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ana@x.cl", email="ana@x.cl", password="482916", first_name="Ana")
        self.rec = Receptor.objects.create(user=self.user, alias="ana", rut="11111111-1", banco="BCI", tipo_cuenta="Cuenta Vista",
                                           numero_cuenta="12345678", telefono="+56911112222", verificado=True)
        self.llave, h = nueva_llave()
        LlaveApi.objects.create(receptor=self.rec, prefijo=self.llave[:10], hash=h)
        self.c = Client(enforce_csrf_checks=True)
        self.h = {"HTTP_AUTHORIZATION": f"Bearer {self.llave}"}

    def post(self, url, data):
        return self.c.post(url, json.dumps(data), content_type="application/json", **self.h)

    def test_sin_llave_o_revocada_401(self):
        self.assertEqual(self.c.get("/api/v1/yo/").status_code, 401)
        self.assertEqual(self.c.get("/api/v1/yo/", HTTP_AUTHORIZATION="Bearer sdp_falsa").status_code, 401)
        LlaveApi.objects.update(revocada=True)
        self.assertEqual(self.c.get("/api/v1/yo/", **self.h).status_code, 401)

    def test_solo_hash_guardado(self):
        self.assertFalse(LlaveApi.objects.filter(hash=self.llave).exists())
        self.assertTrue(LlaveApi.objects.filter(hash=hash_llave(self.llave)).exists())

    def test_yo_sin_datos_bancarios(self):
        r = self.c.get("/api/v1/yo/", **self.h)
        self.assertEqual(r.json()["alias"], "ana")
        self.assertNotIn("12345678", r.content.decode())

    def test_crear_cobro_queda_propuesta_sin_link(self):
        r = self.post("/api/v1/cobros/", {"concepto": "Asado", "monto_clp": 30000, "personas": ["Beto", "Caro", "Dani"]})
        self.assertEqual(r.status_code, 201, r.content)
        d = r.json()
        self.assertEqual(d["estado"], "propuesta")
        self.assertNotIn("link_pago", d)
        self.assertEqual([p["nombre"] for p in d["personas"]], ["Beto", "Caro", "Dani"])
        sol = SolicitudCobro.objects.get(pk=d["id"])
        # El pagador no puede pagar una propuesta
        anon = Client()
        resp = anon.post(f"/p/{sol.token_publico}/", {"pagador_alias": "Beto", "pagador_email": "b@x.cl"})
        self.assertFalse(sol.partes.exclude(provider_tx_id="").exclude(provider_tx_id__isnull=True).exists())
        # Confirmación en la app
        web = Client(); web.force_login(self.user)
        self.assertContains(web.get(f"/cobros/{sol.id}/"), "Confirmar cobro")
        web.post(f"/cobros/{sol.id}/confirmar/")
        sol.refresh_from_db()
        self.assertEqual(sol.estado, "pendiente")
        self.assertIn("link_pago", self.c.get(f"/api/v1/cobros/{sol.id}/", **self.h).json())

    def test_idempotencia(self):
        a = self.post("/api/v1/cobros/", {"concepto": "Clase", "monto_clp": 8000, "idempotency_key": "k1"}).json()
        b = self.post("/api/v1/cobros/", {"concepto": "Clase", "monto_clp": 8000, "idempotency_key": "k1"}).json()
        self.assertEqual(a["id"], b["id"])

    def test_monto_invalido(self):
        r = self.post("/api/v1/cobros/", {"concepto": "X", "monto_clp": 100})
        self.assertEqual(r.status_code, 400)
        self.assertIn("500", r.json()["error"])

    def test_escanear_y_dividir_boleta(self):
        with mock.patch("cobros.api.scan_receipt_image", return_value=LECTURA) as scan:
            r = self.post("/api/v1/boletas/escanear/", {"imagen_base64": base64.b64encode(b"jpeg").decode()})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(scan.call_args.args[0], b"jpeg")
        lec = r.json()
        self.assertEqual([i["indice"] for i in lec["items"]], [0, 1, 2])
        r = self.post("/api/v1/cobros/dividir-boleta/", {
            "concepto": "Bar Uno", "items": lec["items"], "personas": ["Yo", "Beto"],
            "asignaciones": [[0], [1], [0, 1]], "yo_index": 0, "lectura": lec["lectura"]})
        self.assertEqual(r.status_code, 201, r.content)
        d = r.json()
        self.assertEqual(d["estado"], "propuesta")
        self.assertEqual(d["monto_total_clp"], 5500)  # Beto: 3000 + 2500
        self.assertEqual(d["personas"], [{"nombre": "Beto", "monto_clp": 5500, "estado": "pendiente", "es_contacto": False}])

    def test_escanear_foto_mala_422(self):
        from boletas.parser import OCRError
        with mock.patch("cobros.api.scan_receipt_image", side_effect=OCRError("Borrosa", reintentar_foto=True, consejos=["Más luz"])):
            r = self.post("/api/v1/boletas/escanear/", {"imagen_base64": base64.b64encode(b"x").decode()})
        self.assertEqual(r.status_code, 422)
        self.assertTrue(r.json()["reintentar_foto"])

    def test_no_ve_cobros_de_otro(self):
        otro = User.objects.create_user(username="z@x.cl", password="135790")
        rz = Receptor.objects.create(user=otro, alias="zeta")
        from cobros.services import crear_solicitud_cobro
        ajeno = crear_solicitud_cobro(receptor=rz, concepto="Ajeno", monto_total_clp=1000)
        self.assertEqual(self.c.get(f"/api/v1/cobros/{ajeno.id}/", **self.h).status_code, 404)
        self.assertEqual(self.post(f"/api/v1/cobros/{ajeno.id}/cancelar/", {}).status_code, 404)

    def test_listar_y_cancelar(self):
        d = self.post("/api/v1/cobros/", {"concepto": "Clase", "monto_clp": 8000}).json()
        lista = self.c.get("/api/v1/cobros/", **self.h).json()["cobros"]
        self.assertEqual([c["id"] for c in lista], [d["id"]])
        self.assertEqual(self.post(f"/api/v1/cobros/{d['id']}/cancelar/", {}).json()["estado"], "cancelada")

    def test_pantalla_llaves_pide_pin_y_muestra_una_vez(self):
        web = Client(); web.force_login(self.user)
        r = web.post("/cuentas/llaves/", {"accion": "crear", "nombre": "Claude", "pin": "000000"})
        self.assertContains(r, "PIN incorrecto")
        r = web.post("/cuentas/llaves/", {"accion": "crear", "nombre": "Claude", "pin": "482916"})
        self.assertContains(r, "Tu llave nueva")
        self.assertNotContains(web.get("/cuentas/llaves/"), "Tu llave nueva")
        k = LlaveApi.objects.get(nombre="Claude")
        web.post("/cuentas/llaves/", {"accion": "revocar", "id": k.pk})
        k.refresh_from_db()
        self.assertTrue(k.revocada)


@override_settings(PAYKU_ALLOW_SANDBOX_SIMULATOR=True)
class TokenChatTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ana@x.cl", password="482916")
        self.rec = Receptor.objects.create(user=self.user, alias="ana", verificado=True)
        from cobros.api import token_chat
        self.tok = token_chat(self.rec)
        self.h = {"HTTP_AUTHORIZATION": f"Bearer {self.tok}"}

    def test_token_chat_sirve_y_no_cancela(self):
        c = Client()
        self.assertEqual(c.get("/api/v1/yo/", **self.h).json()["alias"], "ana")
        d = c.post("/api/v1/cobros/", json.dumps({"concepto": "Clase", "monto_clp": 8000}), content_type="application/json", **self.h).json()
        self.assertEqual(d["estado"], "propuesta")
        self.assertEqual(c.post(f"/api/v1/cobros/{d['id']}/cancelar/", "{}", content_type="application/json", **self.h).status_code, 403)

    def test_token_chat_vence_y_no_se_puede_falsificar(self):
        c = Client()
        with mock.patch("cobros.api.TTL_CHAT_SEG", -1):
            self.assertEqual(c.get("/api/v1/yo/", **self.h).status_code, 401)
        self.assertEqual(c.get("/api/v1/yo/", HTTP_AUTHORIZATION="Bearer " + self.tok[:-3] + "abc").status_code, 401)

    def test_foto_en_el_chat(self):
        web = Client(); web.force_login(self.user)
        from django.core.files.uploadedfile import SimpleUploadedFile
        with mock.patch("asistente.views.scan_receipt_image", return_value=LECTURA):
            r = web.post("/asistente/boleta/", {"boleta": SimpleUploadedFile("b.jpg", b"x", "image/jpeg")})
        d = r.json()
        self.assertEqual(len(d["items"]), 3)
        self.assertIn("dividir_boleta", d["mensaje"])
        self.assertIn('"indice":2', d["mensaje"])


@override_settings(PAYKU_ALLOW_SANDBOX_SIMULATOR=True)
class ContactosBaseTests(TestCase):
    """El asistente toma a las personas desde los contactos del usuario."""

    def setUp(self):
        from cobros.models import Contacto
        from cobros.api import token_chat
        u = User.objects.create_user(username="ana@x.cl", password="482916")
        self.rec = Receptor.objects.create(user=u, alias="ana", verificado=True)
        self.beto = Contacto.objects.create(receptor=self.rec, nombre="Roberto Muñoz", telefono="+56911111111", email="beto@x.cl")
        Contacto.objects.create(receptor=self.rec, nombre="Carolina Díaz", telefono="+56922222222")
        Contacto.objects.create(receptor=self.rec, nombre="Carolina Soto", email="cs@x.cl")
        self.h = {"HTTP_AUTHORIZATION": "Bearer " + token_chat(self.rec)}

    def post(self, url, data):
        return Client().post(url, json.dumps(data), content_type="application/json", **self.h)

    def test_lista_sin_datos_personales(self):
        d = Client().get("/api/v1/contactos/?q=caro", **self.h).json()["contactos"]
        self.assertEqual([c["nombre"] for c in d], ["Carolina Díaz", "Carolina Soto"])
        self.assertNotIn("+5691", json.dumps(d))

    def test_cobro_dividido_usa_el_contacto(self):
        d = self.post("/api/v1/cobros/", {"concepto": "Asado", "monto_clp": 20000, "personas": ["roberto", "Carolina Diaz"]}).json()
        self.assertEqual([(p["nombre"], p["es_contacto"]) for p in d["personas"]], [("Roberto Muñoz", True), ("Carolina Díaz", True)])
        parte = SolicitudCobro.objects.get(pk=d["id"]).partes.order_by("id").first()
        self.assertEqual((parte.contacto_id, parte.pagador_email), (self.beto.id, "beto@x.cl"))

    def test_nombre_ambiguo_pide_precisar(self):
        r = self.post("/api/v1/cobros/", {"concepto": "Asado", "monto_clp": 20000, "personas": ["Roberto", "Carolina"]})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Carolina Díaz, Carolina Soto", r.json()["error"])

    def test_boleta_dividida_enlaza_contactos(self):
        d = self.post("/api/v1/cobros/dividir-boleta/", {
            "items": LECTURA["items"], "personas": ["Yo", "Roberto", "Pedro"], "asignaciones": [[0], [1], [2]], "yo_index": 0}).json()
        self.assertEqual([(p["nombre"], p["es_contacto"]) for p in d["personas"]], [("Roberto Muñoz", True), ("Pedro", False)])
