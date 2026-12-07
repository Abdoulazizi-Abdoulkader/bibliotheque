"""Réglages communs à tous les environnements."""

from pathlib import Path

from decouple import Csv, config

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = config("SECRET_KEY", default="")
DEBUG = False
ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="", cast=lambda v: [h.strip() for h in v.split(",") if h.strip()])
# Adresse publique de la bibliothèque (lot 8) : fait foi pour les adresses absolues (retour OIDC, API, OAI).
# Vide en développement : l'adresse de la requête est prise.
SITE_URL = config("SITE_URL", default="").rstrip("/")

INSTALLED_APPS = [
    "django.forms",  # gabarits de formulaire par défaut, surchargés dans templates/django/forms/
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "apps.common",
    "apps.comptes",
    "apps.catalogue",
    "apps.circulation",
    "apps.api",
    "apps.statistiques",
    "apps.depots",
    "apps.acquisitions",
    "apps.periodiques",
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

ROOT_URLCONF = "bibliotheque_uddm.urls"
WSGI_APPLICATION = "bibliotheque_uddm.wsgi.application"

# Les gabarits de formulaire passent par TEMPLATES : `templates/django/forms/` peut en surcharger (erreurs annoncées).
FORM_RENDERER = "django.forms.renderers.TemplatesSetting"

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
                "apps.comptes.context_processors.droits",
            ],
        },
    },
]

# ─── Base de données ────────────────────────────────────────────────────────
# `DB_ENGINE` : « sqlite » (défaut, développement) ou « mysql » (MariaDB,
# imposée par O2switch).
_MOTEURS = {
    "sqlite": "django.db.backends.sqlite3",
    "mysql": "django.db.backends.mysql",
}
_moteur = config("DB_ENGINE", default="sqlite").strip().lower()
DB_ENGINE = _MOTEURS.get(_moteur, _moteur)
DB_EST_MYSQL = DB_ENGINE.endswith(".mysql")


def _activer_pilote_pymysql():
    """
    Fait passer PyMySQL pour mysqlclient auprès de Django.

    O2switch est un mutualisé : `mysqlclient` y demanderait une compilation C
    contre les en-têtes MariaDB, absentes et non installables sans root.
    PyMySQL est pur Python. Depuis la 1.2.0, il se déclare lui-même en
    version 2.2.8 de mysqlclient, ce qui satisfait le contrôle de version de
    Django : ne pas réécrire `version_info` ici (ce serait l'abaisser), et
    garder la version épinglée dans les requirements.

    Appelé depuis les réglages, donc avant toute connexion et pour tous les
    points d'entrée (manage.py, crons, Passenger).
    """
    import pymysql

    pymysql.install_as_MySQLdb()


if DB_EST_MYSQL:
    _activer_pilote_pymysql()
    DATABASES = {
        "default": {
            "ENGINE": DB_ENGINE,
            "NAME": config("DB_NAME", default="bibliotheque"),
            "USER": config("DB_USER", default="bibliotheque"),
            "PASSWORD": config("DB_PASSWORD", default=""),
            "HOST": config("DB_HOST", default="127.0.0.1"),
            "PORT": config("DB_PORT", default="3306"),
            "OPTIONS": {"charset": "utf8mb4", "connect_timeout": 10},
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": DB_ENGINE,
            "NAME": BASE_DIR / config("DB_NAME", default="db.sqlite3"),
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fr"
TIME_ZONE = "Africa/Niamey"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# Documents numériques : HORS de MEDIA_ROOT, jamais servis par le serveur web (vue de lecture seulement).
PROTEGE_ROOT = config("PROTEGE_ROOT", default=str(BASE_DIR / "fichiers_proteges"))
RESSOURCE_TAILLE_MAX = config("RESSOURCE_TAILLE_MAX", default=50 * 1024 * 1024, cast=int)
# Pré-remplissage par ISBN : délai accordé à chaque source (BnF, puis Open Library), en secondes.
ISBN_SOURCES_DELAI = config("ISBN_SOURCES_DELAI", default=8, cast=int)
AUTH_USER_MODEL = "comptes.Lecteur"
LOGIN_URL = "comptes:connexion"
LOGIN_REDIRECT_URL = "accueil"

# ─── Connexion unique (OIDC) ────────────────────────────────────────────────
# Un fournisseur sans CLIENT_ID n'est pas proposé. Clients à déclarer :
#   eScolarité : php outils/client_oidc.php creer bibliotheque … --retour=<site>/comptes/oidc/escolarite/retour/
#   ENT        : python manage.py client_sso creer …  (retour <site>/comptes/oidc/ent/retour/)
OIDC_FOURNISSEURS = {
    "escolarite": {
        "libelle": "Étudiant — eScolarité",
        "metadata": config("ESCOLARITE_OIDC_METADATA", default=""),
        "client_id": config("ESCOLARITE_OIDC_CLIENT_ID", default=""),
        "client_secret": config("ESCOLARITE_OIDC_CLIENT_SECRET", default=""),
    },
    "ent": {
        "libelle": "Personnel — ENT",
        "metadata": config("ENT_OIDC_METADATA", default=""),
        "client_id": config("ENT_OIDC_CLIENT_ID", default=""),
        "client_secret": config("ENT_OIDC_CLIENT_SECRET", default=""),
    },
}

# ─── API (apps mobiles) ─────────────────────────────────────────────────────
from datetime import timedelta  # noqa: E402

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "apps.api.erreurs.gestionnaire",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}
# 30 jours sans rotation : au-delà, reconnexion par le courtier (sans mot de passe côté
# étudiant grâce au lien eScolarité). La déconnexion met le jeton en liste noire.
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=30),
    "ROTATE_REFRESH_TOKENS": False,
    "UPDATE_LAST_LOGIN": False,
}

