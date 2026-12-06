from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from cobros.models import ItemBoleta, Parte, Receptor, SolicitudCobro
from cobros.supabase_client import is_supabase_enabled
from cobros.supabase_sync import sync_all_local_to_supabase
from cobros.utils import generate_public_token


class Command(BaseCommand):
    help = "Carga usuario demo (Camila Rojas) y cobros iniciales de prueba."

    def handle(self, *args, **options):
        user, created = User.objects.get_or_create(
            username=settings.DEMO_USER_EMAIL,
            defaults={"email": settings.DEMO_USER_EMAIL, "first_name": "Camila", "last_name": "Rojas"},
        )
        if created:
            user.set_password(settings.DEMO_USER_PASSWORD)
            user.save()

        receptor, _ = Receptor.objects.get_or_create(
            user=user,
            defaults={
                "rut": "18456789-K",
                "banco": "BancoEstado",
                "tipo_cuenta": "CuentaRUT",
                "numero_cuenta": "18456789",
                "alias": "camilarojas",
                "telefono": "+56987654321",
                "limite_monto_clp": 2_000_000,
                "verificado": True,
            },
        )

        now = timezone.now()
        code1 = f"{settings.APP_CODE_PREFIX}-2026-8842"
        if not SolicitudCobro.objects.filter(codigo=code1).exists():
            sol1 = SolicitudCobro.objects.create(
                codigo=code1,
                receptor=receptor,
                modo="receipt",
                concepto="Mesa en La Fuente",
                categoria="restaurante",
                subtotal_clp=44000,
                propina_clp=4400,
                monto_total_clp=48400,
                estado="parcial",
                token_publico=generate_public_token(code1),
                vence_en=now + timedelta(hours=6),
            )
            p_sofia = Parte.objects.create(
                solicitud=sol1,
                pagador_alias="Sofía",
                pagador_email="sofia@demo.cl",
                monto_clp=15400,
                estado="pagada",
                provider_order=f"{code1}-P1-SEED",
                provider_tx_id="seed_sofia",
                medio_pago="Fintoc",
                paid_at=now - timedelta(minutes=12),
            )
            for desc, amt, est, p in [
                ("Churrasco italiano", 9800, "pagado", p_sofia),
                ("Limonada menta jengibre", 4200, "pagado", p_sofia),
                ("Barros Luco", 10500, "disponible", None),
                ("Shop Kunstmann 500cc", 5500, "disponible", None),
                ("Papas bravas compartidas", 7000, "disponible", None),
                ("Empanadas de queso (x3)", 7000, "disponible", None),
            ]:
                ItemBoleta.objects.create(solicitud=sol1, parte=p, descripcion=desc, monto_clp=amt, estado=est)

        code2 = f"{settings.APP_CODE_PREFIX}-2026-8810"
        if not SolicitudCobro.objects.filter(codigo=code2).exists():
            sol2 = SolicitudCobro.objects.create(
                codigo=code2,
                receptor=receptor,
                modo="single",
                concepto="Corte de pelo + barba",
                categoria="servicios",
                subtotal_clp=15000,
                propina_clp=0,
                monto_total_clp=15000,
                estado="pagada",
                token_publico=generate_public_token(code2),
                vence_en=now + timedelta(hours=3),
            )
            Parte.objects.create(
                solicitud=sol2,
                pagador_alias="Diego M.",
                pagador_email="diego@demo.cl",
                monto_clp=15000,
                estado="pagada",
                provider_order=f"{code2}-P1-SEED",
                provider_tx_id="seed_diego",
                medio_pago="Apple Pay",
                paid_at=now - timedelta(hours=2),
            )

        if is_supabase_enabled():
            counts = sync_all_local_to_supabase()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Supabase sincronizado: {counts['receptores']} receptores, {counts['solicitudes']} solicitudes."
                )
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed demo ({settings.APP_NAME}) listo: {settings.DEMO_USER_EMAIL} / 18.456.789-K / +56 9 8765 4321 (clave: {settings.DEMO_USER_PASSWORD})"
            )
        )
