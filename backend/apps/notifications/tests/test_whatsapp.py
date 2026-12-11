from django.test import SimpleTestCase, override_settings

from apps.notifications.whatsapp import whatsapp_reminders_configured


class WhatsAppConfigurationTests(SimpleTestCase):
    @override_settings(
        WHATSAPP_ENABLED=False,
        WHATSAPP_PROVIDER="meta_cloud",
        WHATSAPP_ACCESS_TOKEN="token",
        WHATSAPP_PHONE_NUMBER_ID="phone",
        WHATSAPP_REMINDER_TEMPLATE="booking_reminder",
    )
    def test_delivery_stays_unavailable_until_explicitly_enabled(self):
        self.assertFalse(whatsapp_reminders_configured())

    @override_settings(
        WHATSAPP_ENABLED=True,
        WHATSAPP_PROVIDER="meta_cloud",
        WHATSAPP_ACCESS_TOKEN="token",
        WHATSAPP_PHONE_NUMBER_ID="phone",
        WHATSAPP_REMINDER_TEMPLATE="booking_reminder",
        WHATSAPP_TEMPLATE_LANGUAGE="es",
    )
    def test_reports_ready_only_with_provider_credentials_and_template(self):
        self.assertTrue(whatsapp_reminders_configured())

    @override_settings(
        WHATSAPP_ENABLED=True,
        WHATSAPP_PROVIDER="meta_cloud",
        WHATSAPP_ACCESS_TOKEN="",
        WHATSAPP_PHONE_NUMBER_ID="phone",
        WHATSAPP_REMINDER_TEMPLATE="booking_reminder",
    )
    def test_missing_credential_keeps_delivery_unavailable(self):
        self.assertFalse(whatsapp_reminders_configured())
