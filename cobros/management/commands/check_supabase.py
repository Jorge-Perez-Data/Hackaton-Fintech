from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

from cobros.supabase_client import SupabaseAPIError, SupabaseConfigError, get_supabase_client


class Command(BaseCommand):
    help = "Verifica la conexión a Supabase REST API y el motor de base de datos activo en Django."

    def handle(self, *args, **options):
        db_engine = settings.DATABASES["default"]["ENGINE"]
        db_name = settings.DATABASES["default"]["NAME"]
        self.stdout.write(f"Django DB engine: {db_engine} ({db_name})")
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
        self.stdout.write(self.style.SUCCESS("Django DB SELECT 1: OK"))

        try:
            client = get_supabase_client()
            tables = client.ping_and_list_tables()
            self.stdout.write(self.style.SUCCESS(f"Supabase REST API ({client.url}): OK"))
            if tables:
                self.stdout.write(f"Tablas expuestas en Supabase public: {', '.join(tables)}")
            else:
                self.stdout.write("Tablas expuestas en Supabase public: (ninguna todavía)")
        except (SupabaseConfigError, SupabaseAPIError) as exc:
            self.stderr.write(self.style.ERROR(f"Supabase REST error: {exc}"))
