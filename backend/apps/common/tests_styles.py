"""Accessibilité de la feuille de style (RGAA 3.2, 3.3, 10.7, 10.11) : contrastes, focus, affichage étroit.

Les couleurs sont lues dans `static/css/bibliotheque.css`, jamais recopiées ici.
"""

import pathlib
import re

from django.conf import settings
from django.test import SimpleTestCase

CSS = pathlib.Path(settings.BASE_DIR) / "static" / "css" / "bibliotheque.css"
HEX = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")


def regles() -> dict[str, dict[str, str]]:
    """{sélecteur: {propriété: valeur}} ; un groupe « a, b { … } » donne une entrée par sélecteur."""
    texte = re.sub(r"/\*.*?\*/", "", CSS.read_text(), flags=re.S)
    resultat: dict[str, dict[str, str]] = {}
    for selecteurs, corps in re.findall(r"([^{}]+)\{([^{}]*)\}", texte):
        declarations = dict(
            (p.strip(), v.strip()) for p, _, v in (d.partition(":") for d in corps.split(";")) if v.strip()
        )
        for s in selecteurs.split(","):
            resultat.setdefault(" ".join(s.split()), {}).update(declarations)
    return resultat


def couleur(selecteur: str, propriete: str) -> str:
    """Couleur hexadécimale d'une déclaration ; un var(--x) est lu dans :root."""
    toutes = regles()
    valeur = re.sub(r"var\((--[\w-]+)\)", lambda m: toutes[":root"][m.group(1)], toutes[selecteur][propriete])
    m = HEX.search(valeur)
    assert m, f"{selecteur} {{ {propriete} }} sans couleur hexadécimale : {valeur}"
    h = m.group(1)
    return "#" + ("".join(c * 2 for c in h) if len(h) == 3 else h).lower()


def contraste(a: str, b: str) -> float:
    def luminance(h):
        c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return round((la + 0.05) / (lb + 0.05), 2)


BLANC = "#ffffff"


class StylesTests(SimpleTestCase):
    def test_contraste(self):
        self.assertEqual(contraste("#000000", BLANC), 21.0)
        self.assertEqual(contraste(BLANC, BLANC), 1.0)

    def test_textes_contrastes(self):
        texte = couleur("body", "color")
        paires = {
            "texte courant": (texte, BLANC),
            "méta": (couleur(".meta", "color"), BLANC),
            "méta sur message": (couleur(".meta", "color"), couleur(".message", "background")),
            "refus": (couleur(".refus", "color"), BLANC),
            "erreurs de champ": (couleur(".errorlist", "color"), couleur(".erreurs", "background")),
            "raison d'un refus de lecture": (couleur(".documents .raison", "color"), BLANC),
            "message de succès": (texte, couleur(".message.success", "background")),
            "message d'erreur": (texte, couleur(".message.error", "background")),
            "message d'avertissement": (texte, couleur(".message.warning", "background")),
            "en-tête": (couleur(".entete a", "color"), couleur(".entete", "background")),
            "bouton": (couleur(".bouton", "color"), couleur(".bouton", "background")),
            "astérisque": (couleur(".requis > label::after", "color"), BLANC),
            "lien": (couleur("a", "color"), BLANC),
            "lien sur papier": (couleur("a", "color"), couleur(".filtres", "background")),
            "texte sur papier": (texte, couleur(".notice dl", "background")),
            "méta sur papier": (couleur(".meta", "color"), couleur(".notice dl", "background")),
            "titres": (couleur("h1", "color"), BLANC),
            "titres sur papier": (couleur("thead th", "color"), couleur("thead th", "background")),
            "université sous la marque": (couleur(".marque-univ", "color"), couleur(".entete", "background")),
            "nom du lecteur dans l'en-tête": (couleur(".utilisateur", "color"), couleur(".entete", "background")),
            "disponible": (couleur(".etat-dispo", "color"), BLANC),
            "raison sur avertissement": (couleur(".documents .raison", "color"), couleur(".evidence", "background")),
            "bouton survolé": (couleur("button", "color"), couleur("button:hover", "background")),
            "champ": (couleur("textarea", "color"), BLANC),
        }
        for nom, (avant, fond) in paires.items():
            with self.subTest(nom):
                self.assertGreaterEqual(contraste(avant, fond), 4.5, f"{nom} : {avant} sur {fond}")

    def test_boutons_en_ligne_visibles(self):
        self.assertGreaterEqual(contraste(couleur(".en-ligne button", "border"), BLANC), 3)
        self.assertGreaterEqual(contraste(couleur(".en-ligne button", "color"), BLANC), 4.5)
        fond = couleur(".entete", "background")
        self.assertGreaterEqual(contraste(couleur(".entete .en-ligne button", "border-color"), fond), 3)

    def test_focus_visible(self):
        r = regles()
        contour = r.get(":focus-visible", {}).get("outline", "")
        largeur = re.search(r"(\d+)px", contour)
        self.assertTrue(largeur and int(largeur.group(1)) >= 2, contour)
        self.assertGreaterEqual(contraste(couleur(":focus-visible", "outline"), BLANC), 3)
        self.assertGreaterEqual(contraste(couleur(".entete :focus-visible", "outline-color"), couleur(".entete", "background")), 3)
        self.assertGreaterEqual(contraste(couleur(":focus-visible", "outline"), couleur(".filtres", "background")), 3)

    def test_bords_des_champs(self):
        # RGAA 3.3 : le contour d'un champ se distingue du fond (3:1).
        self.assertGreaterEqual(contraste(couleur("textarea", "border"), BLANC), 3)
        self.assertGreaterEqual(contraste(couleur("button", "background"), BLANC), 3)

    def test_affichage_etroit(self):
        r = regles()
        # Tout conteneur flex passe à la ligne (contrôle au navigateur du 06/12/2026 : .actions débordait à 320 px).
        sans_retour = sorted(sel for sel, d in r.items() if d.get("display") == "flex" and d.get("flex-wrap") != "wrap")
        self.assertEqual(sans_retour, [])
        self.assertEqual(r[".tableau-defilant"].get("overflow-x"), "auto")
        fautifs = []
        for config in settings.TEMPLATES:
            for racine in config.get("DIRS", []):
                for g in pathlib.Path(racine).rglob("*.html"):
                    texte = g.read_text()
                    for m in re.finditer(r"<table\b", texte):
                        if not texte[: m.start()].rstrip().endswith('<div class="tableau-defilant">'):
                            fautifs.append(f"{g}:{texte[: m.start()].count(chr(10)) + 1}")
        self.assertEqual(fautifs, [], "Envelopper chaque tableau dans <div class=\"tableau-defilant\">.")
