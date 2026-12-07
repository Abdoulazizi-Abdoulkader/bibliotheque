from django.db import IntegrityError
from django.test import TestCase

from apps.catalogue.models import Auteur, NoticeAuteur, Site

from .fabriques import exemplaire, notice


class ModelesTests(TestCase):
    def test_site_bu_centrale_present(self):
        self.assertTrue(Site.objects.filter(code="BUC", libelle="BU centrale", actif=True).exists())

    def test_auteur_dedoublonne_par_forme_normalisee(self):
        Auteur.objects.create(nom="Issa, Aïcha")
        with self.assertRaises(IntegrityError):
            Auteur.objects.create(nom="ISSA, Aicha")

    def test_cote_effective(self):
        n = notice(cote="630 ISS")
        self.assertEqual(exemplaire(n).cote_effective, "630 ISS")
        self.assertEqual(exemplaire(n, cote="630 ISS ex2").cote_effective, "630 ISS ex2")

    def test_auteurs_ordonnes(self):
        n = notice()
        second, premier = Auteur.objects.create(nom="Garba, Moussa"), Auteur.objects.create(nom="Issa, Aïcha")
        NoticeAuteur.objects.create(notice=n, auteur=second, rang=2)
        NoticeAuteur.objects.create(notice=n, auteur=premier, rang=1)
        self.assertEqual(n.auteurs_ordonnes(), [premier, second])

    def test_texte_recherche(self):
        n = notice(titre="Mémoire d'Agronomie", isbn="9782070368228", cote="630")
        n.auteurs_lies.create(auteur=Auteur.objects.create(nom="Issa, Aïcha"), rang=1)
        n.recalculer_texte_recherche()
        n.refresh_from_db()
        for mot in ("memoire", "agronomie", "issa", "aicha", "9782070368228", "630"):
            self.assertIn(mot, n.texte_recherche)
