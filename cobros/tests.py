import json

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings

from cobros.models import EventoPago, Parte, Receptor, SolicitudCobro
from cobros.providers.payku import PaykuAdapter, sanitize_provider_payload
from cobros.utils import validate_chilean_rut


class AppDjangoFlowTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username=settings.DEMO_USER_EMAIL,
            email=settings.DEMO_USER_EMAIL,
            password=settings.DEMO_USER_PASSWORD,
            first_name="Camila",
            last_name="Rojas",
        )
        self.receptor = Receptor.objects.create(
            user=self.user,
            rut="18456789-K",
            banco="BancoEstado",
            tipo_cuenta="CuentaRUT",
            numero_cuenta="18456789",
            alias="camilarojas",
            telefono="+56987654321",
            limite_monto_clp=2_000_000,
            verificado=True,
        )

    def test_rut_modulo_11(self):
        self.assertTrue(validate_chilean_rut("18.456.789-K"))
        self.assertTrue(validate_chilean_rut("11.111.111-1"))
        self.assertFalse(validate_chilean_rut("18.456.789-0"))

    def test_login_django_auth_by_email_rut_and_phone(self):
        for identifier in (settings.DEMO_USER_EMAIL, "18.456.789-K", "+56 9 8765 4321"):
            self.client.logout()
            resp = self.client.post("/cuentas/login/", {"identifier": identifier, "password": settings.DEMO_USER_PASSWORD})
            self.assertEqual(resp.status_code, 302)
            self.assertEqual(resp.headers["Location"], "/cobros/")

    def test_sso_google_and_apple(self):
        for provider in ("google", "apple"):
            self.client.logout()
            resp = self.client.get(f"/cuentas/login/sso/{provider}/")
            self.assertEqual(resp.status_code, 302)
            self.assertEqual(resp.headers["Location"], "/cobros/")

    def test_registro_y_alta_receptor(self):
        resp = self.client.post(
            "/cuentas/registro/",
            {"nombre": "Diego Pérez", "email": "diego@nuevo.cl", "password": "password123"},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.headers["Location"], "/cuentas/receptor/")

        alta = self.client.post(
            "/cuentas/receptor/",
            {
                "rut": "11.111.111-1",
                "banco": "BCI",
                "tipo_cuenta": "Cuenta Vista",
                "numero_cuenta": "77889900",
                "alias": "diegoperez",
                "telefono": "+56 9 5555 4444",
            },
        )
        self.assertEqual(alta.status_code, 302)
        rec = Receptor.objects.get(alias="diegoperez")
        self.assertEqual(rec.banco, "BCI")
        self.assertEqual(rec.numero_cuenta, "77889900")
        self.assertTrue(rec.verificado)

    def test_crear_cobro_qr_sondeo_pago_y_webhook_idempotente(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            "/cobros/nuevo/",
            {"concepto": "Corte de pelo", "monto_total_clp": 8000, "modo": "single", "minutos_vencimiento": 15},
        )
        self.assertEqual(resp.status_code, 302)
        cobro = SolicitudCobro.objects.get(concepto="Corte de pelo")
        self.assertEqual(cobro.estado, "pendiente")
        self.assertTrue(cobro.token_publico)

        # Pantalla del QR + cuenta regresiva + sondeo JS
        det = self.client.get(f"/cobros/{cobro.id}/")
        self.assertEqual(det.status_code, 200)
        self.assertContains(det, "countdownClock")
        self.assertContains(det, f"/p/{cobro.token_publico}/")

        # Endpoint JSON de sondeo cada 3 s
        poll = self.client.get(f"/cobros/{cobro.id}/estado/")
        self.assertEqual(poll.status_code, 200)
        self.assertEqual(poll.json()["estado"], "pendiente")

        # Pagador sin login entra a /p/<token> y paga
        anon = Client()
        pay = anon.post(
            f"/p/{cobro.token_publico}/",
            {"pagador_alias": "Lucas", "pagador_email": "lucas@demo.cl"},
        )
        self.assertEqual(pay.status_code, 302)
        parte = cobro.partes.first()
        self.assertTrue(parte.provider_tx_id.startswith("sim_"))

        # Simulador aprueba pago + webhook duplicado debe ser idempotente
        PaykuAdapter.simulator_set_status(parte.provider_tx_id, "success")
        wh1 = anon.post(
            "/webhooks/payku/",
            data=json.dumps({"order": parte.provider_order, "transaction_id": parte.provider_tx_id, "status": "success"}),
            content_type="application/json",
        )
        self.assertEqual(wh1.status_code, 200)
        self.assertEqual(wh1.json()["estado"], "pagada")

        wh2 = anon.post(
            "/webhooks/payku/",
            data=json.dumps({"order": parte.provider_order, "transaction_id": parte.provider_tx_id, "status": "success"}),
            content_type="application/json",
        )
        self.assertEqual(wh2.status_code, 200)
        self.assertEqual(EventoPago.objects.filter(parte=parte).count(), 1)

        poll2 = self.client.get(f"/cobros/{cobro.id}/estado/")
        self.assertEqual(poll2.json()["estado"], "pagada")
        self.assertEqual(poll2.json()["monto_pagado_clp"], 8000)

    def test_boleta_ocr_y_alerta_prompt_injection(self):
        self.client.force_login(self.user)
        img = SimpleUploadedFile("boleta_maliciosa.jpg", b"fake-jpeg", content_type="image/jpeg")
        resp = self.client.post("/boletas/escanear/", {"action": "scan", "boleta": img})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Prompt injection bloqueado")

    def test_sanitize_drops_payer_bank_fields(self):
        clean = sanitize_provider_payload({"status": "success", "payer": {"rut": "11-1", "bank": "BCI", "name": "Ok"}})
        self.assertNotIn("rut", clean["payer"])
        self.assertNotIn("bank", clean["payer"])
        self.assertEqual(clean["payer"]["name"], "Ok")

    @override_settings(APP_NAME="PagoNuevo", APP_INITIALS="PN", APP_TAGLINE="Pagos al instante")
    def test_branding_centralizado_en_templates_y_manifest(self):
        login_resp = self.client.get("/cuentas/login/")
        self.assertEqual(login_resp.status_code, 200)
        self.assertContains(login_resp, "Inicia sesión en PagoNuevo")
        self.assertContains(login_resp, ">PN<")

        manifest_resp = self.client.get("/manifest.json")
        self.assertEqual(manifest_resp.status_code, 200)
        data = manifest_resp.json()
        self.assertEqual(data["short_name"], "PagoNuevo")
        self.assertEqual(data["name"], "PagoNuevo — Pagos al instante")
