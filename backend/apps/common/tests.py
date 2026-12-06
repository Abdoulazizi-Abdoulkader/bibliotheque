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
