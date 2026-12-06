"""Regresión: toda pantalla privada exige sesión, y la lista no se cae con cobros divididos."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import URLPattern, get_resolver
from django.utils import timezone

from cobros.models import Parte, Receptor, SolicitudCobro

# Rutas que deben funcionar sin sesión (webhooks de Payku)
PUBLICAS = {"cobros:payout_webhook"}


def _rutas(namespace):
    res = get_resolver()
    for p in res.namespace_dict[namespace][1].url_patterns:
        if isinstance(p, URLPattern):
            yield f"{namespace}:{p.name}", p


class AccesoPrivadoTests(TestCase):
    def test_todas_las_rutas_privadas_redirigen_al_login_sin_sesion(self):
        anon = Client()
        revisadas = 0
        for ns in ("cobros", "boletas", "asistente"):
            for nombre, patron in _rutas(ns):
                if nombre in PUBLICAS:
                    continue
                args = {k: 1 for k in patron.pattern.converters}
                from django.urls import reverse
                url = reverse(nombre, kwargs=args)
                for metodo in (anon.get, anon.post):
                    r = metodo(url)
                    self.assertEqual(r.status_code, 302, f"{nombre} {url} → {r.status_code}")
                    self.assertTrue(r["Location"].startswith("/cuentas/login/"), f"{nombre} → {r['Location']}")
                revisadas += 1
        self.assertGreater(revisadas, 15)


class ListaConCobroDivididoTests(TestCase):
    def test_lista_muestra_nombres_de_un_cobro_dividido(self):
        u = User.objects.create_user(username="c@x.cl", password="x")
        r = Receptor.objects.create(user=u, alias="cx")
        sol = SolicitudCobro.objects.create(receptor=r, concepto="Asado", modo="equal", subtotal_clp=6000,
                                            monto_total_clp=6000, token_publico="tk1", vence_en=timezone.now() + timedelta(hours=1))
        for n in ("Ana", "Beto"):
            Parte.objects.create(solicitud=sol, pagador_alias=n, monto_clp=3000)
        c = Client(); c.force_login(u)
        resp = c.get("/cobros/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Ana, Beto")
