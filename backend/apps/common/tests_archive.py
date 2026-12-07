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
SCRIPTS = ("faire_archive.sh", "sauvegarde.sh", "restauration.sh", "lire_env.sh")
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


FAUX_MYSQLDUMP = """#!/bin/bash
for a in "$@"; do case "$a" in --defaults-extra-file=*) cp "${a#*=}" "$TEMOIN/dump.cnf" ;; esac; done
echo "-- base $*"; head -c 30000 /dev/urandom | base64
"""
FAUX_MYSQL = """#!/bin/bash
for a in "$@"; do case "$a" in --defaults-extra-file=*) cp "${a#*=}" "$TEMOIN/mysql.cnf" ;; esac; done
cat > "$TEMOIN/restaure.sql"
"""
# Valeurs que decouple lit telles quelles et qu'un shell interpréterait (redirection, développement, commande).
PIEGES = {
    "DB_PASSWORD": "p$ss#w0rd \"x\" & (y);`z`",
    "BACKUP_ENCRYPTION_PASSPHRASE": "phr$HOME a<se>;|",
}


class SauvegardeRestaurationTests(SimpleTestCase):
    """Aller-retour avec le modèle .env complété comme le guide le demande, mysqldump et mysql simulés."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, ignore_errors=True)
        self.bin = self.d / "bin"
        self.temoin = self.d / "temoin"
        for dossier in (self.bin, self.temoin, self.d / "documents", self.d / "couvertures"):
            dossier.mkdir()
        (self.d / "documents" / "a.pdf").write_bytes(b"%PDF document")
        (self.d / "couvertures" / "c.png").write_bytes(b"png")
        for nom, corps in (("mysqldump", FAUX_MYSQLDUMP), ("mysql", FAUX_MYSQL)):
            (self.bin / nom).write_text(corps)
            (self.bin / nom).chmod(0o755)
        valeurs = {"DB_NAME": "biblio", "DB_USER": "biblio_u", "PROTEGE_ROOT": str(self.d / "documents"),
                   "MEDIA_ROOT": str(self.d / "couvertures"), **PIEGES}
        lignes = []
        for ligne in (Path(settings.BASE_DIR) / ".env.prod.example").read_text().splitlines():
            cle = ligne.split("=", 1)[0]
            lignes.append(f"{cle}={valeurs[cle]}" if cle in valeurs and not ligne.startswith("#") else ligne)
        self.env_fichier = self.d / ".env"
        self.env_fichier.write_text("\n".join(lignes) + "\n")

    def lancer(self, script, *args):
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.d), "ENV_FILE": str(self.env_fichier),
               "BACKUP_DIR": str(self.d / "backups"), "TEMOIN": str(self.temoin)}
        return subprocess.run(["bash", str(DEPLOI / script), *args], capture_output=True, text=True, env=env,
                              stdin=subprocess.DEVNULL, timeout=120)

    def test_aller_retour_avec_valeurs_piegees(self):
        r = self.lancer("sauvegarde.sh", "--local-seulement")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('password="p$ss#w0rd \\"x\\" & (y);`z`"', (self.temoin / "dump.cnf").read_text())
        archives = sorted((self.d / "backups").iterdir())
        self.assertEqual([a.name.split("_")[1] for a in archives], ["base", "couvertures", "documents"])
        self.assertTrue(all(a.name.endswith(".enc") for a in archives), archives)

        shutil.rmtree(self.d / "documents")
        base, couv, docs = archives
        r = self.lancer("restauration.sh", "--oui", str(base), str(docs), str(couv))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.temoin / "restaure.sql").read_text().startswith("-- base"))
        self.assertEqual((self.d / "documents" / "a.pdf").read_bytes(), b"%PDF document")
        self.assertEqual((self.d / "couvertures" / "c.png").read_bytes(), b"png")

    def test_passphrase_hors_de_la_ligne_de_commande(self):
        for script in ("sauvegarde.sh", "restauration.sh"):
            with self.subTest(script=script):
                self.assertNotIn("pass:", (DEPLOI / script).read_text())
