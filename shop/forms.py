from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from django.utils.text import slugify

from .models import (Customer, Driver, Expense, Order, Product, PromoVideo,
                     RentalRequest, StockMovement, Zone, normalize_phone)


def clean_bf_phone(value):
    phone = normalize_phone(value)
    if len(phone) != 8:
        raise forms.ValidationError("Entrez un numéro à 8 chiffres (ex. 70 12 34 56).")
    return phone


class CheckoutForm(forms.Form):
    customer_name = forms.CharField(label="Votre nom", max_length=120)
    phone = forms.CharField(label="Téléphone", max_length=20,
                            widget=forms.TextInput(attrs={"inputmode": "tel", "placeholder": "70 12 34 56"}))
    zone = forms.ModelChoiceField(label="Quartier / zone", queryset=Zone.objects.none(),
                                  empty_label="Choisissez votre zone")
    address = forms.CharField(label="Adresse ou repère", max_length=255,
                              widget=forms.TextInput(attrs={"placeholder": "ex. près de la pharmacie…, maquis …"}))
    delivery_date = forms.DateField(label="Date de livraison", widget=forms.DateInput(attrs={"type": "date"}))
    delivery_slot = forms.ChoiceField(label="Créneau", choices=Order.SLOT_CHOICES, initial="urgent")
    payment_method = forms.ChoiceField(label="Mode de paiement", widget=forms.RadioSelect)
    note = forms.CharField(label="Précisions (facultatif)", required=False,
                           widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, customer=None, total=0, weight=0, **kwargs):
        super().__init__(*args, **kwargs)
        self.customer = customer
        self.total = total
        self.weight = weight
        self.fields["zone"].queryset = Zone.objects.filter(is_active=True)
        self.fields["delivery_date"].initial = timezone.localdate()
        methods = [c for c in Order.PAYMENT_METHOD_CHOICES if c[0] != Order.PAY_CREDIT]
        if customer and customer.is_approved_pro and customer.credit_limit > 0:
            methods.append((Order.PAY_CREDIT, "Crédit (compte pro)"))
        self.fields["payment_method"].choices = methods
        self.fields["payment_method"].initial = Order.PAY_CASH

    def clean_phone(self):
        return clean_bf_phone(self.cleaned_data["phone"])

    def clean_delivery_date(self):
        date = self.cleaned_data["delivery_date"]
        if date < timezone.localdate():
            raise forms.ValidationError("La date de livraison ne peut pas être passée.")
        return date

    def clean(self):
        data = super().clean()
        if data.get("payment_method") == Order.PAY_CREDIT and self.customer:
            zone = data.get("zone")
            total = self.total + (zone.fee_for(self.weight) if zone else 0)
            if total > self.customer.available_credit():
                raise forms.ValidationError(
                    "Crédit insuffisant pour cette commande. Choisissez un autre mode de paiement "
                    "ou réglez vos commandes en cours."
                )
        return data


class MomoReferenceForm(forms.Form):
    momo_reference = forms.CharField(
        label="Référence de la transaction", max_length=60,
        widget=forms.TextInput(attrs={"placeholder": "ex. PP251121.1234.A12345"}),
    )


class TrackForm(forms.Form):
    reference = forms.CharField(label="Référence de commande", max_length=20,
                                widget=forms.TextInput(attrs={"placeholder": "OD251121-AB3K"}))
    phone = forms.CharField(label="Téléphone utilisé", max_length=20)

    def clean_reference(self):
        return self.cleaned_data["reference"].strip().upper()

    def clean_phone(self):
        return clean_bf_phone(self.cleaned_data["phone"])


