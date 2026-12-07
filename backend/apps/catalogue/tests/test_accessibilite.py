"""Accessibilité du catalogue : langue des titres (RGAA 8.7) et texte de la liseuse (13.3)."""

import json
import re

from django.template import Context, Template
from django.test import SimpleTestCase
from django.urls import reverse

from apps.catalogue.models import ModeAcces, Notice

from .test_lecture import Base


class FiltresTests(SimpleTestCase):
    def test_code_langue(self):
        rendu = lambda langue: Template("{% load langues %}{{ l|code_langue }}|{{ l|sens_ecriture }}").render(Context({"l": langue}))
        self.assertEqual(rendu("Arabe"), "ar|rtl")
        self.assertEqual(rendu("  anglais "), "en|")
        self.assertEqual(rendu("Haoussa"), "ha|")
        self.assertEqual(rendu("Français"), "|")
        self.assertEqual(rendu("Peul"), "|")
        self.assertEqual(rendu(None), "|")


class PagesTests(Base):
    TITRE = "الماء في الساحل"

    def test_titre_dans_sa_langue(self):
        Notice.objects.filter(pk=self.n.pk).update(titre=self.TITRE, langue="Arabe")
        self.n.refresh_from_db()
        self.n.recalculer_texte_recherche()
        r = self.ressource()
        attendu = f'lang="ar" dir="rtl"'
        for url, balise in [
            (reverse("catalogue:notice", args=[self.n.pk]), "h1"),
            (reverse("catalogue:recherche") + "?q=" + self.TITRE, "a"),
            (reverse("catalogue:liseuse", args=[r.pk]), "span"),  # le h1 mêle le titre et « Texte intégral »
        ]:
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                self.assertIn('<html lang="fr">', html)
                self.assertRegex(html, rf"<{balise}[^>]*{attendu}[^>]*>{self.TITRE}")
        Notice.objects.filter(pk=self.n.pk).update(titre="Hydrologie", langue="Français")
        html = self.client.get(reverse("catalogue:notice", args=[self.n.pk])).content.decode()
        self.assertRegex(html, r"<h1>Hydrologie</h1>")

    def donnees(self, ressource):
        html = self.client.get(reverse("catalogue:liseuse", args=[ressource.pk])).content.decode()
        return html, json.loads(re.search(r'<script id="liseuse-donnees" type="application/json">(.*?)</script>', html, re.S).group(1))

    def test_liseuse_couche_texte(self):
        html, donnees = self.donnees(self.ressource())
        self.assertRegex(html, r'<canvas id="page"[^>]*aria-hidden="true"')
        self.assertIn('id="texte"', html)
        self.assertRegex(html, r'id="etat"[^>]*role="status"')
        self.assertIs(donnees["lecture_seule"], True)
        _, donnees = self.donnees(self.ressource(mode=ModeAcces.TELECHARGEABLE))
        self.assertIs(donnees["lecture_seule"], False)
