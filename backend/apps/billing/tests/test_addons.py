from decimal import Decimal

from django.test import TestCase, override_settings

from apps.billing.addons import apply_addon_renewals, process_addon_payment
from apps.billing.gateway import (
    GatewayError, fake_addon_payment, fake_authorize, fake_preapproval_amount,
    reset_fake_state,
)
from apps.billing.gateway.base import RemotePayment
from apps.billing.models import (
    AddonCheckout, BillingAddon, BillingPaymentMethod, InvoiceLineItem,
    SubscriptionAddon,
)
from apps.billing.payment_methods import refresh_payment_method, start_checkout
from apps.billing.tests.utils import BillingScenarioMixin


@override_settings(
    BILLING_GATEWAY="fake",
    AGENDA_WEB_BASE_URL="http://panel.test",
)
class BillingAddonTests(BillingScenarioMixin, TestCase):
    def setUp(self):
        reset_fake_state()
        self.build_billing_scenario(
            billing_exempt=False,
            features={
                "branches": (True, 3),
                "workers": (True, 10),
            },
        )
        start_checkout(self.company, actor=self.owner)
        self.method = BillingPaymentMethod.objects.get(company=self.company)
        fake_authorize(self.method.provider_reference)
        refresh_payment_method(self.company)
        self.addon = BillingAddon.objects.get(code="branches")

    def create_checkout(self, quantity=1):
        response = self.client.post(
            "/api/v1/billing/add-ons/purchase/",
            {"addon": self.addon.code, "quantity": quantity},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        return AddonCheckout.objects.get(pk=response.data["checkout_id"]), response

    def test_paid_checkout_activates_cup_and_adds_recurring_price(self):
        checkout, response = self.create_checkout(quantity=2)
        self.assertEqual(response.data["quantity"], 2)
        self.assertEqual(Decimal(response.data["recurring_addition"]), Decimal("39980"))
        self.assertGreater(checkout.prorated_amount, Decimal("0"))
        self.assertLessEqual(checkout.prorated_amount, Decimal("39980"))

        # The fake checkout endpoint performs the same payment reconciliation as the webhook.
        result = self.client.get(
            f"/api/v1/billing/fake/addon-checkout/{checkout.provider_reference}/",
        )
        self.assertEqual(result.status_code, 302)

        checkout.refresh_from_db()
        self.assertEqual(checkout.status, AddonCheckout.Status.PAID)
        self.assertTrue(checkout.payment_reference)
        self.assertEqual(self.subscription.feature_limit("branches"), 5)
        self.assertEqual(fake_preapproval_amount(self.method.provider_reference), Decimal("59970"))
        self.assertTrue(
            InvoiceLineItem.objects.filter(
                invoice__company=self.company,
                quantity=2,
                total=checkout.prorated_amount,
            ).exists()
        )

    def test_rejected_payment_does_not_activate_addon(self):
        checkout, _ = self.create_checkout()
        payment = fake_addon_payment(checkout.provider_reference, status="rejected")

        self.assertFalse(process_addon_payment(payment))

        checkout.refresh_from_db()
        self.assertEqual(checkout.status, AddonCheckout.Status.FAILED)
        self.assertEqual(self.subscription.feature_limit("branches"), 3)

    def test_mismatched_payment_is_rejected_without_changing_checkout(self):
        checkout, _ = self.create_checkout()
        payment = RemotePayment(
            reference="wrong-amount",
            preapproval_reference="",
            status="approved",
            amount=checkout.prorated_amount + Decimal("1"),
            paid_at=checkout.created_at,
            external_reference=str(checkout.pk),
            currency=checkout.currency,
        )

        with self.assertRaises(GatewayError):
            process_addon_payment(payment)

        checkout.refresh_from_db()
        self.assertEqual(checkout.status, AddonCheckout.Status.PENDING)
        self.assertFalse(SubscriptionAddon.objects.filter(subscription=self.subscription).exists())

    def test_cancellation_reduces_recurring_total_at_renewal(self):
        checkout, _ = self.create_checkout()
        process_addon_payment(fake_addon_payment(checkout.provider_reference))
        response = self.client.post(
            "/api/v1/billing/add-ons/cancel/",
            {"addon": self.addon.code, "quantity": 1},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["cancelled_at_renewal"], 1)
        self.assertEqual(fake_preapproval_amount(self.method.provider_reference), Decimal("19990"))
        self.assertEqual(self.subscription.feature_limit("branches"), 4)
        self.assertEqual(
            SubscriptionAddon.objects.get(subscription=self.subscription).cancel_at_renewal_quantity,
            1,
        )

        apply_addon_renewals(self.subscription)
        self.assertEqual(self.subscription.feature_limit("branches"), 3)
