"""Initialise le catalogue, les zones et le matériel de location d'ODSON ICE.

Les prix des glaçons correspondent à la grille officielle en promotion
(200 FCFA/kg). Les **distances des zones** sont des estimations : ajustez-les
dans /admin/ une fois les vraies distances connues depuis le siège (Cité Azimo).
"""
from django.core.management.base import BaseCommand

from shop.models import Product, RentalEquipment, Zone

# slug, nom, conditionnement, poids kg, prix (FCFA) ≈ 200 FCFA/kg, image, description
PRODUCTS = [
    ("glacons-2kg", "Glaçons cubes", "paquet de 2 kg", 2, 400, "img/glacons.jpg",
     "Le format du quotidien : eau filtrée et traitée aux UV. 400 FCFA le paquet."),
    ("glacons-5kg", "Glaçons cubes", "sac de 5 kg", 5, 1000, "img/sacs.jpg",
     "Pour la maison, les fêtes et les petites réceptions."),
    ("glacons-10kg", "Glaçons cubes", "sac de 10 kg", 10, 2000, "img/sacs.jpg",
     "Pour maquis, buvettes et restaurants."),
    ("glacons-25kg", "Glaçons cubes", "sac de 25 kg", 25, 5000, "img/sacs.jpg",
     "Grand format pour événements et professionnels."),
    ("glacons-50kg", "Glaçons cubes", "lot de 50 kg", 50, 10000, "img/sacs.jpg",
     "Dès 50 kg, la livraison est offerte ! Idéal pour les gros volumes."),
]

# nom, distance estimée (km depuis le siège). Le tarif de livraison est calculé
# automatiquement (distance × 200 FCFA, arrondi à 50 FCFA).
ZONES = [
    ("Centre-ville", 4), ("Ouaga 2000", 9), ("Zogona", 5), ("Gounghin", 6),
    ("Pissy", 8), ("Tampouy", 7), ("Patte d'Oie", 7), ("Autre quartier (à confirmer)", 0),
]

RENTALS = [
    {
        "slug": "congelateur-170l", "kind": RentalEquipment.KIND_FREEZER,
        "name": "Congélateur 170 L", "capacity_label": "170 L · jusqu'à 50 kg de glaçons",
        "rental_price": 7500, "rental_period": RentalEquipment.PERIOD_MONTH,
        "deposit": 50000, "min_weekly_kg": 200, "stock": 5, "static_image": "img/glaciere.jpg",
        "deposit_terms": "rendue lorsque nous récupérons le matériel en bon état de réutilisation",
        "description": "Gardez un stock permanent de glaçons dans votre établissement, "
                       "sans acheter de congélateur. Location au mois.",
    },
    {
        "slug": "glaciere", "kind": RentalEquipment.KIND_COOLER,
        "name": "Glacière", "capacity_label": "Transport et conservation ponctuelle",
        "rental_price": 7500, "rental_period": RentalEquipment.PERIOD_DAY,
        "deposit": 10000, "min_weekly_kg": 0, "stock": 10, "static_image": "img/glaciere.jpg",
        "deposit_terms": "rendue lorsque nous récupérons le matériel dans l'état initial de dépôt",
        "description": "Pour un événement ou une journée : gardez vos boissons et "
                       "vos glaçons au frais. Location à la journée.",
    },
]


def _fee_from_km(km):
    return int(round(km * 200 / 50.0)) * 50


class Command(BaseCommand):
    help = "Crée le catalogue, les zones et le matériel de location (sans écraser l'existant)."

    def handle(self, *args, **options):
        for i, (slug, name, unit, weight, price, img, desc) in enumerate(PRODUCTS):
            _, created = Product.objects.get_or_create(slug=slug, defaults={
                "name": name, "unit_label": unit, "weight_kg": weight, "price": price,
                "static_image": img, "description": desc, "is_example": False,
                "position": i, "stock": 0,
            })
            self.stdout.write(("+ " if created else "= ") + f"{name} {unit} — {price} FCFA")

        for i, (name, km) in enumerate(ZONES):
            Zone.objects.get_or_create(name=name, defaults={
                "distance_km": km, "delivery_fee": _fee_from_km(km), "position": i,
            })

        for i, data in enumerate(RENTALS):
            _, created = RentalEquipment.objects.get_or_create(
                slug=data["slug"], defaults={**data, "position": i, "is_active": True})
            self.stdout.write(("+ " if created else "= ") + f"Location : {data['name']}")

        self.stdout.write(self.style.SUCCESS(
            "Catalogue (200 FCFA/kg), zones et matériel de location créés."))
        self.stdout.write(self.style.WARNING(
            "Les DISTANCES des zones sont estimées : ajustez-les dans /admin/ (Zones), "
            "le tarif de livraison suivra (200 FCFA/km, offerte dès 50 kg)."))
