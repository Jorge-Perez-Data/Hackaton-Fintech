import json
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from cobros import push
from cobros.models import Parte, PushSuscripcion, Receptor, SolicitudCobro
from cobros.providers.base import ChargeStatusResult
from cobros.services import verificar_y_aplicar_estado_parte

SUB = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": "BPk", "auth": "xyz"}}


@override_settings(VAPID_PUBLIC_KEY="pub", VAPID_PRIVATE_KEY="priv", SUPABASE_SYNC_ENABLED=False,
                   PAYKU_PUBLIC_TOKEN="", PAYKU_ALLOW_SANDBOX_SIMULATOR=True)
class PushTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="p@demo.cl", password="x")
        self.receptor = Receptor.objects.create(user=self.user, alias="p")
        self.client.force_login(self.user)

    def test_suscribir_y_borrar(self):
        with mock.patch("pywebpush.webpush") as wp:
            r = self.client.post("/cobros/avisos/suscripcion/", json.dumps(SUB), content_type="application/json")
        self.assertEqual(r.json(), {"ok": True, "activo": True})
        self.assertEqual(wp.call_count, 1)  # aviso de bienvenida
        self.client.post("/cobros/avisos/suscripcion/", json.dumps(dict(SUB, borrar=True)), content_type="application/json")
        self.assertFalse(PushSuscripcion.objects.exists())

    def test_rechaza_endpoint_no_https(self):
        r = self.client.post("/cobros/avisos/suscripcion/", json.dumps(dict(SUB, endpoint="http://evil")), content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_aviso_al_confirmar_pago_y_limpia_suscripciones_vencidas(self):
        PushSuscripcion.objects.create(user=self.user, endpoint=SUB["endpoint"], p256dh="BPk", auth="xyz")
        sol = SolicitudCobro.objects.create(codigo="P-1", receptor=self.receptor, concepto="Asado", subtotal_clp=5000,
                                            monto_total_clp=5000, estado="pendiente", token_publico="tok-p1", vence_en=timezone.now())
        parte = Parte.objects.create(solicitud=sol, pagador_alias="Ana", monto_clp=5000, estado="iniciada", provider_tx_id="sim_1")
        prov = mock.Mock()
        prov.consultar_estado.return_value = ChargeStatusResult(provider_tx_id="sim_1", order="o", status="success", amount_clp=5000)
        with mock.patch("cobros.push.threading.Thread") as th, self.captureOnCommitCallbacks(execute=True):
            verificar_y_aplicar_estado_parte(parte, origen="webhook", provider=prov)
        user_id, payload = th.call_args.kwargs["args"]
        self.assertEqual(payload["title"], "Te pagaron $5.000")
        self.assertIn("Ana", payload["body"])

        from pywebpush import WebPushException
        err = WebPushException("gone", response=mock.Mock(status_code=410))
        with mock.patch("pywebpush.webpush", side_effect=err):
            push._enviar(self.user.id, payload)
        self.assertFalse(PushSuscripcion.objects.exists())
