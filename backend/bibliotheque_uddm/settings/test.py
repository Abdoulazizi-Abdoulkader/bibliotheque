"""Tests : base en mémoire, hachage rapide, fichiers protégés dans un dossier temporaire."""

import tempfile

DEBUG = False
SECRET_KEY = "tests-non-secret"
ALLOWED_HOSTS = ["testserver", "localhost"]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

PROTEGE_ROOT = tempfile.mkdtemp(prefix="bu-proteges-")
STATIC_ROOT = tempfile.mkdtemp(prefix="bu-static-")  # WhiteNoise exige un dossier existant

# Aucun jour fermé d'office : les échéances des tests ne dépendent pas du jour où la suite tourne.
# Les tests du calendrier fixent leurs propres jours (`override_settings`).
CIRCULATION_JOURS_FERMES = []
