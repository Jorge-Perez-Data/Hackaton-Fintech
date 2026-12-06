import json

from django.conf import settings
from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings

from cobros.consumo import RepartoError, calcular_reparto, crear_cobro_por_consumo
from cobros.models import AsignacionItem, Boleta, Parte, Receptor
from cobros.services import DomainError, iniciar_pago_publico
from cobros.providers.base import ChargeResult


ITEMS = [
    {"descripcion": "Happy Hour", "monto_clp": 9990},
    {"descripcion": "Happy Hour", "monto_clp": 9990},
    {"descripcion": "Schop", "monto_clp": 6000},
    {"descripcion": "Papas", "monto_clp": 14990},
]


class RepartoTests(TestCase):
    def test_compartido_y_propina_igual_suman_exacto(self):
        filas = calcular_reparto(items=ITEMS, personas=["Ana", "Benja", "Cata", "Diego"],
                                 asignaciones=[[0], [1], [2], [0, 1, 2, 3]], propina_clp=4097, propina_modo="igual")
        self.assertEqual(sum(f["total_clp"] for f in filas), 40970 + 4097)
        self.assertEqual([f["consumo_clp"] for f in filas], [9990 + 3748, 9990 + 3748, 6000 + 3747, 3747])
        self.assertEqual([f["propina_clp"] for f in filas], [1025, 1024, 1024, 1024])

    def test_propina_proporcional_suma_exacto(self):
        filas = calcular_reparto(items=ITEMS, personas=["Ana", "Benja"], asignaciones=[[0], [0], [1], [0, 1]],
                                 propina_clp=4097, propina_modo="proporcional")
        self.assertEqual(sum(f["propina_clp"] for f in filas), 4097)
        self.assertGreater(filas[0]["propina_clp"], filas[1]["propina_clp"])

    def test_rechaza_item_sin_asignar_y_nombres_repetidos(self):
        with self.assertRaises(RepartoError):
            calcular_reparto(items=ITEMS, personas=["Ana"], asignaciones=[[0], [0], [], [0]], propina_clp=0, propina_modo="ninguna")
        with self.assertRaises(RepartoError):
            calcular_reparto(items=ITEMS, personas=["Ana", "ana"], asignaciones=[[0]] * 4, propina_clp=0, propina_modo="ninguna")

    def test_rechaza_propina_absurda(self):
        with self.assertRaises(RepartoError):
            calcular_reparto(items=ITEMS, personas=["Ana"], asignaciones=[[0]] * 4, propina_clp=999999, propina_modo="igual")


class FakeProvider:
    name = "fake"

    def crear_cobro(self, **kw):
        return ChargeResult(provider_name="fake", provider_tx_id="trx_test", payment_url="https://des.payku.cl/pay/x", status="register")


class FlujoConsumoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username=settings.DEMO_USER_EMAIL, password=settings.DEMO_USER_PASSWORD)
        self.receptor = Receptor.objects.create(
            user=self.user, rut="18456789-K", banco="BancoEstado", tipo_cuenta="CuentaRUT",
            numero_cuenta="18456789", alias="camilarojas", telefono="+56987654321", limite_monto_clp=2_000_000, verificado=True,
        )

    def test_vista_crea_una_parte_por_persona_y_guarda_lectura(self):
        c = Client()
        c.force_login(self.user)
        r = c.post("/boletas/escanear/", {"action": "demo"})
        self.assertContains(r, "Lo que leímos")
        payload = {"items": ITEMS, "personas": ["Ana", "Benja"], "asignaciones": [[0], [1], [0, 1], [0, 1]],
                   "propina_clp": 0, "propina_modo": "ninguna"}
        r = c.post("/boletas/escanear/", {"action": "emit", "concepto": "Bar", "payload": json.dumps(payload)})
        self.assertEqual(r.status_code, 302)
        partes = Parte.objects.order_by("id")
        self.assertEqual([p.pagador_alias for p in partes], ["Ana", "Benja"])
        self.assertEqual(sum(p.monto_clp for p in partes), 40970)
        self.assertEqual(AsignacionItem.objects.count(), 6)
        b = Boleta.objects.get()
        self.assertEqual(b.proveedor_ia, "mock")
        self.assertEqual(b.solicitud.modo, "consumo")

    def test_pago_publico_exige_elegir_parte(self):
        sol = crear_cobro_por_consumo(receptor=self.receptor, concepto="Bar", items_raw=ITEMS, personas=["Ana", "Benja"],
                                      asignaciones=[[0], [1], [0], [1]], propina_clp=0, propina_modo="ninguna")
        with self.assertRaises(DomainError):
            iniciar_pago_publico(solicitud=sol, pagador_alias="x", pagador_email="", provider=FakeProvider())
        benja = sol.partes.get(pagador_alias="Benja")
        parte = iniciar_pago_publico(solicitud=sol, pagador_alias="", pagador_email="", parte_id=benja.id, provider=FakeProvider())
        self.assertEqual(parte.id, benja.id)
        self.assertEqual(parte.monto_clp, 9990 + 14990)

    def test_pagina_publica_muestra_a_quien_elegir(self):
        sol = crear_cobro_por_consumo(receptor=self.receptor, concepto="Bar", items_raw=ITEMS, personas=["Ana", "Benja"],
                                      asignaciones=[[0], [1], [0], [1]], propina_clp=0, propina_modo="ninguna")
        benja = sol.partes.get(pagador_alias="Benja")
        r = Client().get(f"/p/{sol.token_publico}/?parte={benja.id}")
        self.assertContains(r, "¿Quién eres?")
        self.assertContains(r, f'value="{benja.id}" data-monto="{benja.monto_clp}" checked')


