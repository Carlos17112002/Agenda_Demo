"""Tareas de Celery para notificaciones y recordatorios."""

from celery import shared_task

from apps.notifications.services import send_due_reminders


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_booking_reminders(self):
    """Envía el recordatorio de las reservas de las próximas 25 horas que aún no lo tienen.

    Está pensado para ejecutarse cada hora (vía Celery Beat o cron externo).
    """
    try:
        result = send_due_reminders()
        return result
    except Exception as exc:
        raise self.retry(exc=exc)