# ─── Apps mobiles (courtier de connexion) ───────────────────────────────────
# Schéma de retour de chaque app hôte, comparé à l'identique, et le seul fournisseur admis.
APPS_MOBILES = {
    "etudiant": {"retour": "uddmescolarite://uddm/bibliotheque/connexion", "fournisseur": "escolarite"},
    "agent": {"retour": "sysuddm://uddm/bibliotheque/connexion", "fournisseur": "ent"},
}

# ─── Sessions ───────────────────────────────────────────────────────────────
# Postes partagés de la BU : un lecteur qui ferme la fenêtre sans se déconnecter
# ne doit pas laisser sa session au suivant (14 jours par défaut chez Django).
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_AGE = 4 * 3600

# ─── Circulation ────────────────────────────────────────────────────────────
# Un étudiant n'emprunte, ne renouvelle et ne réserve que si sa dernière
# connexion (qui relit son inscription) date de moins de N jours.
CIRCULATION_FRAICHEUR_JOURS = config("CIRCULATION_FRAICHEUR_JOURS", default=120, cast=int)
# Jours de la semaine où la BU est fermée (0 = lundi … 6 = dimanche), en plus des périodes `Fermeture`.
CIRCULATION_JOURS_FERMES = config("CIRCULATION_JOURS_FERMES", default="6", cast=Csv(int))

# Données personnelles (`circulation.conservation`, cron `anonymiser`) : prêts anonymisés, réservations closes,
# suspensions terminées, journal de circulation et adresses IP effacés après DONNEES_HISTORIQUE_MOIS ;
# le reste du journal (catalogue, droits, règles) après JOURNAL_CONSERVATION_MOIS.
# Version du texte des attestations de dépôt (`depots.forms`) : à changer si le texte change.
CONSENTEMENT_VERSION = "2026-12"

# OAI-PMH (`/oai/`) : domaine des identifiants `oai:<domaine>:depot/<pk>` (ne plus le changer une fois moissonné)
# et adresse de contact annoncée aux moissonneurs (à renseigner en production).
OAI_DOMAINE = config("OAI_DOMAINE", default="bibliotheque.uddm.edu.ne")
OAI_EMAIL_ADMIN = config("OAI_EMAIL_ADMIN", default="bibliotheque@uddm.edu.ne")
# Adresse affichée sur /accessibilite/ pour signaler un défaut ou demander un document sous une autre forme (à confirmer par la BU).
CONTACT_BIBLIOTHEQUE = config("CONTACT_BIBLIOTHEQUE", default="bibliotheque@uddm.edu.ne")

# Applications de l'UDDM autorisées sur l'API de service (`/api/v1/doublons/`) : « nom:empreinte_sha256,… »,
# lignes produites par `manage.py cle_service --nom …`. Seules les empreintes sont gardées.
SERVICES_CLES = config(
    "SERVICES_CLES", default="",
    cast=lambda v: dict(p.strip().split(":", 1) for p in v.split(",") if ":" in p),
)

DONNEES_HISTORIQUE_MOIS = config("DONNEES_HISTORIQUE_MOIS", default=12, cast=int)
JOURNAL_CONSERVATION_MOIS = config("JOURNAL_CONSERVATION_MOIS", default=36, cast=int)

# ─── E-mails (relances, réservations) ───────────────────────────────────────
# SMTP d'O2switch en production ; console en développement (dev.py).
EMAIL_BACKEND = config("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = config("EMAIL_HOST", default="localhost")
EMAIL_PORT = config("EMAIL_PORT", default=465, cast=int)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_SSL = config("EMAIL_USE_SSL", default=True, cast=bool)
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="Bibliothèque UDDM <bibliotheque@uddm.edu.ne>")
