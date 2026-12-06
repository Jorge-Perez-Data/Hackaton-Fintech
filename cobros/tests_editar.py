from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone
from datetime import timedelta

from cobros.models import Parte, Receptor, SolicitudCobro
from cobros.services import DomainError, editar_solicitud


@override_settings(PAYKU_PUBLIC_TOKEN="", PAYKU_ALLOW_SANDBOX_SIMULATOR=True, SUPABASE_SYNC_ENABLED=False)
class EditarCobroTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="e@demo.cl", password="x")
        self.receptor = Receptor.objects.create(user=self.user, alias="e")
        self.sol = SolicitudCobro.objects.create(
            codigo="E-1", receptor=self.receptor, concepto="Pizza", modo="equal", subtotal_clp=9000,
            monto_total_clp=9000, estado="pendiente", token_publico="tok-e1", vence_en=timezone.now() + timedelta(minutes=30),
        )
        for i in range(3):
            Parte.objects.create(solicitud=self.sol, pagador_alias=f"Persona {i + 1}", monto_clp=3000, estado="pendiente")

    def test_edita_reparte_y_mantiene_links(self):
        ids_antes = list(self.sol.partes.order_by("id").values_list("id", flat=True))
        editar_solicitud(receptor=self.receptor, solicitud=self.sol, concepto="Pizzas", monto_total_clp=10000,
                         nombres=["Ana", "Beto", "Caro"])
        self.sol.refresh_from_db()
        partes = list(self.sol.partes.order_by("id"))
        self.assertEqual([p.id for p in partes], ids_antes)
        self.assertEqual([p.pagador_alias for p in partes], ["Ana", "Beto", "Caro"])
        self.assertEqual([p.monto_clp for p in partes], [3333, 3333, 3334])
        self.assertEqual((self.sol.concepto, self.sol.monto_total_clp, self.sol.token_publico), ("Pizzas", 10000, "tok-e1"))

    def test_no_edita_si_alguien_esta_pagando(self):
        Parte.objects.filter(pk=self.sol.partes.first().pk).update(estado="iniciada")
        with self.assertRaises(DomainError):
            editar_solicitud(receptor=self.receptor, solicitud=self.sol, concepto="x", monto_total_clp=10000)

    def test_vista(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(f"/cobros/{self.sol.id}/"), "Editar cobro")
        r = self.client.post(f"/cobros/{self.sol.id}/editar/", {"concepto": "Pizzas", "monto_total_clp": "12000",
                                                               "nombres": ["Ana", "Beto", "Caro"]})
        self.assertRedirects(r, f"/cobros/{self.sol.id}/")
        self.sol.refresh_from_db()
        self.assertEqual(self.sol.monto_total_clp, 12000)
