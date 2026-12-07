"""Réglages de production : ce qui doit être déclaré, sans valeur par défaut."""

import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

BACKEND = Path(__file__).resolve().parents[2]


def verifier_prod(**variables) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("PROTEGE_ROOT", "MEDIA_ROOT", "DJANGO_SETTINGS_MODULE")}
    # Lot 8 : SITE_URL et MEDIA_ROOT (hors du code) sont aussi obligatoires en production.
    env.update({"DJANGO_ENV": "prod", "SECRET_KEY": "x" * 60, "ALLOWED_HOSTS": "bibliotheque.uddm.edu.ne",
                "SITE_URL": "https://bibliotheque.uddm.edu.ne", "MEDIA_ROOT": "/home/uddm/couvertures_bibliotheque"},
               **variables)
    return subprocess.run(
        [sys.executable, "manage.py", "check"], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=60
    )


class ReglagesProdTests(SimpleTestCase):
    def test_protege_root_obligatoire_en_prod(self):
        # Par défaut, les documents iraient dans le dossier du code : effacés au redéploiement, voire servis.
        r = verifier_prod()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("PROTEGE_ROOT", r.stderr)

    def test_protege_root_declare(self):
        r = verifier_prod(PROTEGE_ROOT="/home/uddm/documents_bibliotheque")
        self.assertEqual(r.returncode, 0, r.stderr)
