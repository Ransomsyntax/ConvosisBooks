from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('books', '0117_partial_sales_order_invoicing'),
    ]

    operations = [
        migrations.AddField(
            model_name='deliverychallan',
            name='billing_address_data',
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            model_name='deliverychallan',
            name='shipping_address_data',
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
