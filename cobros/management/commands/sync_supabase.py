from django.core.management.base import BaseCommand

from cobros.models import Receptor
from cobros.supabase_client import get_supabase_client
from cobros.supabase_sync import get_saldo_receptor, sync_all_local_to_supabase


class Command(BaseCommand):
    help = "Sincroniza receptores, cobros, partes, boletas/ítems y eventos locales hacia las tablas reales de Supabase."

    def handle(self, *args, **options):
        client = get_supabase_client()
        counts = sync_all_local_to_supabase(client=client)
        self.stdout.write(
            self.style.SUCCESS(
                f"Sincronización Supabase OK -> receptores={counts['receptores']}, "
                f"solicitudes={counts['solicitudes']}, eventos={counts['eventos']}"
            )
        )
        for rec in Receptor.objects.all():
            saldo = get_saldo_receptor(rec, client=client)
            if saldo:
                self.stdout.write(
                    f"  @{rec.alias} (saldo_receptor): por_retirar=${saldo['por_retirar']:,} CLP | retirado=${saldo['retirado']:,} CLP"
                )
