import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0003_comptabilite_revendeur"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="RentalPayment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("date", models.DateField(default=django.utils.timezone.localdate, verbose_name="date")),
                ("amount", models.PositiveIntegerField(verbose_name="montant (FCFA)")),
                ("note", models.CharField(blank=True, help_text="ex. « loyer novembre » ou « journée du 28/11 ».", max_length=160, verbose_name="note / période")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="saisi le")),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ("rental", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="payments", to="shop.rentalrequest", verbose_name="location")),
            ],
            options={"verbose_name": "encaissement de location", "verbose_name_plural": "encaissements de location", "ordering": ["-date", "-created_at"]},
        ),
    ]