class YoEnLaBoletaTests(TestCase):
    """El receptor ("Yo") pagó la cuenta en el local: su consumo cuenta, pero no se le cobra."""

    def setUp(self):
        from django.contrib.auth.models import User
        self.receptor = Receptor.objects.create(user=User.objects.create_user(username="yo@demo.cl", password="x"),
                                                alias="yo", limite_monto_clp=1_000_000)

    @override_settings(SUPABASE_SYNC_ENABLED=False)
    def test_yo_no_tiene_parte_y_el_cobro_es_por_lo_de_los_demas(self):
        items = [{"descripcion": "Lomo", "cantidad": 1, "monto_clp": 10000},
                 {"descripcion": "Papas", "cantidad": 1, "monto_clp": 6000}]
        sol = crear_cobro_por_consumo(
            receptor=self.receptor, concepto="Cena", items_raw=items, personas=["Yo", "Ana", "Beto"],
            asignaciones=[[0], [0, 1, 2]], propina_clp=1600, propina_modo="igual", yo_index=0,
        )
        partes = {p.pagador_alias: p.monto_clp for p in sol.partes.all()}
        # Papas $6.000 / 3 = $2.000 c/u; propina $1.600 / 3 = $534, $533, $533 (el peso que sobra va al primero: Yo)
        self.assertEqual(partes, {"Ana": 2533, "Beto": 2533})
        self.assertEqual(sol.monto_total_clp, 5066)
        self.assertEqual(sum(partes.values()), sol.monto_total_clp)
        yo = sol.boleta.extraccion_json["yo"]
        self.assertEqual((yo["consumo_clp"], yo["propina_clp"], yo["total_clp"]), (12000, 534, 12534))
        self.assertEqual(yo["total_clp"] + sol.monto_total_clp, 16000 + 1600)
        self.assertEqual(sol.boleta.suma_items_clp, 16000)

    @override_settings(SUPABASE_SYNC_ENABLED=False)
    def test_solo_yo_no_crea_cobro(self):
        with self.assertRaisesMessage(RepartoError, "a quien cobrarle"):
            crear_cobro_por_consumo(receptor=self.receptor, concepto="x",
                                    items_raw=[{"descripcion": "Café", "monto_clp": 2000}], personas=["Yo"],
                                    asignaciones=[[0]], propina_clp=0, propina_modo="ninguna", yo_index=0)

    @override_settings(SUPABASE_SYNC_ENABLED=False)
    def test_yo_index_fuera_de_rango(self):
        with self.assertRaises(RepartoError):
            crear_cobro_por_consumo(receptor=self.receptor, concepto="x",
                                    items_raw=[{"descripcion": "Café", "monto_clp": 2000}], personas=["Ana"],
                                    asignaciones=[[0]], propina_clp=0, propina_modo="ninguna", yo_index=5)
