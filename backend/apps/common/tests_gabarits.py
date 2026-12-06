"""Invariants des gabarits, vérifiés sur l'arborescence entière.

Ce ne sont pas des tests de rendu : ils lisent les fichiers. Un gabarit n'est
exercé que par l'écran qui l'utilise, et tous ne le sont pas — une faute de
syntaxe peut donc vivre longtemps avant que quelqu'un ouvre la page.
(Repris de SysUDDM, `apps/common/tests_gabarits.py`.)
"""

import pathlib
import re

from django.conf import settings
from django.test import SimpleTestCase


def _gabarits():
    """Tous les .html et .txt (e-mails) des dossiers de gabarits configurés."""
    for config in settings.TEMPLATES:
        for racine in config.get("DIRS", []):
            for motif in ("*.html", "*.txt"):
                yield from sorted(pathlib.Path(racine).rglob(motif))


class CommentairesTests(SimpleTestCase):
    """`{# … #}` ne s'étend pas sur plusieurs lignes.

    Un commentaire multi-ligne écrit avec `{# #}` n'est pas un commentaire,
    c'est du **texte**, affiché tel quel au milieu de la page, sans erreur ni
    journal. Plusieurs lignes : `{% comment %} … {% endcomment %}`.
    """

    def test_aucun_commentaire_court_ne_s_etend_sur_plusieurs_lignes(self):
        fautifs = []
        for gabarit in _gabarits():
            for numero, ligne in enumerate(gabarit.read_text().splitlines(), 1):
                if "{#" in ligne and "#}" not in ligne:
                    fautifs.append(f"{gabarit}:{numero}")
        self.assertEqual(
            fautifs,
            [],
            "Commentaire `{# #}` ouvert sur plusieurs lignes : Django l'affiche "
            "tel quel à l'écran. Utiliser {% comment %} … {% endcomment %}. "
            f"Fautifs : {fautifs}",
        )


class FiltreSafeTests(SimpleTestCase):
    """Aucun gabarit n'emploie `|safe`.

    Les données destinées à un script passent par `{{ valeur|json_script:"id" }}` :
    `|safe` laisserait une saisie fermer la balise `<script>` et exécuter du code.
    """

    def test_aucun_gabarit_n_emploie_le_filtre_safe(self):
        motif = re.compile(r"\|\s*safe\b")
        fautifs = [
            f"{gabarit}:{numero}"
            for gabarit in _gabarits()
            for numero, ligne in enumerate(gabarit.read_text().splitlines(), 1)
            if motif.search(ligne)
        ]
        self.assertEqual(fautifs, [], f"Filtre |safe interdit : {fautifs}")
