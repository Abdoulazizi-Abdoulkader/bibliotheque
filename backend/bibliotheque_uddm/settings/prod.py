"""Production (o2switch mutualisé : cPanel, LiteSpeed, Phusion Passenger — voir docs/deploiement-o2switch.md)."""

import os
from pathlib import Path

from decouple import config
from django.core.exceptions import ImproperlyConfigured

from .base import BASE_DIR

DEBUG = False
# Sans défaut : une production sans clé ni hôtes déclarés refuse de démarrer.
SECRET_KEY = config("SECRET_KEY")
ALLOWED_HOSTS = config("ALLOWED_HOSTS", cast=lambda v: [h.strip() for h in v.split(",") if h.strip()])

# Adresse publique : elle fait foi pour les adresses absolues (retour OIDC déclaré chez les fournisseurs, API, OAI),
# car le schéma de la requête peut arriver en http derrière le proxy de l'hébergeur.
SITE_URL = config("SITE_URL").strip().rstrip("/")
if not SITE_URL.startswith("https://"):
    raise ImproperlyConfigured("SITE_URL doit commencer par https:// en production.")
CSRF_TRUSTED_ORIGINS = [SITE_URL]


def _hors_du_code(nom: str) -> str:
    """Un dossier de données hors du code déployé : la mise à jour remplace le dossier du code par renommage."""
    chemin = Path(config(nom)).expanduser().resolve()
    # La racine du dépôt, pas seulement backend/ : la mise à jour renomme tout ~/bibliotheque (guide, § 9).
    code = Path(BASE_DIR).resolve().parent
    if chemin == code or code in chemin.parents:
        raise ImproperlyConfigured(f"{nom} doit être hors du code déployé ({code}) : une mise à jour l'effacerait.")
    return str(chemin)


# Documents numériques et couvertures : hors du code et de toute racine web (vues de l'application seulement).
PROTEGE_ROOT = _hors_du_code("PROTEGE_ROOT")
MEDIA_ROOT = _hors_du_code("MEDIA_ROOT")

# LiteSpeed termine le TLS : la redirection HTTPS est faite par le .htaccess (deploy/o2switch/htaccess.example). La
# faire ici bouclerait si le schéma d'origine n'arrive pas à Django.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = config("SECURE_SSL_REDIRECT", default=False, cast=bool)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# Le préchargement HSTS engage tout le domaine `uddm.edu.ne` auprès des
# navigateurs, sans retour rapide possible : c'est une décision de l'université,
# pas de cette application. W008 : la redirection HTTPS est faite par le .htaccess.
SILENCED_SYSTEM_CHECKS = ["security.W021", "security.W008"]

# Journal : avertissements et erreurs sur la sortie d'erreur (journal de Passenger) et, si LOG_DIR existe et est
# accessible en écriture, dans un fichier tournant.
LOG_DIR = config("LOG_DIR", default=str(Path.home() / "logs"))
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "%(asctime)s %(levelname)s %(name)s : %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "level": "WARNING", "formatter": "simple"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}
if LOG_DIR and os.path.isdir(LOG_DIR) and os.access(LOG_DIR, os.W_OK):
    LOGGING["handlers"]["fichier"] = {
        "class": "logging.handlers.RotatingFileHandler",
        "filename": os.path.join(LOG_DIR, "bibliotheque.log"),
        "maxBytes": 10 * 1024 * 1024,
        "backupCount": 5,
        "encoding": "utf-8",
        "formatter": "simple",
        "level": "WARNING",
    }
    LOGGING["root"]["handlers"] = ["console", "fichier"]
