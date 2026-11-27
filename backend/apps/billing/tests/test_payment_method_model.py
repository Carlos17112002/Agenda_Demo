from django.test import TestCase

from apps.billing.models import BillingPaymentMethod
from apps.tenancy.tests.utils import make_company


class BillingPaymentMethodModelTests(TestCase):
    def test_company_starts_without_courtesy(self):
        company = make_company("cobro-modelo")
        self.assertFalse(company.billing_exempt)
        self.assertEqual(company.billing_exempt_reason, "")

    def test_payment_method_defaults(self):
        company = make_company("cobro-modelo-2")
        method = BillingPaymentMethod.objects.create(
            company=company, provider_reference="mp-123",
        )
        self.assertEqual(method.provider, BillingPaymentMethod.Provider.MERCADOPAGO)
        self.assertEqual(method.status, BillingPaymentMethod.Status.PENDING)
        self.assertEqual(method.card_last4, "")
        self.assertEqual(method.raw, {})
