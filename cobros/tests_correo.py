import json

from django.contrib.auth.models import User
from django.core import mail
from django.test import Client, TestCase, override_settings

from cobros.models import Receptor, SolicitudCobro
from cobros.providers.payku import PaykuAdapter


@override_settings(PAYKU_ALLOW_SANDBOX_SIMULATOR=True, CORREO_SINCRONO=True, VAPID_PUBLIC_KEY="", VAPID_PRIVATE_KEY="",
                   EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class CorreoPagoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="cami@correo.cl", email="cami@correo.cl", password="x")
        Receptor.objects.create(user=self.user, alias="cami", rut="18456789-K", banco="BancoEstado", tipo_cuenta="CuentaRUT",
                                numero_cuenta="18456789", telefono="+56987654321", limite_monto_clp=2_000_000, verificado=True)
        self.c = Client(); self.c.force_login(self.user)

    def _pagar(self, email):
        self.c.post("/cobros/nuevo/", {"concepto": "Asado", "monto_total_clp": 8000, "modo": "single", "minutos_vencimiento": 15})
        cobro = SolicitudCobro.objects.get(concepto="Asado")
        anon = Client()
        anon.post(f"/p/{cobro.token_publico}/", {"pagador_alias": "Lucas", "pagador_email": email})
        parte = cobro.partes.first()
        PaykuAdapter.simulator_set_status(parte.provider_tx_id, "success")
        body = json.dumps({"order": parte.provider_order, "transaction_id": parte.provider_tx_id, "status": "success"})
        with self.captureOnCommitCallbacks(execute=True):
            anon.post("/webhooks/payku/", body, content_type="application/json")
        with self.captureOnCommitCallbacks(execute=True):  # webhook repetido: no debe volver a avisar
            anon.post("/webhooks/payku/", body, content_type="application/json")
        return parte

    def test_pago_avisa_al_receptor_y_manda_comprobante_al_pagador(self):
        parte = self._pagar("lucas@correo.cl")
        self.assertEqual(len(mail.outbox), 2)
        al_receptor, al_pagador = mail.outbox
        self.assertEqual(al_receptor.to, ["cami@correo.cl"])
        self.assertIn("Te pagaron $8.000", al_receptor.subject)
        self.assertIn("Lucas pagó «Asado»", al_receptor.body)
        self.assertIn(f"/cobros/{parte.solicitud_id}/", al_receptor.body)
        self.assertEqual(al_pagador.to, ["lucas@correo.cl"])
        self.assertIn("/c/", al_pagador.body)
        self.assertNotIn("18456789", al_receptor.body + al_pagador.body)  # sin datos bancarios
        self.assertTrue(al_receptor.alternatives)  # versión HTML

    def test_sin_correo_real_del_pagador_solo_avisa_al_receptor(self):
        self._pagar("lucas@demo.cl")
        self.assertEqual([m.to for m in mail.outbox], [["cami@correo.cl"]])

    def test_falla_del_correo_no_rompe_el_pago(self):
        with override_settings(EMAIL_BACKEND="cobros.tests_correo.BackendRoto"):
            parte = self._pagar("lucas@correo.cl")
        parte.refresh_from_db()
        self.assertEqual(parte.estado, "pagada")


class BackendRoto:
    def __init__(self, *a, **k):
        pass

    def send_messages(self, msgs):
        raise OSError("SMTP caído")
