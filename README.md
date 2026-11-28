# ODSON ICE — Plateforme de vente de glaçons

Boutique en ligne + back-office pour **ODSON ICE** (« Glaçon pur, fraîcheur sûre »).
Django 5, SQLite (ou PostgreSQL), déployable sur Coolify avec le `Dockerfile` fourni.

## Ce que fait la plateforme

**Côté clients** (`/`)
- Catalogue des formats (paquet 2 kg, sacs 5/10/25/50 kg) avec ajout au panier et quantités.
- **Disponibilité affichée** sur chaque produit (quantité en stock, ou « Sur réservation »).
- Commande **validée directement sur la plateforme**, sans compte et sans passer par WhatsApp :
  nom, téléphone, quartier, repère, date + créneau de livraison.
- **Réservation** : si la quantité demandée dépasse le stock, la commande est enregistrée en
  réservation (sur production) ; le client valide quand même et suit l'avancement par référence.
  Côté équipe, une réservation se **confirme en un clic** (bouton « Confirmer la réservation ») :
  elle passe en « Confirmée », le stock à produire est décompté et le client est prévenu par WhatsApp
  (si l'API est configurée).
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
- **Application installable (PWA)** : une invitation à installer apparaît dès l'ouverture
  (bouton « Installer » + instructions iPhone), et l'app s'ouvre en plein écran avec son icône.
- **Vidéos publicitaires** sur l'accueil (gérées depuis le back-office).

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
- **Produits & prix** (`/gestion/produits/`) : créer un produit, saisir les prix
  (vente, gros, **prix de revient**) et **charger une vraie photo** du produit, sans passer par l'administration ;
  mise à jour groupée des prix en un clic.
- **Vidéos publicitaires** (`/gestion/videos/`) : ajouter un spot (lien YouTube/Vimeo ou fichier) ;
  les vidéos actives s'affichent sur la page d'accueil (section « En vidéo »).
- **Clients & revendeurs** (`/gestion/pros/`) : **créer directement** un compte pro ou **revendeur**
  (validé immédiatement, tarifs de gros), en plus de valider les demandes d'inscription.
- **Comptabilité & rentabilité** (`/gestion/comptabilite/`) : compte de résultat par **jour / semaine / mois**,
  chiffre d'affaires (ventes + livraisons + **revenus de location**), coût des glaçons vendus, marge brute,
  **toutes les charges**, **résultat net**, **rentabilité par sachet** (marge par unité et marge totale),
  graphique d'évolution, et **export Excel (.xlsx) et PDF** du rapport.
  Les loyers de location s'encaissent depuis **Gestion → Locations** (bouton « Encaisser ») et alimentent
  automatiquement le chiffre d'affaires (la caution, remboursable, n'est pas comptée comme revenu).
- **Charges** (`/gestion/charges/`) : saisie de tout ce qui « charge » — eau, électricité, emballage,
  salaires, carburant, loyer, maintenance, amortissement…
- **Locations** (`/gestion/locations/`) : suivi des demandes (reçue → validée → en cours → clôturée),
  encaissement et restitution des cautions.
- Administration Django complète (`/admin/`) pour produits, prix, prix de revient, poids, zones, distances,
  charges, matériel de location, livreurs, clients.

Tout le site (boutique et back-office) est **responsive** : commande et suivi depuis un téléphone,
gestion depuis un téléphone ou un ordinateur.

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

## Comptes : admin, équipe, revendeurs

- **Compte admin (patron).** Créé avec `python manage.py createsuperuser`. C'est le compte qui peut
  tout faire : saisir les prix et le prix de revient, suivre la comptabilité, créer des comptes, et
  accéder à l'administration Django (`/admin/`). Il se connecte sur `/connexion/` et arrive sur `/gestion/`.
- **Membres de l'équipe (gérants).** Le patron les crée depuis **Gestion → Équipe** (`/gestion/equipe/`,
  réservé à l'admin) : un formulaire nom + identifiant + mot de passe, et on peut activer/désactiver un
  compte. Les gérants se connectent sur `/connexion/` et accèdent au back-office `/gestion/`
  (commandes, stock, livraisons, comptabilité…). La case « Administrateur » donne l'accès total.
- **Clients, pros et revendeurs.** Le patron crée un compte pro ou **revendeur** directement depuis
  **Gestion → Clients & revendeurs** (validé tout de suite, tarifs de gros, plafond de crédit). Le client
  se connecte alors sur `/connexion/` avec son **numéro de téléphone** et le mot de passe fourni.

## Suivre la rentabilité

Renseignez le **prix de revient** de chaque sachet dans **Gestion → Produits & prix**, saisissez vos
**charges** dans **Gestion → Charges**, puis ouvrez **Gestion → Comptabilité** : vous obtenez le chiffre
d'affaires, la marge brute, le total des charges et le **résultat net** par jour, par semaine ou par mois,
ainsi que la **marge par sachet**. Sans prix de revient saisi, la marge est surévaluée (un avertissement
le rappelle).

## Notifications WhatsApp

Deux niveaux, indépendants :

1. **Sans aucune configuration** — sur la page de confirmation, le client a un bouton
   **« Envoyer ma commande sur WhatsApp »** qui ouvre une discussion pré-remplie avec tous les
   détails (référence, articles, total, adresse) vers le numéro de l'entreprise. Idem pour les locations.
2. **Envoi automatique côté serveur** (optionnel) — dès que vous renseignez `ODSON_WA_TOKEN` et
   `ODSON_WA_PHONE_ID` (API WhatsApp Business / Meta Cloud API), l'entreprise reçoit un message
   automatique à **chaque nouvelle commande et demande de location** (et, si `ODSON_NOTIFY_CUSTOMER=True`,
   une confirmation est envoyée au client). Tant que ces variables sont vides, rien n'est envoyé côté
   serveur et **aucune commande n'est jamais bloquée** par une notification.

Pour obtenir les identifiants : créez une application sur *developers.facebook.com* → produit
*WhatsApp*, récupérez le **token** et l'**identifiant du numéro** (`phone number ID`), puis renseignez-les
dans les variables d'environnement.

## Structure

```
config/            paramètres, URLs
shop/models.py     Zone, Product, Customer, Driver, Order, OrderItem, StockMovement,
                   RentalEquipment, RentalRequest, Expense
shop/views.py      boutique, panier, commande, suivi, location, comptes pros
shop/backoffice.py tableau de bord, commandes, livraisons, stock, produits & prix,
                   locations, pros/revendeurs, comptabilité, charges, exports PDF/Excel
shop/notifications.py  notifications WhatsApp (API Cloud optionnelle, non bloquante)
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
- Rappels automatiques d'échéance des loyers de location (mois en cours).
- Abonnements pros (livraison quotidienne récurrente).
