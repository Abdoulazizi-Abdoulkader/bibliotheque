"""Lot 8 : le guide de déploiement ne cite que des commandes et des variables qui existent.

Une commande renommée ou une variable oubliée dans le modèle `.env` ne se découvre sinon que sur le serveur, au milieu
d'une mise en ligne.
"""

import re
from pathlib import Path

from django.conf import settings
from django.core.management import get_commands
from django.test import SimpleTestCase

RACINE = Path(settings.BASE_DIR).parent
GUIDE = RACINE / "docs" / "deploiement-o2switch.md"
MODELE = Path(settings.BASE_DIR) / ".env.prod.example"


class GuideDeploiementTests(SimpleTestCase):
    def test_commandes_du_guide_existent(self):
        citees = set(re.findall(r"manage\.py\s+([a-z_]+)", GUIDE.read_text()))
        self.assertGreater(len(citees), 8)
        self.assertEqual(sorted(citees - set(get_commands())), [])

    def test_variables_du_guide(self):
        texte = re.sub(r"--dart-define=[A-Z_]+=", "", GUIDE.read_text())  # réglage de l'app, pas du serveur
        citees = set(re.findall(r"\b([A-Z][A-Z0-9_]{2,})=", texte))
        declarees = set(re.findall(r"^#?\s*([A-Z][A-Z0-9_]+)=", MODELE.read_text(), re.M))
        self.assertGreater(len(citees), 3)
        self.assertEqual(sorted(citees - declarees), [])

    def test_crons_du_guide(self):
        texte = GUIDE.read_text()
        for heure, commande in (("30 0", "expirer_reservations"), ("0 1", "anonymiser"), ("0 7", "relancer_retards"),
                                ("0 3", "clearsessions"), ("15 3", "flushexpiredtokens"), ("0 2", "sauvegarde.sh")):
            with self.subTest(commande=commande):
                self.assertRegex(texte, rf"(?m)^{heure} \* \* \* .*{re.escape(commande)}")
