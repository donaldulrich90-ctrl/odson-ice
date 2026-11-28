from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0004_rentalpayment"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="is_reservation",
            field=models.BooleanField(
                default=False,
                help_text="Commande dont une partie dépasse le stock disponible : à confirmer selon la production.",
                verbose_name="réservation",
            ),
        ),
    ]
