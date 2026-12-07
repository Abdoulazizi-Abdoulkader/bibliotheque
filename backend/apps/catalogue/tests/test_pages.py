from django.test import TestCase
from django.urls import reverse

from apps.catalogue.models import StatutExemplaire
from apps.catalogue.services import creer_notice

from .fabriques import bibliothecaire, exemplaire


class PagesPubliquesTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()
        self.notice = creer_notice(
            {"titre": "Mémoire d'agronomie", "annee": 2020, "isbn": "9782070368228"},
            auteurs=["Issa, Aïcha"], sujets=["Agronomie"], par=self.b,
        )

    def test_pages_ouvertes_aux_anonymes(self):
        self.assertEqual(self.client.get(reverse("catalogue:recherche")).status_code, 200)
        self.assertEqual(self.client.get(reverse("catalogue:notice", args=[self.notice.pk])).status_code, 200)

    def test_recherche_affiche_le_resultat(self):
        r = self.client.get(reverse("catalogue:recherche"), {"q": "memoire"})
        self.assertContains(r, "Mémoire d&#x27;agronomie")
        self.assertContains(r, reverse("catalogue:notice", args=[self.notice.pk]))

    def test_notice_affiche_les_details_et_la_disponibilite(self):
        exemplaire(self.notice)
        exemplaire(self.notice, statut=StatutExemplaire.PRETE)
        r = self.client.get(reverse("catalogue:notice", args=[self.notice.pk]))
        self.assertContains(r, "Issa, Aïcha")
        self.assertContains(r, "9782070368228")
        self.assertContains(r, "BU centrale")
        self.assertContains(r, "1 disponible sur 2")

    def test_notice_sans_exemplaire(self):
        r = self.client.get(reverse("catalogue:notice", args=[self.notice.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Aucun exemplaire disponible")

    def test_notice_tous_retires(self):
        exemplaire(self.notice, statut=StatutExemplaire.RETIRE)
        self.assertContains(self.client.get(reverse("catalogue:notice", args=[self.notice.pk])), "Aucun exemplaire disponible")

    def test_sujet_renvoie_a_la_recherche(self):
        r = self.client.get(reverse("catalogue:notice", args=[self.notice.pk]))
        self.assertContains(r, f'{reverse("catalogue:recherche")}?q=Agronomie')

    def test_parametres_invalides_ignores(self):
        r = self.client.get(reverse("catalogue:recherche"), {"annee_min": "abc", "annee_max": "", "page": "zz", "type": "INCONNU"})
        self.assertEqual(r.status_code, 200)

    def test_notice_inexistante_404(self):
        self.assertEqual(self.client.get(reverse("catalogue:notice", args=[99999])).status_code, 404)

    def test_pagination_20(self):
        for i in range(24):
            creer_notice({"titre": f"Série {i:02d}"}, auteurs=[], sujets=[], par=self.b)
        p1 = self.client.get(reverse("catalogue:recherche"), {"q": "serie"})
        p2 = self.client.get(reverse("catalogue:recherche"), {"q": "serie", "page": 2})
        self.assertEqual(len(p1.context["page"].object_list), 20)
        self.assertEqual(len(p2.context["page"].object_list), 4)

    def test_pagination_conserve_les_filtres(self):
        for i in range(24):
            creer_notice({"titre": f"Série {i:02d}", "type_document": "THESE"}, auteurs=[], sujets=[], par=self.b)
        r = self.client.get(reverse("catalogue:recherche"), {"q": "serie", "type": "THESE"})
        self.assertContains(r, "type=THESE")
        self.assertContains(r, "page=2")
