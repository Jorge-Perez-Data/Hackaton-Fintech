import json
from contextlib import contextmanager
from unittest import mock

from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings

from asistente import client as chatbot
from cobros.models import Receptor

CFG = dict(CHATBOT_API_URL="http://bot.test/api/v1", CHATBOT_CLIENT_ID="sdpay", CHATBOT_CLIENT_SECRET="s3cr3t")


class FakeStream:
    def __init__(self, status, lines):
        self.status_code, self._lines = status, lines

    def iter_lines(self):
        yield from self._lines


class AsistenteTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="cami@x.cl", password="x")
        Receptor.objects.create(user=self.user, alias="cami")
        self.c = Client()
        self.c.force_login(self.user)
        chatbot._token.update(value="", exp=0)

    def test_sin_configurar_muestra_aviso(self):
        with override_settings(CHATBOT_API_URL=""):
            self.assertContains(self.c.get("/asistente/"), "no está conectado")

    def test_requiere_login(self):
        self.assertEqual(Client().post("/asistente/stream/", "{}", content_type="application/json").status_code, 302)

    @override_settings(**CFG)
    def test_reenvia_stream_con_token_y_user_id_del_receptor(self):
        calls = {}

        def fake_post(url, data, timeout):
            calls["token"] = (url, data["client_id"])
            return mock.Mock(status_code=200, json=lambda: {"access_token": "tok", "expires_in": 3600})

        @contextmanager
        def fake_stream(method, url, json, headers, timeout):
            calls["stream"] = (url, json, headers["Authorization"])
            yield FakeStream(200, ['data: {"type": "tool", "content": "saldo_wallet"}', "", 'data: {"type": "token", "content": "Tienes $1.000"}'])

        with mock.patch("asistente.client.httpx.post", fake_post), mock.patch("asistente.client.httpx.stream", fake_stream):
            r = self.c.post("/asistente/stream/", json.dumps({"message": "¿saldo?"}), content_type="application/json")
            body = b"".join(r.streaming_content).decode()
        self.assertIn("Tienes $1.000", body)
        self.assertEqual(calls["token"], ("http://bot.test/api/v1/auth/token", "sdpay"))
        self.assertEqual(calls["stream"], ("http://bot.test/api/v1/chat/stream", {"message": "¿saldo?", "user_id": "sdpay-cami"}, "Bearer tok"))

    @override_settings(**CFG)
    def test_error_de_conexion_se_vuelve_evento_legible(self):
        import httpx

        with mock.patch("asistente.client.httpx.post", side_effect=httpx.ConnectError("x")):
            r = self.c.post("/asistente/stream/", json.dumps({"message": "hola"}), content_type="application/json")
            body = b"".join(r.streaming_content).decode()
        self.assertIn('"type": "error"', body)
        self.assertNotIn("s3cr3t", body)
