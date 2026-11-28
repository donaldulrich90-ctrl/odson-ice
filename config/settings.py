"""Paramètres Django — ODSON ICE.

Tout ce qui change entre local et production passe par des variables
d'environnement (voir .env.example).
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "oui", "on"}


def env_list(name, default=""):
    return [v.strip() for v in os.environ.get(name, default).split(",") if v.strip()]


SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-change-me-odson-ice")
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "")
# En développement, on autorise tous les hôtes pour pouvoir ouvrir le site
# depuis un téléphone sur le même WiFi (http://IP-du-PC:8000). Jamais en prod.
if DEBUG:
    ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "shop",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "shop.context_processors.shop_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Base de données : SQLite par défaut (volume persistant sur Coolify),
# PostgreSQL si POSTGRES_DB est défini.
if env("POSTGRES_DB"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("POSTGRES_DB"),
            "USER": env("POSTGRES_USER", "postgres"),
            "PASSWORD": env("POSTGRES_PASSWORD", ""),
            "HOST": env("POSTGRES_HOST", "localhost"),
            "PORT": env("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATA_DIR = Path(env("DATA_DIR", BASE_DIR / "data"))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": DATA_DIR / "db.sqlite3",
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 6}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "fr"
TIME_ZONE = "Africa/Ouagadougou"
USE_I18N = True
USE_TZ = True
# Les montants sont formatés par le filtre |fcfa ; pas de séparateur automatique
# (sinon les valeurs injectées dans les champs numériques et le JS seraient cassées).
USE_THOUSAND_SEPARATOR = False

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", BASE_DIR / "media"))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "shop:login"
LOGIN_REDIRECT_URL = "shop:pro_space"
LOGOUT_REDIRECT_URL = "shop:home"

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = env_bool("SECURE_COOKIES", True)
    CSRF_COOKIE_SECURE = env_bool("SECURE_COOKIES", True)

# --- Informations de l'entreprise (modifiables sans toucher au code) ---
ODSON = {
    "NAME": env("ODSON_NAME", "ODSON ICE"),
    "SLOGAN": env("ODSON_SLOGAN", "Glaçon pur, fraîcheur sûre."),
    "PHONES": env_list("ODSON_PHONES", "+226 62 17 17 38,+226 45 33 10 78,+226 79 04 62 97"),
    # Numéro WhatsApp au format international sans + ni espaces
    "WHATSAPP": env("ODSON_WHATSAPP", "22662171738"),
    # Numéros marchands Mobile Money : À RENSEIGNER dans l'environnement
    "ORANGE_MONEY": env("ODSON_ORANGE_MONEY", ""),
    "MOOV_MONEY": env("ODSON_MOOV_MONEY", ""),
    "MOMO_NAME": env("ODSON_MOMO_NAME", "ODSON ICE"),
    "CITY": env("ODSON_CITY", "Ouagadougou"),
    "LOW_STOCK": int(env("ODSON_LOW_STOCK", "20")),

    # --- Localisation du siège ---
    # Adresse affichée et lien Google Maps du bouton « Itinéraire ».
    "ADDRESS": env("ODSON_ADDRESS", "Siège : Cité Azimo, Ouagadougou"),
    "MAPS_URL": env("ODSON_MAPS_URL", "https://maps.app.goo.gl/wxedbLAHWJkewVe39"),
    # Coordonnées GPS exactes du siège (laisser vide tant qu'elles ne sont pas
    # connues : une carte ne s'affiche que si les deux sont renseignées, pour
    # ne jamais montrer un point erroné). Ex. HQ_LAT="12.3686" HQ_LNG="-1.5275".
    "HQ_LAT": env("ODSON_HQ_LAT", ""),
    "HQ_LNG": env("ODSON_HQ_LNG", ""),

    # --- Livraison ---
    # Tarif au kilomètre depuis le siège pour toute commande sous le seuil de
    # gratuité, et seuil (en kg) à partir duquel la livraison est offerte.
    "DELIVERY_RATE_PER_KM": int(env("ODSON_DELIVERY_RATE_PER_KM", "200")),
    "FREE_DELIVERY_KG": int(env("ODSON_FREE_DELIVERY_KG", "50")),
    # Créneaux : commander avant X pour être livré avant Y.
    "ORDER_CUTOFFS": [
        {"before": "10:30", "delivered": "12:00"},
        {"before": "17:30", "delivered": "19:30"},
    ],

    # --- Promotion en cours ---
    # Date de fin au format AAAA-MM-JJ ; la bannière disparaît automatiquement
    # après cette date. Prix de référence au kilo pendant la promo.
    "PROMO_END": env("ODSON_PROMO_END", "2026-11-30"),
    "PRICE_PER_KG": int(env("ODSON_PRICE_PER_KG", "200")),

    # --- Notifications WhatsApp (optionnel) ---
    # Envoi AUTOMATIQUE via l'API WhatsApp Business (Meta Cloud API). Tant que
    # WA_TOKEN et WA_PHONE_ID ne sont pas renseignés, rien n'est envoyé côté
    # serveur (le bouton WhatsApp « un tap » fonctionne toujours, lui, sans config).
    # Numéro de l'entreprise prévenu à chaque commande/location (format
    # international sans +, ex. 22662171738). Par défaut = numéro WhatsApp public.
    "NOTIFY_NUMBER": env("ODSON_NOTIFY_NUMBER", env("ODSON_WHATSAPP", "22662171738")),
    "NOTIFY_OWNER": env_bool("ODSON_NOTIFY_OWNER", True),      # prévenir l'entreprise
    "NOTIFY_CUSTOMER": env_bool("ODSON_NOTIFY_CUSTOMER", False),  # confirmer au client
    "WA_TOKEN": env("ODSON_WA_TOKEN", ""),
    "WA_PHONE_ID": env("ODSON_WA_PHONE_ID", ""),
    "WA_API_VERSION": env("ODSON_WA_API_VERSION", "v21.0"),
}
