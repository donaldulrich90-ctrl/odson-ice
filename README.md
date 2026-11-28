# ODSON ICE — Plateforme de vente de glaçons

Boutique en ligne + back-office pour **ODSON ICE** (« Glaçon pur, fraîcheur sûre »).
Django 5, SQLite (ou PostgreSQL), déployable sur Coolify avec le `Dockerfile` fourni.

## Ce que fait la plateforme

**Côté clients** (`/`)
- Catalogue des formats (paquet 2 kg, sacs 5/10/25/50 kg) avec ajout au panier et quantités.
- Commande sans compte : nom, téléphone, quartier, repère, date + créneau de livraison.
- **Livraison au kilomètre** depuis le siège (200 FCFA/km selon la zone), **offerte dès 50 kg** commandés —
  calculée en direct dans le récapitulatif selon le poids du panier.
- **Créneaux horaires** affichés selon l'heure : commander avant 10h30 → livré avant midi ;
  avant 17h30 → livré avant 19h30.
- Paiement : **espèces à la livraison**, **Orange Money**, **Moov Money** (le client voit le numéro
  marchand et saisit la référence SMS de son transfert ; l'équipe la vérifie puis valide).
- Page de confirmation avec suivi d'avancement, bouton WhatsApp et facture imprimable.
- Suivi de commande par référence + téléphone (`/suivi/`).
- **Localisation du siège** (adresse + bouton « Itinéraire » Google Maps, carte optionnelle).
- **Bannière promo automatique** qui disparaît après la date de fin (`ODSON_PROMO_END`).

**Location de matériel** (`/location/`) — congélateurs et glacières
- Congélateur 170 L (~50 kg de glaçons) : **7 500 FCFA/mois**, caution **50 000 FCFA**,
  éligibilité **200 kg/semaine minimum**.
- Glacière : **7 500 FCFA/jour**, caution **10 000 FCFA**.
- Demande en ligne sans engagement, confirmation avec référence `LOC…`, cautions remboursables au retour.

**Comptes professionnels** (`/pro/inscription/`) — maquis, bars, restaurants, événementiel
- Inscription avec le numéro de téléphone comme identifiant, validation par l'équipe.
- Tarifs de gros appliqués automatiquement une fois validé.
- **Paiement à crédit** dans la limite d'un plafond fixé par ODSON ICE, avec suivi du « reste à payer ».
- Espace pro : historique et factures.

**Back-office** (`/gestion/`, réservé au personnel)
- Tableau de bord : commandes et ventes du jour, encaissements, à confirmer, à livrer,
  paiements Mobile Money à vérifier, crédits impayés, ventes sur 7 jours, top produits, stock bas.
- Commandes : filtres, actions rapides (Confirmer → En livraison → Livrée, Payée), assignation des livreurs,
  message WhatsApp au client.
- Feuille de route imprimable par livreur, avec montant à encaisser.
- Stock : entrées de production, pertes (fonte, casse), ajustements ; déduction automatique
  à la confirmation d'une commande et remise en stock en cas d'annulation.
- Validation des comptes pros et réglage de leur plafond de crédit.
- **Locations** (`/gestion/locations/`) : suivi des demandes (reçue → validée → en cours → clôturée),
  encaissement et restitution des cautions.
- Administration Django complète (`/admin/`) pour produits, prix, poids, zones, distances,
  matériel de location, livreurs, clients.

## Démarrage en local

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/Mac : source .venv/bin/activate)
pip install -r requirements.txt
set DJANGO_DEBUG=True            # Linux/Mac : export DJANGO_DEBUG=True
python manage.py migrate
python manage.py seed_odson      # produits et zones d'EXEMPLE
python manage.py createsuperuser
python manage.py test shop
python manage.py runserver
```

Puis : boutique sur http://127.0.0.1:8000, back-office sur http://127.0.0.1:8000/gestion/.

> ℹ️ `seed_odson` crée le **catalogue réel** (200 FCFA/kg : paquet 2 kg à 400 FCFA, sacs 5/10/25/50 kg),
> le **matériel de location** (congélateur 170 L, glacière) et les **zones**.
> Les **distances des zones** sont estimées : ajustez-les dans `/admin/` → *Zones* une fois les
> vraies distances connues depuis le siège ; le tarif de livraison suit automatiquement (200 FCFA/km).

## Déploiement sur Coolify

1. Pousser le dossier sur un dépôt GitHub et créer une ressource **Dockerfile** dans Coolify.
2. Port exposé : **8000**.
3. Ajouter un **volume persistant** monté sur `/app/data` (base SQLite + photos produits).
4. Renseigner les variables d'environnement à partir de `.env.example`, au minimum :
   `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`,
   `ODSON_ORANGE_MONEY`, `ODSON_MOOV_MONEY`. Pour la localisation et la promo :
   `ODSON_MAPS_URL`, `ODSON_HQ_LAT`/`ODSON_HQ_LNG` (carte), `ODSON_PROMO_END`,
   `ODSON_FREE_DELIVERY_KG`, `ODSON_DELIVERY_RATE_PER_KM`.
5. Après le premier déploiement, dans le terminal Coolify :
   ```bash
   python manage.py createsuperuser
   python manage.py seed_odson
   ```

Les migrations sont appliquées automatiquement à chaque démarrage (`entrypoint.sh`).
Pour PostgreSQL, définir `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`.

## Ajouter un membre de l'équipe

Dans `/admin/` → Utilisateurs → Ajouter, puis cocher **Statut équipe**. Il pourra se connecter
sur `/connexion/` avec son identifiant et accédera à `/gestion/`.

## Structure

```
config/            paramètres, URLs
shop/models.py     Zone, Product, Customer, Driver, Order, OrderItem, StockMovement,
                   RentalEquipment, RentalRequest
shop/views.py      boutique, panier, commande, suivi, location, comptes pros
shop/backoffice.py tableau de bord, commandes, livraisons, stock, locations, pros
shop/tests.py      tests (python manage.py test shop)
templates/         pages (shop/, gestion/, registration/)
static/            CSS, logo et visuels
```

## Pistes suivantes

- Renseigner les **coordonnées GPS exactes** du siège (`ODSON_HQ_LAT`/`ODSON_HQ_LNG`) pour afficher la carte,
  et les **vraies distances** des zones dans `/admin/`.
- Calcul automatique de la distance (et donc du tarif) via l'adresse du client (API de cartographie).
- Paiement Mobile Money automatique via un agrégateur (CinetPay, PayDunya, Ligdicash…) avec webhook.
- Notification SMS ou WhatsApp Business automatique à chaque nouvelle commande ou demande de location.
- Facturation récurrente des locations au mois et rappels de fin de période.
- Abonnements pros (livraison quotidienne récurrente).
