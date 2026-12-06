"""
Sélecteur d'environnement des réglages (patron SysUDDM).

`DJANGO_SETTINGS_MODULE=bibliotheque_uddm.settings` charge ce paquet : les
réglages communs (`base`), puis la surcouche désignée par `DJANGO_ENV` :

    DJANGO_ENV=dev   (défaut)  → développement local
    DJANGO_ENV=prod            → production (O2switch)
    DJANGO_ENV=test            → tests

La variable est lue par `decouple` : reconnue dans l'environnement du process
comme dans `backend/.env`, pour qu'une commande lancée en SSH ou par un cron
ne retombe pas en silence sur `dev`.

Sans `DJANGO_ENV`, `manage.py test` choisit `test` : les tests ne doivent
jamais tourner sur la base de développement.
"""

import sys

from decouple import config
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403

_defaut = "test" if len(sys.argv) > 1 and sys.argv[1] == "test" else "dev"
DJANGO_ENV = config("DJANGO_ENV", default=_defaut).strip().lower()

if DJANGO_ENV == "dev":
    from .dev import *  # noqa: F401,F403
elif DJANGO_ENV == "prod":
    from .prod import *  # noqa: F401,F403
elif DJANGO_ENV == "test":
    from .test import *  # noqa: F401,F403
else:
    raise ImproperlyConfigured(
        f"DJANGO_ENV inconnu : « {DJANGO_ENV} » (attendu : dev, prod ou test)."
    )
