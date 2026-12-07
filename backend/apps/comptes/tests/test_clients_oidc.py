"""Lot 8 : commandes de déclaration de la bibliothèque chez l'eScolarité et l'ENT.

L'adresse de retour est comparée à l'identique par chaque fournisseur : celle qu'on déclare doit être exactement celle
que la connexion annonce.
"""

import re
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.http import HttpResponseRedirect
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.comptes import oidc
from apps.comptes.tests.test_oidc import DEUX_FOURNISSEURS


def sortie() -> str:
    tampon = StringIO()
    call_command("clients_oidc", stdout=tampon)
    return tampon.getvalue()


@override_settings(SITE_URL="https://bu.test", OIDC_FOURNISSEURS=DEUX_FOURNISSEURS)
class ClientsOidcTests(TestCase):
    def test_commandes_exactes(self):
        texte = sortie()
        self.assertIn(
            # Options AVANT les arguments : le getopt de PHP s'arrête au premier argument qui n'en est pas une.
            "php outils/client_oidc.php --retour=https://bu.test/comptes/oidc/escolarite/retour/ "
            '--deconnexion=https://bu.test/ creer bibliotheque "Bibliothèque numérique"',
            texte,
        )
        self.assertIn(
            'python manage.py client_sso creer bibliotheque "Bibliothèque numérique" '
            "--redirect=https://bu.test/comptes/oidc/ent/retour/ --deconnexion=https://bu.test/",
            texte,
        )
        for ligne in ("ESCOLARITE_OIDC_CLIENT_ID=bibliotheque", "ESCOLARITE_OIDC_CLIENT_SECRET=",
                      "ENT_OIDC_CLIENT_ID=bibliotheque", "ENT_OIDC_CLIENT_SECRET="):
            self.assertIn(ligne, texte)
        self.assertIn("Connexion des étudiants aux services", texte)

    def test_meme_adresse_que_la_connexion(self):
        texte = sortie()
        imprimees = {
            "escolarite": re.search(r"--retour=(\S+)", texte).group(1),
            "ent": re.search(r"--redirect=(\S+)", texte).group(1),
        }
        for fournisseur, imprimee in imprimees.items():
            with self.subTest(fournisseur=fournisseur), mock.patch.object(
                oidc, "rediriger_vers", return_value=HttpResponseRedirect("https://fournisseur.test/")
            ) as rediriger:
                self.client.get(reverse("comptes:oidc_debut", args=[fournisseur]))
                self.assertEqual(rediriger.call_args.args[2], imprimee)

    def test_site_url_absent_ou_http(self):
        for valeur in ("", "http://bu.test"):
            with self.subTest(SITE_URL=valeur), override_settings(SITE_URL=valeur):
                with self.assertRaises(CommandError):
                    sortie()
