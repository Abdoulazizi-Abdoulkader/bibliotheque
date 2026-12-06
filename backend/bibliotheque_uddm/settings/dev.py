"""Développement local."""

from decouple import config

DEBUG = True
SECRET_KEY = config("SECRET_KEY", default="dev-non-secret-a-ne-jamais-deployer")
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
