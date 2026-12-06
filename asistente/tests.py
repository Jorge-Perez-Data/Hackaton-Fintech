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

        def fake_post(url, data, timeout, **kw):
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
        url, payload, auth = calls["stream"]
        self.assertEqual((url, auth), ("http://bot.test/api/v1/chat/stream", "Bearer tok"))
        self.assertEqual({k: payload[k] for k in ("message", "user_id")}, {"message": "¿saldo?", "user_id": "sdpay-cami"})
        self.assertTrue(payload["sdpay_token"].startswith("sdpt_"))

    @override_settings(**CFG)
    def test_error_de_conexion_se_vuelve_evento_legible(self):
        import httpx

        with mock.patch("asistente.client.httpx.post", side_effect=httpx.ConnectError("x")):
            r = self.c.post("/asistente/stream/", json.dumps({"message": "hola"}), content_type="application/json")
            body = b"".join(r.streaming_content).decode()
        self.assertIn('"type": "error"', body)
        self.assertNotIn("s3cr3t", body)

    @override_settings(**CFG)
    def test_con_voz_usa_stream_voz_y_reenvia_audio(self):
        calls = {}

        @contextmanager
        def fake_stream(method, url, json, headers, timeout):
            calls["stream"] = (url, json)
            yield FakeStream(200, ['data: {"type": "token", "content": "Hola"}', 'data: {"type": "audio", "audio": "AAEA", "sample_rate": 24000}'])

        tok = mock.Mock(status_code=200, json=lambda: {"access_token": "tok", "expires_in": 3600})
        with mock.patch("asistente.client.httpx.post", return_value=tok), mock.patch("asistente.client.httpx.stream", fake_stream):
            r = self.c.post("/asistente/stream/", json.dumps({"message": "hola", "voz": "es"}), content_type="application/json")
            body = b"".join(r.streaming_content).decode()
        url, payload = calls["stream"]
        self.assertEqual(url, "http://bot.test/api/v1/chat/stream-voz")
        self.assertEqual({k: payload[k] for k in ("message", "user_id", "voz")}, {"message": "hola", "user_id": "sdpay-cami", "voz": "es"})
        self.assertIn('"type": "audio"', body)

    @override_settings(**CFG)
    def test_voz_desconocida_cae_a_stream_normal(self):
        calls = {}

        @contextmanager
        def fake_stream(method, url, json, headers, timeout):
            calls["url"] = url
            yield FakeStream(200, [])

        tok = mock.Mock(status_code=200, json=lambda: {"access_token": "tok", "expires_in": 3600})
        with mock.patch("asistente.client.httpx.post", return_value=tok), mock.patch("asistente.client.httpx.stream", fake_stream):
            r = self.c.post("/asistente/stream/", json.dumps({"message": "hola", "voz": "x"}), content_type="application/json")
            b"".join(r.streaming_content)
        self.assertEqual(calls["url"], "http://bot.test/api/v1/chat/stream")

    @override_settings(**CFG)
    def test_transcribir_reenvia_audio_y_devuelve_texto(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        def fake_post(url, **kw):
            if url.endswith("/auth/token"):
                return mock.Mock(status_code=200, json=lambda: {"access_token": "tok", "expires_in": 3600})
            self.assertEqual(url, "http://bot.test/api/v1/voz/transcribir")
            self.assertEqual(kw["headers"]["Authorization"], "Bearer tok")
            self.assertEqual(kw["files"]["audio"][1], b"RIFFxx")
            return mock.Mock(status_code=200, json=lambda: {"texto": " ¿Cuánto vendí? ", "idioma": "spa"})

        with mock.patch("asistente.client.httpx.post", fake_post):
            r = self.c.post("/asistente/transcribir/", {"audio": SimpleUploadedFile("voz.webm", b"RIFFxx", "audio/webm")})
        self.assertEqual(r.json(), {"texto": "¿Cuánto vendí?"})

    @override_settings(**CFG)
    def test_transcribir_sin_audio(self):
        self.assertEqual(self.c.post("/asistente/transcribir/").status_code, 422)

    @override_settings(**CFG)
    def test_transcribir_voz_desactivada_da_error_legible(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        def fake_post(url, **kw):
            if url.endswith("/auth/token"):
                return mock.Mock(status_code=200, json=lambda: {"access_token": "tok", "expires_in": 3600})
            return mock.Mock(status_code=503)

        with mock.patch("asistente.client.httpx.post", fake_post):
            r = self.c.post("/asistente/transcribir/", {"audio": SimpleUploadedFile("v.webm", b"x", "audio/webm")})
        self.assertEqual(r.status_code, 502)
        self.assertIn("voz no está activada", r.json()["error"])
