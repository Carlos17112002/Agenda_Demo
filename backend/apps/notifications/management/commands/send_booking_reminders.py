from django.core.management.base import BaseCommand

from apps.notifications.services import send_due_reminders


class Command(BaseCommand):
    help = "Envía el recordatorio de las reservas de las próximas 25 horas que aún no lo tienen."

    def handle(self, *args, **options):
        result = send_due_reminders()
        self.stdout.write(self.style.SUCCESS(
            f"Recordatorios: {result['queued']} enviados, {result['skipped']} omitidos, "
            f"{result['failed']} fallidos."
        ))