class ProSignupForm(forms.Form):
    business_name = forms.CharField(label="Nom de l'établissement", max_length=150,
                                    help_text="Maquis, bar, restaurant, boutique, événementiel…")
    name = forms.CharField(label="Nom du responsable", max_length=120)
    phone = forms.CharField(label="Téléphone (sera votre identifiant)", max_length=20)
    zone = forms.ModelChoiceField(label="Quartier / zone", queryset=Zone.objects.none())
    address = forms.CharField(label="Adresse ou repère", max_length=255)
    password1 = forms.CharField(label="Mot de passe", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Confirmez le mot de passe", widget=forms.PasswordInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["zone"].queryset = Zone.objects.filter(is_active=True)

    def clean_phone(self):
        phone = clean_bf_phone(self.cleaned_data["phone"])
        if get_user_model().objects.filter(username=phone).exists():
            raise forms.ValidationError("Un compte existe déjà avec ce numéro. Connectez-vous.")
        existing = Customer.objects.filter(phone=phone).first()
        if existing and existing.user_id:
            raise forms.ValidationError("Un compte existe déjà avec ce numéro. Connectez-vous.")
        return phone

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Les mots de passe ne correspondent pas.")
        elif p1:
            try:
                validate_password(p1)
            except forms.ValidationError as exc:
                self.add_error("password1", exc)
        return data


class RentalRequestForm(forms.Form):
    customer_name = forms.CharField(label="Votre nom", max_length=120)
    phone = forms.CharField(label="Téléphone", max_length=20,
                            widget=forms.TextInput(attrs={"inputmode": "tel", "placeholder": "70 12 34 56"}))
    business_name = forms.CharField(label="Établissement (facultatif)", max_length=150, required=False,
                                    help_text="Maquis, bar, restaurant, boutique, événementiel…")
    zone = forms.ModelChoiceField(label="Quartier / zone", queryset=Zone.objects.none(),
                                  empty_label="Choisissez votre zone")
    address = forms.CharField(label="Adresse ou repère", max_length=255,
                              widget=forms.TextInput(attrs={"placeholder": "ex. près de la pharmacie…"}))
    start_date = forms.DateField(label="Date de début souhaitée", widget=forms.DateInput(attrs={"type": "date"}))
    note = forms.CharField(label="Précisions (facultatif)", required=False,
                           widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["zone"].queryset = Zone.objects.filter(is_active=True)
        self.fields["start_date"].initial = timezone.localdate()

    def clean_phone(self):
        return clean_bf_phone(self.cleaned_data["phone"])

    def clean_start_date(self):
        d = self.cleaned_data["start_date"]
        if d < timezone.localdate():
            raise forms.ValidationError("La date ne peut pas être passée.")
        return d


class LoginForm(forms.Form):
    phone = forms.CharField(label="Téléphone ou identifiant", max_length=150)
    password = forms.CharField(label="Mot de passe", widget=forms.PasswordInput)

    def clean_phone(self):
        return self.cleaned_data["phone"].strip()


# ---------- Back-office ----------

class OrderStatusForm(forms.Form):
    status = forms.ChoiceField(label="Statut", choices=Order.STATUS_CHOICES)
    driver = forms.ModelChoiceField(label="Livreur", queryset=Driver.objects.filter(is_active=True),
                                    required=False, empty_label="— non assigné —")


class StockMovementForm(forms.Form):
    product = forms.ModelChoiceField(label="Produit", queryset=Product.objects.all())
    kind = forms.ChoiceField(label="Type", choices=[
        (StockMovement.KIND_PRODUCTION, "Production (entrée)"),
        (StockMovement.KIND_LOSS, "Perte — fonte, casse (sortie)"),
        (StockMovement.KIND_ADJUSTMENT, "Ajustement d'inventaire (+/-)"),
    ])
    quantity = forms.IntegerField(label="Quantité")
    note = forms.CharField(label="Note", required=False, max_length=255)

    def clean_quantity(self):
        qty = self.cleaned_data["quantity"]
        if qty == 0:
            raise forms.ValidationError("La quantité ne peut pas être nulle.")
        return qty


class ProApprovalForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["credit_limit"]


class StaffMemberForm(forms.Form):
    """Création d'un compte équipe (gérant) ou administrateur par le patron."""
    name = forms.CharField(label="Nom complet", max_length=120)
    username = forms.CharField(
        label="Identifiant de connexion", max_length=150,
        help_text="Ce que le gérant saisira sur la page Connexion (ex. prénom ou numéro).")
    is_admin = forms.BooleanField(
        label="Administrateur (accès total, y compris /admin/)", required=False)
    password = forms.CharField(label="Mot de passe provisoire", widget=forms.PasswordInput)

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if not username:
            raise forms.ValidationError("Identifiant requis.")
        if get_user_model().objects.filter(username=username).exists():
            raise forms.ValidationError("Cet identifiant existe déjà.")
        return username

    def clean_password(self):
        validate_password(self.cleaned_data["password"])
        return self.cleaned_data["password"]


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["date", "category", "label", "amount", "note"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "label": forms.TextInput(attrs={"placeholder": "ex. Sachets 50×, facture SONABEL…"}),
            "amount": forms.NumberInput(attrs={"min": 1, "step": 50, "inputmode": "numeric"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.initial.get("date"):
            self.fields["date"].initial = timezone.localdate()


class PromoVideoForm(forms.ModelForm):
    class Meta:
        model = PromoVideo
        fields = ["title", "youtube_url", "video", "poster", "is_active", "position"]
        widgets = {
            "youtube_url": forms.URLInput(attrs={"placeholder": "https://youtu.be/… ou lien Vimeo"}),
            "title": forms.TextInput(attrs={"placeholder": "ex. Spot ODSON ICE"}),
        }

    def clean(self):
        data = super().clean()
        if not data.get("youtube_url") and not data.get("video"):
            raise forms.ValidationError("Indiquez un lien vidéo OU envoyez un fichier vidéo.")
        return data


class ProductForm(forms.ModelForm):
    """Création / édition d'un produit par le gérant (sans passer par /admin/)."""
    class Meta:
        model = Product
        fields = ["name", "unit_label", "weight_kg", "price", "pro_price",
                  "cost_price", "image", "static_image", "is_active", "position"]
        widgets = {
            "unit_label": forms.TextInput(attrs={"placeholder": "ex. paquet de 2 kg"}),
            "static_image": forms.TextInput(attrs={"placeholder": "img/glacons.jpg (facultatif)"}),
        }
        help_texts = {
            "image": "Envoyez une vraie photo nette du produit (JPG/PNG). Remplace l'image par défaut.",
        }

    def save(self, commit=True):
        obj = super().save(commit=False)
        if not obj.slug:
            base = slugify(f"{obj.name}-{obj.unit_label}")[:45] or "produit"
            slug, i = base, 2
            while Product.objects.filter(slug=slug).exclude(pk=obj.pk).exists():
                slug = f"{base}-{i}"
                i += 1
            obj.slug = slug
        if commit:
            obj.save()
        return obj


class StaffAccountForm(forms.Form):
    """Création directe d'un compte pro ou revendeur par l'équipe."""
    kind = forms.ChoiceField(label="Type de compte", choices=[
        (Customer.KIND_PRO, "Professionnel (maquis, bar, resto…)"),
        (Customer.KIND_REVENDEUR, "Revendeur"),
    ])
    business_name = forms.CharField(label="Établissement", max_length=150)
    name = forms.CharField(label="Nom du responsable", max_length=120)
    phone = forms.CharField(label="Téléphone (identifiant)", max_length=20)
    zone = forms.ModelChoiceField(label="Zone", queryset=Zone.objects.none(), required=False,
                                  empty_label="—")
    address = forms.CharField(label="Adresse / repère", max_length=255, required=False)
    credit_limit = forms.IntegerField(label="Plafond de crédit (FCFA)", min_value=0, initial=0)
    password = forms.CharField(label="Mot de passe provisoire", widget=forms.PasswordInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["zone"].queryset = Zone.objects.filter(is_active=True)

    def clean_phone(self):
        phone = clean_bf_phone(self.cleaned_data["phone"])
        if get_user_model().objects.filter(username=phone).exists():
            raise forms.ValidationError("Un compte existe déjà avec ce numéro.")
        existing = Customer.objects.filter(phone=phone).first()
        if existing and existing.user_id:
            raise forms.ValidationError("Un compte existe déjà avec ce numéro.")
        return phone

    def clean_password(self):
        pwd = self.cleaned_data["password"]
        validate_password(pwd)
        return pwd
