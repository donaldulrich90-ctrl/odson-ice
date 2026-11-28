import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="weight_kg",
            field=models.DecimalField(
                decimal_places=2, default=0, max_digits=6,
                help_text="Poids du conditionnement. Sert à offrir la livraison dès 50 kg commandés.",
                verbose_name="poids (kg)",
            ),
        ),
        migrations.AddField(
            model_name="zone",
            name="distance_km",
            field=models.DecimalField(
                decimal_places=1, default=0, max_digits=5,
                help_text="Base du tarif de livraison (200 FCFA/km). 0 = à confirmer par téléphone.",
                verbose_name="distance depuis le siège (km)",
            ),
        ),
        migrations.AlterField(
            model_name="zone",
            name="delivery_fee",
            field=models.PositiveIntegerField(
                default=0,
                help_text="Montant facturé sous le seuil de gratuité. Laissez « Suggérer depuis la distance » le calculer.",
                verbose_name="frais de livraison (FCFA)",
            ),
        ),
        migrations.AlterField(
            model_name="order",
            name="delivery_slot",
            field=models.CharField(
                choices=[
                    ("midi", "Avant midi — commander avant 10h30"),
                    ("soir", "Avant 19h30 — commander avant 17h30"),
                    ("urgent", "Dès que possible"),
                ],
                default="midi", max_length=12, verbose_name="créneau",
            ),
        ),
        migrations.CreateModel(
            name="RentalEquipment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(choices=[("freezer", "Congélateur"), ("cooler", "Glacière")], max_length=10, verbose_name="type de matériel")),
                ("name", models.CharField(max_length=120, verbose_name="désignation")),
                ("slug", models.SlugField(unique=True)),
                ("capacity_label", models.CharField(help_text="ex. « 170 L · ~50 kg de glaçons »", max_length=120, verbose_name="capacité")),
                ("description", models.TextField(blank=True, verbose_name="description")),
                ("rental_price", models.PositiveIntegerField(verbose_name="tarif de location (FCFA)")),
                ("rental_period", models.CharField(choices=[("month", "par mois"), ("day", "par jour")], default="month", max_length=6, verbose_name="période")),
                ("deposit", models.PositiveIntegerField(verbose_name="caution (FCFA)")),
                ("min_weekly_kg", models.PositiveIntegerField(default=0, help_text="Condition d'éligibilité. 0 = aucune condition.", verbose_name="achat minimum (kg/semaine)")),
                ("deposit_terms", models.CharField(blank=True, help_text="ex. « rendue lorsque le matériel revient en bon état ».", max_length=255, verbose_name="conditions de restitution de la caution")),
                ("stock", models.PositiveIntegerField(default=0, verbose_name="unités disponibles")),
                ("image", models.ImageField(blank=True, upload_to="location/", verbose_name="photo")),
                ("static_image", models.CharField(blank=True, max_length=120, verbose_name="image par défaut")),
                ("is_active", models.BooleanField(default=True, verbose_name="proposé à la location")),
                ("position", models.PositiveIntegerField(default=0, verbose_name="ordre")),
            ],
            options={"verbose_name": "matériel de location", "verbose_name_plural": "matériels de location", "ordering": ["position", "name"]},
        ),
        migrations.CreateModel(
            name="RentalRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("reference", models.CharField(editable=False, max_length=20, unique=True, verbose_name="référence")),
                ("customer_name", models.CharField(max_length=120, verbose_name="nom")),
                ("phone", models.CharField(max_length=20, verbose_name="téléphone")),
                ("business_name", models.CharField(blank=True, max_length=150, verbose_name="établissement")),
                ("address", models.CharField(blank=True, max_length=255, verbose_name="adresse / repère")),
                ("start_date", models.DateField(default=django.utils.timezone.localdate, verbose_name="début souhaité")),
                ("status", models.CharField(choices=[("requested", "Demande reçue"), ("approved", "Validée — à remettre"), ("active", "En cours (matériel remis)"), ("returned", "Clôturée (matériel rendu)"), ("cancelled", "Annulée")], default="requested", max_length=12, verbose_name="statut")),
                ("deposit_paid", models.BooleanField(default=False, verbose_name="caution encaissée")),
                ("deposit_refunded", models.BooleanField(default=False, verbose_name="caution rendue")),
                ("note", models.TextField(blank=True, verbose_name="message du client")),
                ("staff_note", models.TextField(blank=True, verbose_name="note interne")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="reçue le")),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("customer", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="rentals", to="shop.customer", verbose_name="client")),
                ("equipment", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="requests", to="shop.rentalequipment", verbose_name="matériel")),
                ("zone", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="shop.zone", verbose_name="zone")),
            ],
            options={"verbose_name": "demande de location", "verbose_name_plural": "demandes de location", "ordering": ["-created_at"]},
        ),
    ]
