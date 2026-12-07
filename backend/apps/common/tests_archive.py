"""Lot 8 : archive de déploiement sur liste blanche, scripts de sauvegarde et de restauration."""

import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

RACINE = Path(settings.BASE_DIR).parent
DEPLOI = RACINE / "deploy" / "o2switch"
SCRIPTS = ("faire_archive.sh", "sauvegarde.sh", "restauration.sh")
INTERDITS = (r"(^|/)\.env$", r"\.sqlite3$", r"fichiers_proteges/", r"(^|/)media/", r"demo_fichiers/",
             r"staticfiles/", r"mobile_module/", r"venv/", r"__pycache__/", r"\.pyc$")


class ArchiveTests(SimpleTestCase):
    def setUp(self):
        self.dehors = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dehors, ignore_errors=True)

    def test_archive_sur_liste_blanche(self):
        r = subprocess.run(["bash", str(DEPLOI / "faire_archive.sh"), str(self.dehors)],
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        archives = list(self.dehors.glob("bibliotheque-*.zip"))
        self.assertEqual(len(archives), 1)
        self.assertRegex(archives[0].name, r"^bibliotheque-\d{8}-\d{4}\.zip$")
        noms = zipfile.ZipFile(archives[0]).namelist()
        for attendu in ("backend/passenger_wsgi.py", "backend/apps/catalogue/models.py", "backend/.env.prod.example",
                        "docs/deploiement-o2switch.md", "deploy/o2switch/sauvegarde.sh", "README.md"):
            self.assertIn(attendu, noms)
        for motif in INTERDITS:
            self.assertEqual([n for n in noms if re.search(motif, n)], [], motif)

    def test_scripts_bash_valides(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                r = subprocess.run(["bash", "-n", str(DEPLOI / script)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("RewriteCond %{HTTPS} off", (DEPLOI / "htaccess.example").read_text())

    def test_restauration_exige_confirmation(self):
        base = self.dehors / "bibliotheque_base_20261207_020000.sql.gz"
        base.write_bytes(b"")
        env = self.dehors / ".env"
        env.write_text(f"DB_NAME=x\nDB_USER=x\nDB_PASSWORD=x\nPROTEGE_ROOT={self.dehors / 'documents'}\n"
                       f"MEDIA_ROOT={self.dehors / 'couvertures'}\n")
        avant = sorted(p.name for p in self.dehors.iterdir())
        r = subprocess.run(["bash", str(DEPLOI / "restauration.sh"), str(base)], capture_output=True, text=True,
                           env={"PATH": "/usr/bin:/bin", "HOME": str(self.dehors), "ENV_FILE": str(env)},
                           stdin=subprocess.DEVNULL, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--oui", r.stderr)
        self.assertEqual(sorted(p.name for p in self.dehors.iterdir()), avant)
