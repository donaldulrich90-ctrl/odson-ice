import random
import re
import string

from django.conf import settings
from django.db import models, transaction
from django.db.models import F, Sum
from django.utils import timezone


def normalize_phone(raw):
    """Ramène un numéro burkinabè à 8 chiffres (supprime +226 / 00226 / espaces)."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("00226"):
        digits = digits[5:]
    elif digits.startswith("226") and len(digits) == 11:
        digits = digits[3:]
    return digits


class Zone(models.Model):
    name = models.CharField("quartier / zone", max_length=100, unique=True)
    distance_km = models.DecimalField(
        "distance depuis le siège (km)", max_digits=5, decimal_places=1, default=0,
        help_text="Base du tarif de livraison (200 FCFA/km). 0 = à confirmer par téléphone.",
    )
    delivery_fee = models.PositiveIntegerField(
        "frais de livraison (FCFA)", default=0,
        help_text="Montant facturé sous le seuil de gratuité. Laissez « Suggérer depuis la distance » le calculer.",
    )
    is_active = models.BooleanField("active", default=True)
    position = models.PositiveIntegerField("ordre", default=0)

    class Meta:
        ordering = ["position", "name"]
        verbose_name = "zone de livraison"
        verbose_name_plural = "zones de livraison"

    def __str__(self):
        return self.name

    @property
    def suggested_fee(self):
        """Tarif conseillé = distance × tarif au km (arrondi à 50 FCFA)."""
        rate = settings.ODSON["DELIVERY_RATE_PER_KM"]
        raw = float(self.distance_km) * rate
        return int(round(raw / 50.0)) * 50

    def fee_for(self, weight_kg):
        """Frais réels : gratuit dès le seuil (ex. 50 kg), sinon le tarif de la zone."""
        if weight_kg and weight_kg >= settings.ODSON["FREE_DELIVERY_KG"]:
            return 0
        return self.delivery_fee


class Product(models.Model):
    name = models.CharField("nom", max_length=120)
    slug = models.SlugField(unique=True)
    unit_label = models.CharField("conditionnement", max_length=80, help_text="ex. « sac de 5 kg »")
    description = models.TextField("description", blank=True)
    price = models.PositiveIntegerField("prix public (FCFA)")
    pro_price = models.PositiveIntegerField(
        "prix gros (FCFA)", null=True, blank=True,
        help_text="Prix de gros pour les comptes pros et revendeurs validés. Vide = prix public.",
    )
    cost_price = models.PositiveIntegerField(
        "prix de revient (FCFA)", default=0,
        help_text="Coût de production d'une unité (eau, emballage, énergie…). Sert au calcul de la marge.",
    )
    stock = models.IntegerField("stock disponible", default=0)
    weight_kg = models.DecimalField(
        "poids (kg)", max_digits=6, decimal_places=2, default=0,
        help_text="Poids du conditionnement. Sert à offrir la livraison dès 50 kg commandés.",
    )
    image = models.ImageField("photo", upload_to="produits/", blank=True)
    static_image = models.CharField(
        "image par défaut", max_length=120, blank=True,
        help_text="Chemin d'une image du dossier static (utilisée si aucune photo n'est envoyée).",
    )
    is_active = models.BooleanField("en vente", default=True)
    is_example = models.BooleanField(
        "exemple à remplacer", default=False,
        help_text="Coché pour les produits d'exemple créés à l'installation.",
    )
    position = models.PositiveIntegerField("ordre", default=0)

    class Meta:
        ordering = ["position", "name"]
        verbose_name = "produit"
        verbose_name_plural = "produits"

    def __str__(self):
        return f"{self.name} ({self.unit_label})"

    def price_for(self, customer=None):
        if customer is not None and customer.is_approved_pro and self.pro_price:
            return self.pro_price
        return self.price

    @property
    def in_stock(self):
        return self.stock > 0

    @property
    def unit_margin(self):
        """Marge sur une unité au prix public = prix − prix de revient."""
        return self.price - self.cost_price

    @property
    def margin_rate(self):
        """Taux de marge en % du prix public (0 si le prix n'est pas défini)."""
        if not self.price:
            return 0
        return round(self.unit_margin * 100 / self.price)

    @property
    def availability_label(self):
        """Texte de disponibilité affiché au client."""
        if self.stock > 0:
            return f"{self.stock} disponibles"
        return "Sur réservation"


class Customer(models.Model):
    KIND_PARTICULIER = "particulier"
    KIND_PRO = "pro"
    KIND_REVENDEUR = "revendeur"
    KIND_CHOICES = [
        (KIND_PARTICULIER, "Particulier"),
        (KIND_PRO, "Professionnel"),
        (KIND_REVENDEUR, "Revendeur"),
    ]
    WHOLESALE_KINDS = {KIND_PRO, KIND_REVENDEUR}

    PRO_NONE = "none"
    PRO_PENDING = "pending"
    PRO_APPROVED = "approved"
    PRO_REJECTED = "rejected"
    PRO_STATUS_CHOICES = [
        (PRO_NONE, "—"),
        (PRO_PENDING, "En attente de validation"),
        (PRO_APPROVED, "Validé"),
        (PRO_REJECTED, "Refusé"),
    ]

    name = models.CharField("nom", max_length=120)
    phone = models.CharField("téléphone", max_length=20, unique=True)
    kind = models.CharField("type", max_length=12, choices=KIND_CHOICES, default=KIND_PARTICULIER)
    business_name = models.CharField("établissement", max_length=150, blank=True,
                                     help_text="maquis, restaurant, boutique…")
    zone = models.ForeignKey(Zone, verbose_name="zone", null=True, blank=True, on_delete=models.SET_NULL)
    address = models.CharField("adresse / repère", max_length=255, blank=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="customer")
    pro_status = models.CharField("statut pro", max_length=10, choices=PRO_STATUS_CHOICES, default=PRO_NONE)
    credit_limit = models.PositiveIntegerField(
        "plafond de crédit (FCFA)", default=0,
        help_text="0 = pas de commande à crédit autorisée.",
    )
    notes = models.TextField("notes internes", blank=True)
    created_at = models.DateTimeField("créé le", auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "client"
        verbose_name_plural = "clients"

    def __str__(self):
        label = self.business_name or self.name
        return f"{label} — {self.phone}"

    def save(self, *args, **kwargs):
        self.phone = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    @property
    def is_approved_pro(self):
        """Compte de gros validé (professionnel ou revendeur) : tarifs de gros appliqués."""
        return self.kind in self.WHOLESALE_KINDS and self.pro_status == self.PRO_APPROVED

    def outstanding_credit(self):
        """Montant des commandes à crédit non encore payées (hors annulées)."""
        total = (
            self.orders.filter(payment_method=Order.PAY_CREDIT, payment_status=Order.PAYMENT_PENDING)
            .exclude(status=Order.STATUS_CANCELLED)
            .aggregate(s=Sum("total"))["s"]
        )
        return total or 0

    def available_credit(self):
        return max(self.credit_limit - self.outstanding_credit(), 0)


class Driver(models.Model):
    name = models.CharField("nom", max_length=120)
    phone = models.CharField("téléphone", max_length=20, blank=True)
    is_active = models.BooleanField("actif", default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "livreur"
        verbose_name_plural = "livreurs"

    def __str__(self):
        return self.name


def _make_reference(prefix, model):
    """Référence lisible et unique : PREFIX + date + 4 caractères (sans O/I)."""
    stamp = timezone.localdate().strftime("%y%m%d")
    alphabet = string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789"
    while True:
        ref = f"{prefix}{stamp}-" + "".join(random.choices(alphabet, k=4))
        if not model.objects.filter(reference=ref).exists():
            return ref


def generate_reference():
    return _make_reference("OD", Order)


def generate_rental_reference():
    return _make_reference("LOC", RentalRequest)


class Order(models.Model):
    STATUS_NEW = "new"
    STATUS_CONFIRMED = "confirmed"
    STATUS_DELIVERING = "delivering"
    STATUS_DELIVERED = "delivered"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_NEW, "Nouvelle"),
        (STATUS_CONFIRMED, "Confirmée"),
        (STATUS_DELIVERING, "En livraison"),
        (STATUS_DELIVERED, "Livrée"),
        (STATUS_CANCELLED, "Annulée"),
    ]
    # Statuts pour lesquels la marchandise est considérée comme sortie du stock
    STOCK_STATUSES = {STATUS_CONFIRMED, STATUS_DELIVERING, STATUS_DELIVERED}

    PAY_CASH = "cash"
    PAY_ORANGE = "orange"
    PAY_MOOV = "moov"
    PAY_CREDIT = "credit"
    PAYMENT_METHOD_CHOICES = [
        (PAY_CASH, "Espèces à la livraison"),
        (PAY_ORANGE, "Orange Money"),
        (PAY_MOOV, "Moov Money"),
        (PAY_CREDIT, "Crédit (compte pro)"),
    ]
    MOBILE_MONEY = {PAY_ORANGE, PAY_MOOV}

    PAYMENT_PENDING = "pending"
    PAYMENT_TO_CHECK = "to_check"
    PAYMENT_PAID = "paid"
    PAYMENT_STATUS_CHOICES = [
        (PAYMENT_PENDING, "Non payée"),
        (PAYMENT_TO_CHECK, "Référence reçue — à vérifier"),
        (PAYMENT_PAID, "Payée"),
    ]

    SLOT_CHOICES = [
        ("midi", "Avant midi — commander avant 10h30"),
        ("soir", "Avant 19h30 — commander avant 17h30"),
        ("urgent", "Dès que possible"),
    ]

    reference = models.CharField("référence", max_length=20, unique=True, editable=False)
    customer = models.ForeignKey(Customer, verbose_name="client", on_delete=models.PROTECT, related_name="orders")
    customer_name = models.CharField("nom", max_length=120)
    phone = models.CharField("téléphone", max_length=20)
    zone = models.ForeignKey(Zone, verbose_name="zone", null=True, on_delete=models.PROTECT)
    address = models.CharField("adresse / repère", max_length=255)
    delivery_date = models.DateField("date de livraison", default=timezone.localdate)
    delivery_slot = models.CharField("créneau", max_length=12, choices=SLOT_CHOICES, default="midi")
    payment_method = models.CharField("paiement", max_length=10, choices=PAYMENT_METHOD_CHOICES, default=PAY_CASH)
    payment_status = models.CharField("état du paiement", max_length=10,
                                      choices=PAYMENT_STATUS_CHOICES, default=PAYMENT_PENDING)
    momo_reference = models.CharField("référence Mobile Money", max_length=60, blank=True)
    status = models.CharField("statut", max_length=12, choices=STATUS_CHOICES, default=STATUS_NEW)
    driver = models.ForeignKey(Driver, verbose_name="livreur", null=True, blank=True, on_delete=models.SET_NULL)
    subtotal = models.PositiveIntegerField("sous-total", default=0)
    delivery_fee = models.PositiveIntegerField("livraison", default=0)
    total = models.PositiveIntegerField("total", default=0)
    note = models.TextField("note du client", blank=True)
    staff_note = models.TextField("note interne", blank=True)
    is_reservation = models.BooleanField(
        "réservation", default=False,
        help_text="Commande dont une partie dépasse le stock disponible : à confirmer selon la production.",
    )
    stock_deducted = models.BooleanField(default=False, editable=False)
    created_at = models.DateTimeField("passée le", auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    delivered_at = models.DateTimeField("livrée le", null=True, blank=True)
    paid_at = models.DateTimeField("payée le", null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "commande"
        verbose_name_plural = "commandes"

    def __str__(self):
        return self.reference

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = generate_reference()
        self.phone = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    def recompute_totals(self):
        self.subtotal = sum(item.line_total for item in self.items.all())
        self.total = self.subtotal + self.delivery_fee

    @property
    def total_weight(self):
        """Poids total commandé (kg), pour savoir si la livraison est offerte."""
        return sum((item.product.weight_kg or 0) * item.quantity
                   for item in self.items.select_related("product"))

    @property
    def is_mobile_money(self):
        return self.payment_method in self.MOBILE_MONEY

    @property
    def is_open(self):
        return self.status not in {self.STATUS_DELIVERED, self.STATUS_CANCELLED}

    @property
    def momo_number(self):
        odson = settings.ODSON
        if self.payment_method == self.PAY_ORANGE:
            return odson["ORANGE_MONEY"]
        if self.payment_method == self.PAY_MOOV:
            return odson["MOOV_MONEY"]
        return ""

    def timeline(self):
        steps = [self.STATUS_NEW, self.STATUS_CONFIRMED, self.STATUS_DELIVERING, self.STATUS_DELIVERED]
        labels = dict(self.STATUS_CHOICES)
        current = steps.index(self.status) if self.status in steps else -1
        return [
            {"code": s, "label": labels[s], "done": i <= current, "current": i == current}
            for i, s in enumerate(steps)
        ]

    @transaction.atomic
    def set_status(self, new_status, user=None):
        """Change le statut et tient le stock à jour (sortie à la confirmation,
        retour en stock en cas d'annulation)."""
        if new_status not in dict(self.STATUS_CHOICES):
            raise ValueError(f"Statut inconnu : {new_status}")
        if new_status in self.STOCK_STATUSES and not self.stock_deducted:
            for item in self.items.select_related("product"):
                Product.objects.filter(pk=item.product_id).update(stock=F("stock") - item.quantity)
                StockMovement.objects.create(
                    product=item.product, kind=StockMovement.KIND_SALE, quantity=-item.quantity,
                    order=self, created_by=user, note=f"Commande {self.reference}",
                )
            self.stock_deducted = True
        elif new_status in {self.STATUS_CANCELLED, self.STATUS_NEW} and self.stock_deducted:
            for item in self.items.select_related("product"):
                Product.objects.filter(pk=item.product_id).update(stock=F("stock") + item.quantity)
                StockMovement.objects.create(
                    product=item.product, kind=StockMovement.KIND_RETURN, quantity=item.quantity,
                    order=self, created_by=user, note=f"Annulation {self.reference}",
                )
            self.stock_deducted = False
        if new_status == self.STATUS_DELIVERED and not self.delivered_at:
            self.delivered_at = timezone.now()
            # Paiement en espèces : encaissé à la livraison
            if self.payment_method == self.PAY_CASH and self.payment_status != self.PAYMENT_PAID:
                self.mark_paid(save=False)
        self.status = new_status
        self.save()

    def mark_paid(self, save=True):
        self.payment_status = self.PAYMENT_PAID
        self.paid_at = timezone.now()
        if save:
            self.save(update_fields=["payment_status", "paid_at", "updated_at"])

    def whatsapp_message(self):
        """Message pré-rempli pour envoyer la commande à l'entreprise en un tap."""
        lines = [f"Bonjour ODSON ICE, ma commande {self.reference} :"]
        for it in self.items.all():
            lines.append(f"- {it.quantity} x {it.product_name}")
        lines.append(f"Total : {self.total} FCFA ({self.get_payment_method_display()})")
        lines.append(f"Livraison : {self.address} ({self.zone})")
        lines.append(f"Tel : {self.phone}")
        return "\n".join(lines)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, verbose_name="produit", on_delete=models.PROTECT)
    product_name = models.CharField("désignation", max_length=200)
    unit_price = models.PositiveIntegerField("prix unitaire")
    quantity = models.PositiveIntegerField("quantité")

    class Meta:
        verbose_name = "ligne de commande"
        verbose_name_plural = "lignes de commande"

    def __str__(self):
        return f"{self.quantity} × {self.product_name}"

    @property
    def line_total(self):
        return self.unit_price * self.quantity


class StockMovement(models.Model):
    KIND_PRODUCTION = "production"
    KIND_SALE = "sale"
    KIND_RETURN = "return"
    KIND_LOSS = "loss"
    KIND_ADJUSTMENT = "adjustment"
    KIND_CHOICES = [
        (KIND_PRODUCTION, "Production"),
        (KIND_SALE, "Vente"),
        (KIND_RETURN, "Retour / annulation"),
        (KIND_LOSS, "Perte (fonte, casse)"),
        (KIND_ADJUSTMENT, "Ajustement d'inventaire"),
    ]

    product = models.ForeignKey(Product, verbose_name="produit", on_delete=models.CASCADE, related_name="movements")
    kind = models.CharField("type", max_length=12, choices=KIND_CHOICES)
    quantity = models.IntegerField("quantité", help_text="Positif = entrée, négatif = sortie")
    order = models.ForeignKey(Order, null=True, blank=True, on_delete=models.SET_NULL)
    note = models.CharField("note", max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField("date", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "mouvement de stock"
        verbose_name_plural = "mouvements de stock"

    def __str__(self):
        sign = "+" if self.quantity > 0 else ""
        return f"{self.get_kind_display()} {sign}{self.quantity} {self.product.name}"

    @classmethod
    @transaction.atomic
    def record(cls, product, kind, quantity, user=None, note=""):
        """Enregistre une entrée/sortie manuelle et met à jour le stock."""
        if kind == cls.KIND_LOSS:
            quantity = -abs(quantity)
        elif kind == cls.KIND_PRODUCTION:
            quantity = abs(quantity)
        Product.objects.filter(pk=product.pk).update(stock=F("stock") + quantity)
        return cls.objects.create(product=product, kind=kind, quantity=quantity, created_by=user, note=note)


class RentalEquipment(models.Model):
    """Matériel proposé à la location : congélateurs et glacières."""
    KIND_FREEZER = "freezer"
    KIND_COOLER = "cooler"
    KIND_CHOICES = [(KIND_FREEZER, "Congélateur"), (KIND_COOLER, "Glacière")]

    PERIOD_MONTH = "month"
    PERIOD_DAY = "day"
    PERIOD_CHOICES = [(PERIOD_MONTH, "par mois"), (PERIOD_DAY, "par jour")]
    PERIOD_WORD = {PERIOD_MONTH: "mois", PERIOD_DAY: "jour"}

    kind = models.CharField("type de matériel", max_length=10, choices=KIND_CHOICES)
    name = models.CharField("désignation", max_length=120)
    slug = models.SlugField(unique=True)
    capacity_label = models.CharField("capacité", max_length=120,
                                      help_text="ex. « 170 L · ~50 kg de glaçons »")
    description = models.TextField("description", blank=True)
    rental_price = models.PositiveIntegerField("tarif de location (FCFA)")
    rental_period = models.CharField("période", max_length=6, choices=PERIOD_CHOICES, default=PERIOD_MONTH)
    deposit = models.PositiveIntegerField("caution (FCFA)")
    min_weekly_kg = models.PositiveIntegerField(
        "achat minimum (kg/semaine)", default=0,
        help_text="Condition d'éligibilité. 0 = aucune condition.",
    )
    deposit_terms = models.CharField(
        "conditions de restitution de la caution", max_length=255, blank=True,
        help_text="ex. « rendue lorsque le matériel revient en bon état ».",
    )
    stock = models.PositiveIntegerField("unités disponibles", default=0)
    image = models.ImageField("photo", upload_to="location/", blank=True)
    static_image = models.CharField("image par défaut", max_length=120, blank=True)
    is_active = models.BooleanField("proposé à la location", default=True)
    position = models.PositiveIntegerField("ordre", default=0)

    class Meta:
        ordering = ["position", "name"]
        verbose_name = "matériel de location"
        verbose_name_plural = "matériels de location"

    def __str__(self):
        return self.name

    @property
    def period_word(self):
        return self.PERIOD_WORD.get(self.rental_period, "")

    @property
    def available(self):
        return self.is_active and self.stock > 0


class RentalRequest(models.Model):
    """Demande de location passée par un client, suivie par l'équipe."""
    STATUS_REQUESTED = "requested"
    STATUS_APPROVED = "approved"
    STATUS_ACTIVE = "active"
    STATUS_RETURNED = "returned"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_REQUESTED, "Demande reçue"),
        (STATUS_APPROVED, "Validée — à remettre"),
        (STATUS_ACTIVE, "En cours (matériel remis)"),
        (STATUS_RETURNED, "Clôturée (matériel rendu)"),
        (STATUS_CANCELLED, "Annulée"),
    ]
    OPEN_STATUSES = {STATUS_REQUESTED, STATUS_APPROVED, STATUS_ACTIVE}

    reference = models.CharField("référence", max_length=20, unique=True, editable=False)
    equipment = models.ForeignKey(RentalEquipment, verbose_name="matériel",
                                  on_delete=models.PROTECT, related_name="requests")
    customer = models.ForeignKey(Customer, verbose_name="client", null=True, blank=True,
                                 on_delete=models.SET_NULL, related_name="rentals")
    customer_name = models.CharField("nom", max_length=120)
    phone = models.CharField("téléphone", max_length=20)
    business_name = models.CharField("établissement", max_length=150, blank=True)
    zone = models.ForeignKey(Zone, verbose_name="zone", null=True, blank=True, on_delete=models.SET_NULL)
    address = models.CharField("adresse / repère", max_length=255, blank=True)
    start_date = models.DateField("début souhaité", default=timezone.localdate)
    status = models.CharField("statut", max_length=12, choices=STATUS_CHOICES, default=STATUS_REQUESTED)
    deposit_paid = models.BooleanField("caution encaissée", default=False)
    deposit_refunded = models.BooleanField("caution rendue", default=False)
    note = models.TextField("message du client", blank=True)
    staff_note = models.TextField("note interne", blank=True)
    created_at = models.DateTimeField("reçue le", auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "demande de location"
        verbose_name_plural = "demandes de location"

    def __str__(self):
        return self.reference

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = generate_rental_reference()
        self.phone = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES

    def total_paid(self):
        return self.payments.aggregate(s=Sum("amount"))["s"] or 0

    def whatsapp_message(self):
        """Message pré-rempli pour envoyer la demande de location en un tap."""
        return (f"Bonjour ODSON ICE, demande de location {self.reference} : "
                f"{self.equipment.name}. Nom : {self.customer_name}, tél {self.phone}.")


class RentalPayment(models.Model):
    """Encaissement de loyer de location (hors caution, qui n'est pas un revenu)."""
    rental = models.ForeignKey(RentalRequest, verbose_name="location",
                               on_delete=models.CASCADE, related_name="payments")
    date = models.DateField("date", default=timezone.localdate)
    amount = models.PositiveIntegerField("montant (FCFA)")
    note = models.CharField("note / période", max_length=160, blank=True,
                            help_text="ex. « loyer novembre » ou « journée du 28/11 ».")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField("saisi le", auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        verbose_name = "encaissement de location"
        verbose_name_plural = "encaissements de location"

    def __str__(self):
        return f"{self.amount} FCFA — {self.rental.reference}"


class PromoVideo(models.Model):
    """Vidéo publicitaire affichée sur la page d'accueil."""
    title = models.CharField("titre", max_length=150)
    youtube_url = models.URLField(
        "lien YouTube / Vimeo", blank=True,
        help_text="Collez le lien de la vidéo (YouTube, Vimeo). Laissez vide si vous envoyez un fichier.")
    video = models.FileField(
        "fichier vidéo", upload_to="promos/", blank=True,
        help_text="Pour une courte vidéo hébergée ici (mp4). Préférez un lien YouTube pour les grosses vidéos.")
    poster = models.ImageField("image d'aperçu", upload_to="promos/", blank=True)
    is_active = models.BooleanField("affichée", default=True)
    position = models.PositiveIntegerField("ordre", default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "-created_at"]
        verbose_name = "vidéo publicitaire"
        verbose_name_plural = "vidéos publicitaires"

    def __str__(self):
        return self.title

    @property
    def embed_url(self):
        """Transforme un lien YouTube/Vimeo en lien intégrable."""
        url = self.youtube_url or ""
        m = re.search(r"(?:youtu\.be/|youtube\.com/(?:watch\?v=|embed/|shorts/|live/))([\w-]{6,})", url)
        if m:
            return f"https://www.youtube.com/embed/{m.group(1)}"
        m = re.search(r"vimeo\.com/(\d+)", url)
        if m:
            return f"https://player.vimeo.com/video/{m.group(1)}"
        return url


class Expense(models.Model):
    """Charge / dépense de l'entreprise (tout ce qui « charge »)."""
    CAT_EAU = "eau"
    CAT_ENERGIE = "energie"
    CAT_EMBALLAGE = "emballage"
    CAT_SALAIRES = "salaires"
    CAT_CARBURANT = "carburant"
    CAT_LOYER = "loyer"
    CAT_MAINTENANCE = "maintenance"
    CAT_AMORTISSEMENT = "amortissement"
    CAT_AUTRE = "autre"
    CATEGORY_CHOICES = [
        (CAT_EAU, "Eau"),
        (CAT_ENERGIE, "Électricité / énergie"),
        (CAT_EMBALLAGE, "Emballage (sachets, sacs)"),
        (CAT_SALAIRES, "Salaires & main-d'œuvre"),
        (CAT_CARBURANT, "Carburant / livraison"),
        (CAT_LOYER, "Loyer"),
        (CAT_MAINTENANCE, "Maintenance & réparations"),
        (CAT_AMORTISSEMENT, "Amortissement du matériel"),
        (CAT_AUTRE, "Autre"),
    ]

    date = models.DateField("date", default=timezone.localdate)
    category = models.CharField("catégorie", max_length=16, choices=CATEGORY_CHOICES, default=CAT_AUTRE)
    label = models.CharField("libellé", max_length=160)
    amount = models.PositiveIntegerField("montant (FCFA)")
    note = models.CharField("note", max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField("saisie le", auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        verbose_name = "charge"
        verbose_name_plural = "charges"

    def __str__(self):
        return f"{self.get_category_display()} — {self.amount} FCFA ({self.date})"
