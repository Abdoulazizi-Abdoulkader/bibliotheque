"""Lot 8 : réglages de production o2switch.

Les réglages ne se rechargent pas dans le processus des tests : chaque cas démarre un sous-processus avec un
environnement construit de zéro (sans `backend/.env`, que decouple lirait sinon).
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

BACKEND = Path(settings.BASE_DIR)
MODELE = BACKEND / ".env.prod.example"


class ProductionTests(SimpleTestCase):
    def setUp(self):
        self.dehors = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dehors, ignore_errors=True)
        # Copie du code sans .env : decouple ne doit lire que l'environnement fourni.
        # Le code dans depot/backend : une mise à jour renomme tout le dépôt, pas seulement backend/.
        self.depot = self.dehors / "depot"
        self.code = self.depot / "backend"
        shutil.copytree(BACKEND, self.code, ignore=shutil.ignore_patterns(
            ".env", "*.sqlite3", "fichiers_proteges", "demo_fichiers", "media", "staticfiles", "__pycache__"))
        for d in ("documents", "couvertures", "logs"):
            (self.dehors / d).mkdir()

    def env(self, **changes):
        e = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.dehors),
            "DJANGO_ENV": "prod",
            "SECRET_KEY": "k" * 20 + "-Zx9!q2#Lm7$Rt4%Vb8^Ne3&Hy6*Pa1(Sd5",
            "ALLOWED_HOSTS": "bu.test",
            "SITE_URL": "https://bu.test",
            "PROTEGE_ROOT": str(self.dehors / "documents"),
            "MEDIA_ROOT": str(self.dehors / "couvertures"),
            "LOG_DIR": str(self.dehors / "logs"),
        }
        e.update(changes)
        return {k: v for k, v in e.items() if v is not None}

    def lancer(self, *args, **env):
        return subprocess.run([sys.executable, *args], cwd=self.code, env=self.env(**env),
                              capture_output=True, text=True, timeout=120)

    def reglages(self, *noms, **env):
        code = ("import django, json; django.setup(); from django.conf import settings as s; "
                f"print(json.dumps({{n: getattr(s, n) for n in {list(noms)!r}}}, default=str))")
        r = self.lancer("-c", f"import os; os.environ['DJANGO_SETTINGS_MODULE']='bibliotheque_uddm.settings'; {code}", **env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_production_valide_passe_check_deploy(self):
        r = self.lancer("manage.py", "check", "--deploy", "--fail-level", "WARNING")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_sans_site_url_refuse(self):
        r = self.lancer("manage.py", "check", SITE_URL=None)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("SITE_URL", r.stderr)

    def test_site_url_http_refuse(self):
        r = self.lancer("manage.py", "check", SITE_URL="http://bu.test")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("https", r.stderr)

    def test_documents_dans_le_code_refuses(self):
        r = self.lancer("manage.py", "check", PROTEGE_ROOT=str(self.code / "fichiers_proteges"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("hors du code", r.stderr)

    def test_documents_dans_le_depot_refuses(self):
        r = self.lancer("manage.py", "check", PROTEGE_ROOT=str(self.depot / "donnees" / "documents"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("hors du code", r.stderr)

    def test_couvertures_dans_le_code_refusees(self):
        r = self.lancer("manage.py", "check", MEDIA_ROOT=str(self.code / "media"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("hors du code", r.stderr)

    def test_csrf_et_redirection(self):
        s = self.reglages("CSRF_TRUSTED_ORIGINS", "SECURE_SSL_REDIRECT", "DEBUG")
        self.assertEqual(s, {"CSRF_TRUSTED_ORIGINS": ["https://bu.test"], "SECURE_SSL_REDIRECT": False, "DEBUG": False})

    def test_journal_sur_fichier(self):
        s = self.reglages("LOGGING")
        fichier = s["LOGGING"]["handlers"]["fichier"]
        self.assertEqual(fichier["filename"], str(self.dehors / "logs" / "bibliotheque.log"))
        self.assertEqual((fichier["maxBytes"], fichier["backupCount"]), (10 * 1024 * 1024, 5))

    def test_passenger_charge_la_production(self):
        code = ("import passenger_wsgi; from django.conf import settings as s; "
                "print(s.DJANGO_ENV, s.DEBUG, callable(passenger_wsgi.application))")
        r = self.lancer("-c", code, DJANGO_ENV=None)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "prod False True")

    def test_modele_env_couvre_les_reglages(self):
        lus = set()
        for f in (BACKEND / "bibliotheque_uddm" / "settings").glob("*.py"):
            lus |= set(re.findall(r'config\(\s*"([A-Z_]+)"', f.read_text()))
        lus.add("LOG_DIR")
        texte = MODELE.read_text()
        declares = set(re.findall(r"^#?\s*([A-Z_]+)=", texte, re.M))
        self.assertEqual(sorted(lus - declares), [], "Variable lue par les réglages, absente de .env.prod.example.")
        actives = [l for l in texte.splitlines() if l.strip() and not l.startswith("#")]
        self.assertEqual(actives[0], "DJANGO_ENV=prod")
