from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0005_order_reservation"),
    ]

    operations = [
        migrations.CreateModel(
            name="PromoVideo",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=150, verbose_name="titre")),
                ("youtube_url", models.URLField(blank=True, help_text="Collez le lien de la vidéo (YouTube, Vimeo). Laissez vide si vous envoyez un fichier.", verbose_name="lien YouTube / Vimeo")),
                ("video", models.FileField(blank=True, help_text="Pour une courte vidéo hébergée ici (mp4). Préférez un lien YouTube pour les grosses vidéos.", upload_to="promos/", verbose_name="fichier vidéo")),
                ("poster", models.ImageField(blank=True, upload_to="promos/", verbose_name="image d'aperçu")),
                ("is_active", models.BooleanField(default=True, verbose_name="affichée")),
                ("position", models.PositiveIntegerField(default=0, verbose_name="ordre")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"verbose_name": "vidéo publicitaire", "verbose_name_plural": "vidéos publicitaires", "ordering": ["position", "-created_at"]},
        ),
    ]
