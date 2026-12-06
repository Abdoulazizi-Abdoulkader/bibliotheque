"""Production (O2switch, derrière le proxy HTTPS de l'hébergeur)."""

from decouple import config

DEBUG = False
# Sans défaut : une production sans clé ni hôtes déclarés refuse de démarrer.
SECRET_KEY = config("SECRET_KEY")
ALLOWED_HOSTS = config("ALLOWED_HOSTS", cast=lambda v: [h.strip() for h in v.split(",") if h.strip()])
# Documents numériques : un dossier HORS du code déployé et hors de toute racine web, déclaré
# explicitement (sinon un redéploiement les effacerait, ou Apache pourrait les servir).
PROTEGE_ROOT = config("PROTEGE_ROOT")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# Le préchargement HSTS engage tout le domaine `uddm.edu.ne` auprès des
# navigateurs, sans retour rapide possible : c'est une décision de l'université,
# pas de cette application.
SILENCED_SYSTEM_CHECKS = ["security.W021"]
