from django.db import migrations, models


def clear_provider_responses(apps, schema_editor):
    PaymentMethod = apps.get_model("billing", "BillingPaymentMethod")
    PaymentMethod.objects.using(schema_editor.connection.alias).update(raw={})


class Migration(migrations.Migration):

    dependencies = [
        ("billing", "0003_billingaddon_invoicelineitem_addoncheckout_and_more"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="billingpaymentmethod",
            name="unique_active_payment_method_per_company",
        ),
        migrations.AddConstraint(
            model_name="billingpaymentmethod",
            constraint=models.UniqueConstraint(
                fields=("company",),
                condition=models.Q(status__in=["authorized", "paused"]),
                name="unique_active_payment_method_per_company",
            ),
        ),
        migrations.RunPython(clear_provider_responses, migrations.RunPython.noop),
    ]
