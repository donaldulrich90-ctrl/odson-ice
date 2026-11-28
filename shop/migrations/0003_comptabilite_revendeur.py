import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0002_location_livraison"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="cost_price",
            field=models.PositiveIntegerField(
                default=0,
                help_text="Coût de production d'une unité (eau, emballage, énergie…). Sert au calcul de la marge.",
                verbose_name="prix de revient (FCFA)",
            ),
        ),
        migrations.AlterField(
            model_name="product",
            name="pro_price",
            field=models.PositiveIntegerField(
                blank=True, null=True,
                help_text="Prix de gros pour les comptes pros et revendeurs validés. Vide = prix public.",
                verbose_name="prix gros (FCFA)",
            ),
        ),
        migrations.AlterField(
            model_name="customer",
            name="kind",
            field=models.CharField(
                choices=[("particulier", "Particulier"), ("pro", "Professionnel"), ("revendeur", "Revendeur")],
                default="particulier", max_length=12, verbose_name="type",
            ),
        ),
        migrations.CreateModel(
            name="Expense",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("date", models.DateField(default=django.utils.timezone.localdate, verbose_name="date")),
                ("category", models.CharField(choices=[("eau", "Eau"), ("energie", "Électricité / énergie"), ("emballage", "Emballage (sachets, sacs)"), ("salaires", "Salaires & main-d'œuvre"), ("carburant", "Carburant / livraison"), ("loyer", "Loyer"), ("maintenance", "Maintenance & réparations"), ("amortissement", "Amortissement du matériel"), ("autre", "Autre")], default="autre", max_length=16, verbose_name="catégorie")),
                ("label", models.CharField(max_length=160, verbose_name="libellé")),
                ("amount", models.PositiveIntegerField(verbose_name="montant (FCFA)")),
                ("note", models.CharField(blank=True, max_length=255, verbose_name="note")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="saisie le")),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "charge", "verbose_name_plural": "charges", "ordering": ["-date", "-created_at"]},
        ),
    ]
