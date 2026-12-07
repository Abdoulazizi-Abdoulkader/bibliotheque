"""Développement local."""

from decouple import config

DEBUG = True
SECRET_KEY = config("SECRET_KEY", default="dev-non-secret-a-ne-jamais-deployer")
# Surchargeable pour ouvrir la démo au réseau local (scripts/demo.sh, HOTE=0.0.0.0).
ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="localhost,127.0.0.1,[::1]", cast=lambda v: [h.strip() for h in v.split(",") if h.strip()])
EMAIL_BACKEND = config("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
