from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.exceptions import ValidationError

from apps.inventory.models import InventoryMovement, ProductVariant, StockBalance
from apps.inventory.services import InsufficientStock, create_manual_movement, record_movement
from apps.inventory.tests.utils import InventoryScenarioMixin


class ProductVariantModelTests(InventoryScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()

    def make_variant(self, sku="VAR-1", name="Rubio / M", **overrides):
        return ProductVariant.objects.create(
            company=self.company, product=self.product, sku=sku, name=name,
            attributes={"color": "Rubio", "talla": "M"}, **overrides,
        )

    def test_variant_sku_is_unique_per_company(self):
        self.make_variant()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_variant(name="Otra")

    def test_low_stock_threshold_prefers_min_stock(self):
        self.assertEqual(self.product.stock_alert_threshold, Decimal("5"))

        self.product.min_stock = Decimal("2")
        self.product.save(update_fields=["min_stock"])

        self.assertEqual(self.product.stock_alert_threshold, Decimal("2"))

    def test_stock_balance_unique_per_variant_and_plain_product(self):
        variant = self.make_variant()
        StockBalance.objects.create(
            company=self.company, warehouse=self.warehouse, product=self.product,
            quantity=Decimal("3"),
        )
        StockBalance.objects.create(
            company=self.company, warehouse=self.warehouse, product=self.product,
            variant=variant, quantity=Decimal("4"),
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            StockBalance.objects.create(
                company=self.company, warehouse=self.warehouse, product=self.product,
                variant=variant, quantity=Decimal("1"),
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            StockBalance.objects.create(
                company=self.company, warehouse=self.warehouse, product=self.product,
                quantity=Decimal("1"),
            )


class VariantLedgerTests(InventoryScenarioMixin, TestCase):
    def setUp(self):
        self.build_scenario()
        self.variant = ProductVariant.objects.create(
            company=self.company, product=self.product, sku="VAR-1", name="Rubio / M",
            price=Decimal("2500"), attributes={"color": "Rubio"},
        )

    def test_entry_and_exit_use_the_variant_balance(self):
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            variant=self.variant, kind="entry", quantity="10", unit_cost="1000",
            actor=self.owner,
        )
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            variant=self.variant, kind="exit", quantity="4", actor=self.owner,
        )

        balance = StockBalance.objects.get(
            company=self.company, warehouse=self.warehouse, product=self.product,
            variant=self.variant,
        )
        self.assertEqual(balance.quantity, Decimal("6"))
        self.assertFalse(StockBalance.objects.filter(
            company=self.company, warehouse=self.warehouse, product=self.product,
            variant__isnull=True,
        ).exists())
        movement = InventoryMovement.objects.filter(variant=self.variant).first()
        self.assertEqual(movement.variant_id, self.variant.id)

    def test_exit_cannot_take_more_than_the_variant_has(self):
        create_manual_movement(
            company=self.company, warehouse=self.warehouse, product=self.product,
            variant=self.variant, kind="entry", quantity="2", unit_cost="1000",
        )

        with self.assertRaises(InsufficientStock):
            create_manual_movement(
                company=self.company, warehouse=self.warehouse, product=self.product,
                variant=self.variant, kind="exit", quantity="3",
            )

    def test_variant_of_another_product_is_rejected(self):
        foreign_variant = ProductVariant.objects.create(
            company=self.company, product=self.product2, sku="VAR-2", name="Otro",
        )

        with self.assertRaises(ValidationError):
            record_movement(
                company=self.company, warehouse=self.warehouse, product=self.product,
                variant=foreign_variant, kind="entry", direction="in", quantity="1",
            )
