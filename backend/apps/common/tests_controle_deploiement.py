"""Lot 8 : contrôle après déploiement, à lancer sur le serveur une fois la mise en ligne faite."""

import shutil
import tempfile
from io import StringIO
from unittest import mock

import requests
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import TestCase, override_settings

from apps.catalogue.tests.fabriques import lecteur
from apps.comptes.models import Habilitation, Module
from apps.comptes.tests.test_oidc import DEUX_FOURNISSEURS

# Les tests tournent d'ordinaire sur SQLite, mais aussi sur MariaDB (CLAUDE.md) : là, le point du moteur est vert.
SUR_MARIADB = connection.vendor == "mysql"


class ControleDeploiementTests(TestCase):
    def setUp(self):
        # `backend/media` (MEDIA_ROOT hors production) n'existe pas forcément sur le poste qui lance les tests.
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        reglage = override_settings(MEDIA_ROOT=media)
        reglage.enable()
        self.addCleanup(reglage.disable)

    def controler(self, *args) -> tuple[bool, str]:
        tampon = StringIO()
        try:
            call_command("controle_deploiement", *args, stdout=tampon)
        except CommandError:
            return False, tampon.getvalue()
        return True, tampon.getvalue()

    def lignes(self, texte, debut):
        return [l for l in texte.splitlines() if l.startswith(debut)]

    def test_reglages_de_test_echouent(self):
        reussi, texte = self.controler("--sans-reseau")
        self.assertFalse(reussi)
        echecs = "\n".join(self.lignes(texte, "ÉCHEC"))
        for point in ("production", "admin_bu", "e-mail"):
            self.assertIn(point, echecs)
        self.assertEqual("MariaDB" in echecs, not SUR_MARIADB)
        oks = "\n".join(self.lignes(texte, "  ok"))
        for point in ("migrations", "dossiers"):
            self.assertIn(point, oks)

    @override_settings(OIDC_FOURNISSEURS=DEUX_FOURNISSEURS)
    def test_fournisseurs_joignables_ou_non(self):
        reponse = mock.Mock(status_code=200)
        with mock.patch("requests.Session.get", return_value=reponse):
            _, texte = self.controler()
        self.assertEqual(len([l for l in self.lignes(texte, "  ok") if "fournisseur" in l]), 2)
        with mock.patch("requests.Session.get", side_effect=requests.ConnectionError("injoignable")):
            _, texte = self.controler()
        self.assertEqual(len([l for l in self.lignes(texte, "ÉCHEC") if "fournisseur" in l]), 2)

    @override_settings(DJANGO_ENV="prod", EMAIL_HOST="smtp.test", DEFAULT_FROM_EMAIL="bu@test")
    def test_seul_le_moteur_echoue_hors_mariadb(self):
        Habilitation.objects.create(lecteur=lecteur(), module=Module.ADMIN_BU)
        reussi, texte = self.controler("--sans-reseau")
        echecs = self.lignes(texte, "ÉCHEC")
        if SUR_MARIADB:
            self.assertEqual((reussi, echecs), (True, []), texte)
        else:
            self.assertFalse(reussi)
            self.assertEqual(len(echecs), 1, texte)
            self.assertIn("MariaDB", echecs[0])
