from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings

from cobros.models import Contacto, Receptor
from cobros.services import DomainError, crear_solicitud_cobro, guardar_contacto


@override_settings(SUPABASE_SYNC_ENABLED=False)
class ContactoTests(TestCase):
    def setUp(self):
        u = User.objects.create_user(username="a@demo.cl", email="a@demo.cl", password="x")
        self.receptor = Receptor.objects.create(user=u, alias="ana", limite_monto_clp=1_000_000)
        u2 = User.objects.create_user(username="b@demo.cl", email="b@demo.cl", password="x")
        self.otro = Receptor.objects.create(user=u2, alias="beto", telefono="+56911112222")

    def test_guardar_normaliza_y_no_duplica(self):
        c1 = guardar_contacto(receptor=self.receptor, nombre="Beto", telefono="9 1111 2222")
        c2 = guardar_contacto(receptor=self.receptor, nombre="Beto R.", telefono="+56 9 1111 2222")
        self.assertEqual(c1.pk, c2.pk)
        self.assertEqual(Contacto.objects.get().telefono, "+56911112222")
        self.assertEqual(c2.receptor_vinculado, self.otro)  # ya usa la app

    def test_requiere_telefono_o_email(self):
        with self.assertRaises(DomainError):
            guardar_contacto(receptor=self.receptor, nombre="Sin datos")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Contacto.objects.create(receptor=self.receptor, nombre="x")

    def test_dividir_entre_contactos(self):
        cs = [
            guardar_contacto(receptor=self.receptor, nombre="Beto", telefono="911112222"),
            guardar_contacto(receptor=self.receptor, nombre="Caro", email="caro@demo.cl"),
            guardar_contacto(receptor=self.receptor, nombre="Dani", telefono="933334444"),
        ]
        sol = crear_solicitud_cobro(receptor=self.receptor, concepto="Asado", modo="equal", monto_total_clp=10_000, contactos=cs)
        partes = list(sol.partes.order_by("id"))
        self.assertEqual([p.contacto for p in partes], cs)
        self.assertEqual(sum(p.monto_clp for p in partes), 10_000)
        self.assertEqual(partes[1].pagador_email, "caro@demo.cl")

    def test_no_divide_con_contactos_ajenos(self):
        ajeno = guardar_contacto(receptor=self.otro, nombre="X", telefono="955556666")
        with self.assertRaises(DomainError):
            crear_solicitud_cobro(receptor=self.receptor, concepto="x", modo="equal", monto_total_clp=5000, contactos=[ajeno])
