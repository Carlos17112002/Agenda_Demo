from django.conf import settings


def whatsapp_reminders_configured():
    """Report configuration readiness; this module intentionally does not send messages."""
    return all((
        settings.WHATSAPP_ENABLED,
        settings.WHATSAPP_PROVIDER == "meta_cloud",
        settings.WHATSAPP_ACCESS_TOKEN,
        settings.WHATSAPP_PHONE_NUMBER_ID,
        settings.WHATSAPP_REMINDER_TEMPLATE,
        settings.WHATSAPP_TEMPLATE_LANGUAGE,
    ))
