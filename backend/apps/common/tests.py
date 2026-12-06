from django.conf import settings
from django.test import TestCase
from django.urls import reverse


class FumeeTests(TestCase):
    def test_accueil_repond(self):
        r = self.client.get(reverse("accueil"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Bibliothèque numérique")

    def test_reglages_de_test_actifs(self):
        self.assertEqual(settings.DJANGO_ENV, "test")
        self.assertEqual(settings.TIME_ZONE, "Africa/Niamey")


from unittest import mock  # noqa: E402

from django.test import SimpleTestCase  # noqa: E402

from apps.common.journal import journaliser  # noqa: E402
from apps.common.models import JournalActivite  # noqa: E402
from apps.common.services import ServiceError  # noqa: E402


class JournalTests(TestCase):
    def test_journaliser_ecrit_une_ligne(self):
        journaliser("essai", details="bonjour")
        ligne = JournalActivite.objects.get()
        self.assertEqual((ligne.action, ligne.details), ("essai", "bonjour"))

    def test_journaliser_ne_leve_jamais(self):
        with mock.patch.object(JournalActivite.objects, "create", side_effect=RuntimeError("panne")):
            with self.assertLogs("bibliotheque.journal", level="ERROR"):
                journaliser("essai")  # aucune exception, mais l'échec est consigné
        self.assertEqual(JournalActivite.objects.count(), 0)

    def test_journaliser_releve_l_ip_et_l_objet(self):
        requete = mock.Mock(META={"REMOTE_ADDR": "10.0.0.5"})
        ligne_cible = JournalActivite.objects.create(action="cible")
        journaliser("essai", objet=ligne_cible, request=requete)
        ligne = JournalActivite.objects.get(action="essai")
        self.assertEqual(ligne.ip, "10.0.0.5")
        self.assertEqual((ligne.objet_type, ligne.objet_id), ("common.JournalActivite", str(ligne_cible.pk)))


class ServiceErrorTests(SimpleTestCase):
    def test_code_et_message(self):
        e = ServiceError("Refusé", code="refuse")
        self.assertEqual((e.message, e.code), ("Refusé", "refuse"))


from apps.common.texte import normaliser  # noqa: E402


class NormaliserTests(SimpleTestCase):
    def test_normaliser(self):
        self.assertEqual(normaliser("  Mémoire  de fin d’études — AGRONOMIE "), "memoire de fin d etudes agronomie")

    def test_normaliser_vide(self):
        self.assertEqual(normaliser(None), "")
        self.assertEqual(normaliser("  « » "), "")
