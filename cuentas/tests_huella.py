import base64
import hashlib
import json
import struct

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.contrib.auth.models import User
from django.test import Client, TestCase

from cuentas.huella import b64u, cbor_decode
from cuentas.models import LlaveAcceso

ORIGEN, RP = "http://testserver", "testserver"


def cbor(v) -> bytes:
    def cab(mayor, n):
        if n < 24:
            return bytes([mayor << 5 | n])
        for info, size in ((24, 1), (25, 2), (26, 4), (27, 8)):
            if n < 1 << (8 * size):
                return bytes([mayor << 5 | info]) + n.to_bytes(size, "big")
    if isinstance(v, int):
        return cab(0, v) if v >= 0 else cab(1, -1 - v)
    if isinstance(v, bytes):
        return cab(2, len(v)) + v
    if isinstance(v, str):
        return cab(3, len(v.encode())) + v.encode()
    if isinstance(v, dict):
        return cab(5, len(v)) + b"".join(cbor(k) + cbor(x) for k, x in v.items())
    raise TypeError(v)


class Equipo:
    """Autenticador falso con llave ES256, como el chip seguro de un teléfono."""

    def __init__(self):
        self.llave = ec.generate_private_key(ec.SECP256R1())
        self.cred_id = b"cred-" + bytes(range(16))
        self.contador = 0

    def _ad(self, flags, extra=b""):
        return hashlib.sha256(RP.encode()).digest() + bytes([flags]) + struct.pack(">I", self.contador) + extra

    def _cd(self, tipo, desafio, origen=ORIGEN):
        return json.dumps({"type": tipo, "challenge": desafio, "origin": origen}).encode()

    def crear(self, desafio, flags=0x45):
        n = self.llave.public_key().public_numbers()
        cose = cbor({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})
        ad = self._ad(flags, bytes(16) + len(self.cred_id).to_bytes(2, "big") + self.cred_id + cose)
        return {"id": b64u(self.cred_id), "clientDataJSON": b64u(self._cd("webauthn.create", desafio)),
                "attestationObject": b64u(cbor({"fmt": "none", "attStmt": {}, "authData": ad}))}

    def firmar(self, desafio, origen=ORIGEN, flags=0x05):
        self.contador += 1
        ad, cd = self._ad(flags), self._cd("webauthn.get", desafio, origen)
        firma = self.llave.sign(ad + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64u(self.cred_id), "clientDataJSON": b64u(cd), "authenticatorData": b64u(ad), "signature": b64u(firma)}


class HuellaTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ana@x.cl", email="ana@x.cl", password="482916")
        self.c = Client()
        self.equipo = Equipo()

    def post(self, url, data, c=None):
        return (c or self.c).post(url, json.dumps(data), content_type="application/json")

    def activar(self):
        self.c.force_login(self.user)
        o = self.post("/cuentas/huella/registro/opciones/", {"pin": "482916"}).json()
        self.assertEqual(o["authenticatorSelection"]["userVerification"], "required")
        return self.post("/cuentas/huella/registro/", self.equipo.crear(o["challenge"]))

    def entrar(self, c, **kw):
        o = self.post("/cuentas/huella/opciones/", {}, c).json()
        return self.post("/cuentas/huella/entrar/", self.equipo.firmar(o["challenge"], **kw), c)

    def test_activar_pide_pin(self):
        self.c.force_login(self.user)
        r = self.post("/cuentas/huella/registro/opciones/", {"pin": "000000"})
        self.assertEqual(r.status_code, 400)

    def test_activar_y_entrar_con_huella(self):
        r = self.activar()
        self.assertEqual(r.status_code, 200, r.content)
        llave = LlaveAcceso.objects.get(user=self.user)
        self.assertEqual(cbor_decode(bytes(llave.public_key))[0][3], -7)

        anon = Client()
        r = self.entrar(anon)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["next"], "/cobros/")
        self.assertEqual(int(anon.session["_auth_user_id"]), self.user.pk)
        llave.refresh_from_db()
        self.assertEqual(llave.sign_count, 1)
        self.assertIsNotNone(llave.ultimo_uso)

    def test_el_pin_sigue_funcionando(self):
        self.activar()
        r = Client().post("/cuentas/login/", {"identifier": "ana@x.cl", "pin": "482916"})
        self.assertEqual(r.status_code, 302)

    def test_rechaza_otro_origen_firma_mala_y_desafio_reusado(self):
        self.activar()
        anon = Client()
        self.assertEqual(self.entrar(anon, origen="https://falso.cl").status_code, 400)
        # desafío de un solo uso
        o = self.post("/cuentas/huella/opciones/", {}, anon).json()
        datos = self.equipo.firmar(o["challenge"])
        self.assertEqual(self.post("/cuentas/huella/entrar/", datos, anon).status_code, 200)
        anon2 = Client()
        self.assertEqual(self.post("/cuentas/huella/entrar/", datos, anon2).status_code, 400)
        # firma alterada
        o = self.post("/cuentas/huella/opciones/", {}, anon2).json()
        datos = self.equipo.firmar(o["challenge"])
        datos["signature"] = b64u(b"\x30\x06\x02\x01\x01\x02\x01\x01")
        r = self.post("/cuentas/huella/entrar/", datos, anon2)
        self.assertEqual(r.status_code, 400)
        self.assertNotIn("_auth_user_id", anon2.session)

    def test_sin_verificacion_biometrica_no_entra(self):
        self.activar()
        r = self.entrar(Client(), flags=0x01)  # presencia sin huella/rostro
        self.assertEqual(r.status_code, 400)

    def test_contador_que_retrocede_se_rechaza(self):
        self.activar()
        self.assertEqual(self.entrar(Client()).status_code, 200)
        self.equipo.contador = 0  # una copia clonada vuelve a 1
        self.assertEqual(self.entrar(Client()).status_code, 400)

    def test_quitar_huella_solo_la_propia(self):
        self.activar()
        llave = LlaveAcceso.objects.get()
        otro = User.objects.create_user(username="b@x.cl", password="135790")
        c2 = Client(); c2.force_login(otro)
        self.assertEqual(c2.post(f"/cuentas/huella/{llave.pk}/borrar/").status_code, 404)
        self.c.post(f"/cuentas/huella/{llave.pk}/borrar/")
        self.assertFalse(LlaveAcceso.objects.exists())
        r = self.entrar(Client())
        self.assertEqual(r.status_code, 400)
        self.assertTrue(r.json()["olvidar"])

    def test_pantallas_muestran_la_opcion(self):
        self.assertContains(Client().get("/cuentas/login/"), "Entrar con huella o Face ID")
        self.activar()
        self.assertContains(self.c.get("/cuentas/receptor/"), "Huella o Face ID")
