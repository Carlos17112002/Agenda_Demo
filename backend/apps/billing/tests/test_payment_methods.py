from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.billing.gateway import (
    fake_add_payment, fake_authorize, fake_preapproval_amount, get_gateway,
    reset_fake_state,
)
from apps.billing.gateway.base import GatewayError
from apps.billing.models import (
    BillingAddon, BillingPaymentMethod, Invoice, Payment, Subscription,
    SubscriptionAddon,
)
from apps.billing.payment_methods import (
    cancel_payment_method, reconcile_method, refresh_payment_method, start_checkout,
)
from apps.billing.tests.utils import BillingScenarioMixin


@override_settings(
    BILLING_GATEWAY="fake",
    AGENDA_WEB_BASE_URL="http://panel.test",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class PaymentMethodServiceTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        reset_fake_state()
        self.build_billing_scenario(billing_exempt=False, trial_days=14)

    def test_checkout_schedules_first_charge_after_trial(self):
        result = start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        self.assertEqual(method.status, BillingPaymentMethod.Status.PENDING)
        self.assertIn(method.provider_reference, result["checkout_url"])
        self.assertGreaterEqual(method.next_payment_at, self.subscription.trial_ends_at)
        remote = get_gateway().get_preapproval(method.provider_reference)
        self.assertEqual(remote.status, "pending")

    def test_refresh_authorizes_and_keeps_trial_until_it_ends(self):
        start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)

        method = refresh_payment_method(self.company)

        self.assertEqual(method.status, BillingPaymentMethod.Status.AUTHORIZED)
        self.assertEqual(method.card_last4, "4242")
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, Subscription.Status.ACTIVE)
        self.assertEqual(self.subscription.current_period_end, self.subscription.trial_ends_at)
        self.assertFalse(self.client.get("/api/v1/customers/").status_code == 402)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("tarjeta", mail.outbox[0].subject.lower())

    def test_replacement_keeps_old_card_until_new_card_is_authorized(self):
        SubscriptionAddon.objects.create(
            company=self.company,
            subscription=self.subscription,
            addon=BillingAddon.objects.get(code=BillingAddon.Code.BRANCHES),
            quantity=1,
            unit_monthly_price=Decimal("19990"),
        )
        start_checkout(self.company, actor=self.owner)
        old_method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(old_method.provider_reference)
        refresh_payment_method(self.company)
        old_method.refresh_from_db()

        start_checkout(self.company, actor=self.owner)
        new_method = BillingPaymentMethod.objects.exclude(pk=old_method.pk).get(
            company=self.company,
        )
        self.assertEqual(old_method.status, BillingPaymentMethod.Status.AUTHORIZED)
        self.assertEqual(new_method.status, BillingPaymentMethod.Status.PENDING)
        from apps.billing.snapshot import billing_snapshot

        snapshot = billing_snapshot(self.company)
        self.assertEqual(snapshot["payment_method_status"], "authorized")
        self.assertEqual(snapshot["card_last4"], "4242")
        self.assertTrue(snapshot["pending_payment_method"])
        self.assertEqual(
            get_gateway().get_preapproval(old_method.provider_reference).status,
            "authorized",
        )

        fake_authorize(new_method.provider_reference, card_last4="1234")
        refresh_payment_method(self.company)

        old_method.refresh_from_db()
        new_method.refresh_from_db()
        self.assertEqual(old_method.status, BillingPaymentMethod.Status.CANCELLED)
        self.assertEqual(old_method.raw, {})
        self.assertEqual(new_method.status, BillingPaymentMethod.Status.AUTHORIZED)
        self.assertEqual(new_method.card_last4, "1234")
        self.assertEqual(new_method.raw, {})
        self.assertEqual(
            get_gateway().get_preapproval(old_method.provider_reference).status,
            "cancelled",
        )
        self.assertEqual(
            fake_preapproval_amount(new_method.provider_reference),
            Decimal("39980"),
        )
        snapshot = billing_snapshot(self.company)
        self.assertEqual(snapshot["card_last4"], "1234")
        self.assertFalse(snapshot["pending_payment_method"])

    def test_failed_card_replacement_keeps_current_method_authorized(self):
        start_checkout(self.company, actor=self.owner)
        old_method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(old_method.provider_reference)
        refresh_payment_method(self.company)
        start_checkout(self.company, actor=self.owner)
        new_method = BillingPaymentMethod.objects.exclude(pk=old_method.pk).get(
            company=self.company,
        )
        fake_authorize(new_method.provider_reference, card_last4="1234")
        gateway = get_gateway()
        cancel_preapproval = gateway.cancel_preapproval

        def fail_cancelling_current_method(reference):
            if reference == old_method.provider_reference:
                raise GatewayError("Mercado Pago no respondió.")
            cancel_preapproval(reference)

        with patch("apps.billing.payment_methods.get_gateway", return_value=gateway):
            with patch.object(
                gateway, "cancel_preapproval", side_effect=fail_cancelling_current_method,
            ):
                with self.assertRaises(GatewayError):
                    refresh_payment_method(self.company)

        old_method.refresh_from_db()
        new_method.refresh_from_db()
        self.assertEqual(old_method.status, BillingPaymentMethod.Status.AUTHORIZED)
        self.assertEqual(new_method.status, BillingPaymentMethod.Status.PENDING)
        self.assertEqual(
            get_gateway().get_preapproval(new_method.provider_reference).status,
            "cancelled",
        )

    def test_reconcile_records_approved_payment_once(self):
        start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)
        refresh_payment_method(self.company)
        fake_add_payment(method.provider_reference, amount="19990")

        method.refresh_from_db()
        self.assertEqual(reconcile_method(method), 1)
        self.assertEqual(Payment.objects.filter(company=self.company).count(), 1)
        self.assertEqual(Invoice.objects.filter(company=self.company).count(), 1)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, Subscription.Status.ACTIVE)
        self.assertGreater(self.subscription.current_period_end, self.subscription.trial_ends_at)
        self.assertEqual(reconcile_method(method), 0)
        self.assertEqual(Payment.objects.filter(company=self.company).count(), 1)

    def test_rejected_payment_marks_past_due_and_sends_email(self):
        start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)
        refresh_payment_method(self.company)
        mail.outbox.clear()
        method.refresh_from_db()
        fake_add_payment(method.provider_reference, amount="19990", status="rejected")

        reconcile_method(method)

        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, Subscription.Status.PAST_DUE)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("cobro", mail.outbox[0].subject.lower())

    def test_cancel_schedules_end_of_period(self):
        start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)
        refresh_payment_method(self.company)

        method = cancel_payment_method(self.company, actor=self.owner)

        self.assertEqual(method.status, BillingPaymentMethod.Status.CANCELLED)
        self.subscription.refresh_from_db()
        self.assertTrue(self.subscription.cancel_at_period_end)
        self.assertFalse(self.subscription.ended_at)

    def test_cancelling_subscription_also_cancels_pending_card_replacement(self):
        start_checkout(self.company, actor=self.owner)
        old_method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(old_method.provider_reference)
        refresh_payment_method(self.company)
        start_checkout(self.company, actor=self.owner)
        pending_method = BillingPaymentMethod.objects.exclude(pk=old_method.pk).get(
            company=self.company,
        )

        cancel_payment_method(self.company, actor=self.owner)

        old_method.refresh_from_db()
        pending_method.refresh_from_db()
        self.assertEqual(old_method.status, BillingPaymentMethod.Status.CANCELLED)
        self.assertEqual(pending_method.status, BillingPaymentMethod.Status.CANCELLED)
        self.assertEqual(
            get_gateway().get_preapproval(pending_method.provider_reference).status,
            "cancelled",
        )

    def test_checkout_recovers_company_without_open_subscription(self):
        self.subscription.ended_at = timezone.now()
        self.subscription.status = Subscription.Status.EXPIRED
        self.subscription.save(update_fields=["ended_at", "status"])
        start_checkout(self.company, actor=self.owner)
        self.assertEqual(
            Subscription.objects.filter(company=self.company, ended_at__isnull=True).count(), 1,
        )

    def test_expired_trial_enters_grace_after_authorization(self):
        self.subscription.trial_ends_at = timezone.now() - timedelta(days=1)
        self.subscription.save(update_fields=["trial_ends_at"])
        start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)
        refresh_payment_method(self.company)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, Subscription.Status.PAST_DUE)
        self.assertTrue(self.subscription.is_usable())

    def test_plan_change_updates_preapproval_amount(self):
        from apps.billing.gateway import fake_preapproval_amount
        from apps.billing.services import change_plan
        from apps.billing.tests.utils import make_plan

        start_checkout(self.company, actor=self.owner)
        method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(method.provider_reference)
        refresh_payment_method(self.company)
        other = make_plan("plan-sync-2", price="29990")
        change_plan(self.subscription, other, actor=self.owner)
        self.assertEqual(
            fake_preapproval_amount(method.provider_reference), Decimal("29990"),
        )
