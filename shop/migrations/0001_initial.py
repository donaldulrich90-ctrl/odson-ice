import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Driver",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, verbose_name="nom")),
                ("phone", models.CharField(blank=True, max_length=20, verbose_name="téléphone")),
                ("is_active", models.BooleanField(default=True, verbose_name="actif")),
            ],
            options={"verbose_name": "livreur", "verbose_name_plural": "livreurs", "ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="Product",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, verbose_name="nom")),
                ("slug", models.SlugField(unique=True)),
                ("unit_label", models.CharField(help_text="ex. « sac de 5 kg »", max_length=80, verbose_name="conditionnement")),
                ("description", models.TextField(blank=True, verbose_name="description")),
                ("price", models.PositiveIntegerField(verbose_name="prix public (FCFA)")),
                ("pro_price", models.PositiveIntegerField(blank=True, help_text="Prix de gros pour les comptes pros validés. Vide = prix public.", null=True, verbose_name="prix pro (FCFA)")),
                ("stock", models.IntegerField(default=0, verbose_name="stock disponible")),
                ("image", models.ImageField(blank=True, upload_to="produits/", verbose_name="photo")),
                ("static_image", models.CharField(blank=True, help_text="Chemin d'une image du dossier static (utilisée si aucune photo n'est envoyée).", max_length=120, verbose_name="image par défaut")),
                ("is_active", models.BooleanField(default=True, verbose_name="en vente")),
                ("is_example", models.BooleanField(default=False, help_text="Coché pour les produits d'exemple créés à l'installation.", verbose_name="exemple à remplacer")),
                ("position", models.PositiveIntegerField(default=0, verbose_name="ordre")),
            ],
            options={"verbose_name": "produit", "verbose_name_plural": "produits", "ordering": ["position", "name"]},
        ),
        migrations.CreateModel(
            name="Zone",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100, unique=True, verbose_name="quartier / zone")),
                ("delivery_fee", models.PositiveIntegerField(default=0, verbose_name="frais de livraison (FCFA)")),
                ("is_active", models.BooleanField(default=True, verbose_name="active")),
                ("position", models.PositiveIntegerField(default=0, verbose_name="ordre")),
            ],
            options={"verbose_name": "zone de livraison", "verbose_name_plural": "zones de livraison", "ordering": ["position", "name"]},
        ),
        migrations.CreateModel(
            name="Customer",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, verbose_name="nom")),
                ("phone", models.CharField(max_length=20, unique=True, verbose_name="téléphone")),
                ("kind", models.CharField(choices=[("particulier", "Particulier"), ("pro", "Professionnel")], default="particulier", max_length=12, verbose_name="type")),
                ("business_name", models.CharField(blank=True, help_text="maquis, restaurant, boutique…", max_length=150, verbose_name="établissement")),
                ("address", models.CharField(blank=True, max_length=255, verbose_name="adresse / repère")),
                ("pro_status", models.CharField(choices=[("none", "—"), ("pending", "En attente de validation"), ("approved", "Validé"), ("rejected", "Refusé")], default="none", max_length=10, verbose_name="statut pro")),
                ("credit_limit", models.PositiveIntegerField(default=0, help_text="0 = pas de commande à crédit autorisée.", verbose_name="plafond de crédit (FCFA)")),
                ("notes", models.TextField(blank=True, verbose_name="notes internes")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="créé le")),
                ("user", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="customer", to=settings.AUTH_USER_MODEL)),
                ("zone", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="shop.zone", verbose_name="zone")),
            ],
            options={"verbose_name": "client", "verbose_name_plural": "clients", "ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="Order",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("reference", models.CharField(editable=False, max_length=20, unique=True, verbose_name="référence")),
                ("customer_name", models.CharField(max_length=120, verbose_name="nom")),
                ("phone", models.CharField(max_length=20, verbose_name="téléphone")),
                ("address", models.CharField(max_length=255, verbose_name="adresse / repère")),
                ("delivery_date", models.DateField(default=django.utils.timezone.localdate, verbose_name="date de livraison")),
                ("delivery_slot", models.CharField(choices=[("matin", "Matin (7h – 12h)"), ("apres-midi", "Après-midi (12h – 17h)"), ("soir", "Soir (17h – 21h)"), ("urgent", "Dès que possible")], default="urgent", max_length=12, verbose_name="créneau")),
                ("payment_method", models.CharField(choices=[("cash", "Espèces à la livraison"), ("orange", "Orange Money"), ("moov", "Moov Money"), ("credit", "Crédit (compte pro)")], default="cash", max_length=10, verbose_name="paiement")),
                ("payment_status", models.CharField(choices=[("pending", "Non payée"), ("to_check", "Référence reçue — à vérifier"), ("paid", "Payée")], default="pending", max_length=10, verbose_name="état du paiement")),
                ("momo_reference", models.CharField(blank=True, max_length=60, verbose_name="référence Mobile Money")),
                ("status", models.CharField(choices=[("new", "Nouvelle"), ("confirmed", "Confirmée"), ("delivering", "En livraison"), ("delivered", "Livrée"), ("cancelled", "Annulée")], default="new", max_length=12, verbose_name="statut")),
                ("subtotal", models.PositiveIntegerField(default=0, verbose_name="sous-total")),
                ("delivery_fee", models.PositiveIntegerField(default=0, verbose_name="livraison")),
                ("total", models.PositiveIntegerField(default=0, verbose_name="total")),
                ("note", models.TextField(blank=True, verbose_name="note du client")),
                ("staff_note", models.TextField(blank=True, verbose_name="note interne")),
                ("stock_deducted", models.BooleanField(default=False, editable=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="passée le")),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("delivered_at", models.DateTimeField(blank=True, null=True, verbose_name="livrée le")),
                ("paid_at", models.DateTimeField(blank=True, null=True, verbose_name="payée le")),
                ("customer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="orders", to="shop.customer", verbose_name="client")),
                ("driver", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="shop.driver", verbose_name="livreur")),
                ("zone", models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="shop.zone", verbose_name="zone")),
            ],
            options={"verbose_name": "commande", "verbose_name_plural": "commandes", "ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="OrderItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("product_name", models.CharField(max_length=200, verbose_name="désignation")),
                ("unit_price", models.PositiveIntegerField(verbose_name="prix unitaire")),
                ("quantity", models.PositiveIntegerField(verbose_name="quantité")),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="items", to="shop.order")),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="shop.product", verbose_name="produit")),
            ],
            options={"verbose_name": "ligne de commande", "verbose_name_plural": "lignes de commande"},
        ),
        migrations.CreateModel(
            name="StockMovement",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(choices=[("production", "Production"), ("sale", "Vente"), ("return", "Retour / annulation"), ("loss", "Perte (fonte, casse)"), ("adjustment", "Ajustement d'inventaire")], max_length=12, verbose_name="type")),
                ("quantity", models.IntegerField(help_text="Positif = entrée, négatif = sortie", verbose_name="quantité")),
                ("note", models.CharField(blank=True, max_length=255, verbose_name="note")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="date")),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ("order", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="shop.order")),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="movements", to="shop.product", verbose_name="produit")),
            ],
            options={"verbose_name": "mouvement de stock", "verbose_name_plural": "mouvements de stock", "ordering": ["-created_at"]},
        ),
    ]
