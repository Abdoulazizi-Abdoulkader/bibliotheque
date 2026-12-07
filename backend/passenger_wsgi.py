"""Point d'entrée Phusion Passenger (o2switch, cPanel « Setup Python App » : Startup file = passenger_wsgi.py,
Entry point = application).

`setdefault` : une variable `DJANGO_ENV` déclarée dans cPanel l'emporte. Le `backend/.env` doit aussi porter
`DJANGO_ENV=prod`, sinon les commandes lancées en SSH ou par un cron retomberaient sur `dev`.
"""

import os

os.environ.setdefault("DJANGO_ENV", "prod")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "bibliotheque_uddm.settings")

from bibliotheque_uddm.wsgi import application  # noqa: E402,F401
