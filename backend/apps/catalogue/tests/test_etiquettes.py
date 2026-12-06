import re

from django.test import TestCase
from django.urls import reverse

from apps.catalogue.etiquettes import ETIQUETTES_PAR_PAGE, planche_pdf
from apps.catalogue.models import StatutExemplaire
from apps.catalogue.services import ajouter_exemplaires, changer_statut, creer_notice

from .fabriques import bibliothecaire, etudiant, site_buc


def nombre_de_pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type /Page(?!s)", pdf))


class PlancheTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()
        self.n = creer_notice({"titre": "Hydrologie des bassins sahéliens et de leurs nappes", "cote": "551 ISS"}, auteurs=[], sujets=[], par=self.b)

    def exemplaires(self, nombre):
        return ajouter_exemplaires(self.n, nombre, site=site_buc(), par=self.b)

    def test_vingt_quatre_par_planche(self):
        self.assertEqual(ETIQUETTES_PAR_PAGE, 24)

    def test_planche_produit_un_pdf(self):
        pdf = planche_pdf(self.exemplaires(3))
        self.assertTrue(pdf.startswith(b"%PDF"))
        for texte in (b"EX0000001", b"EX0000003", b"551 ISS", b"BU UDDM"):
            self.assertIn(texte, pdf)

    def test_titre_tronque(self):
        pdf = planche_pdf(self.exemplaires(1))
        self.assertNotIn(b"leurs nappes", pdf)

    def test_une_page_si_tout_tient(self):
        self.assertEqual(nombre_de_pages(planche_pdf(self.exemplaires(24))), 1)

    def test_depart_decale_et_pages_multiples(self):
        self.assertEqual(nombre_de_pages(planche_pdf(self.exemplaires(30), depart=20)), 3)  # 5 + 24 + 1

    def test_depart_hors_bornes(self):
        (e,) = self.exemplaires(1)
        for depart in (0, 25):
            with self.assertRaises(ValueError):
                planche_pdf([e], depart=depart)

    def test_liste_vide(self):
        with self.assertRaises(ValueError):
            planche_pdf([])


class VueEtiquettesTests(TestCase):
    url = reverse("gestion:etiquettes")

    def setUp(self):
        self.b = bibliothecaire()
        self.client.force_login(self.b)
        self.n = creer_notice({"titre": "Hydrologie"}, auteurs=[], sujets=[], par=self.b)
        self.ex = ajouter_exemplaires(self.n, 3, site=site_buc(), par=self.b)

    def test_vue_etiquettes_par_notice(self):
        changer_statut(self.ex[1], StatutExemplaire.RETIRE, par=self.b)
        r = self.client.get(self.url, {"notice": self.n.pk, "depart": 5})
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertIn('inline; filename="etiquettes.pdf"', r["Content-Disposition"])
        self.assertIn(b"EX0000001", r.content)
        self.assertNotIn(b"EX0000002", r.content)

    def test_vue_etiquettes_par_liste_dans_l_ordre(self):
        ids = f"{self.ex[2].pk},{self.ex[0].pk}"
        contenu = self.client.get(self.url, {"exemplaires": ids}).content
        self.assertLess(contenu.index(b"EX0000003"), contenu.index(b"EX0000001"))

    def test_etiquettes_parametres_invalides(self):
        for params in (
            {"exemplaires": "abc"},
            {"exemplaires": "999999"},
            {"exemplaires": ""},
            {},
            {"notice": self.n.pk, "depart": 30},
            {"notice": self.n.pk, "depart": "x"},
            {"notice": "x"},
            {"notice": 999999},
            {"exemplaires": ",".join([str(self.ex[0].pk)] * 501)},
        ):
            r = self.client.get(self.url, params)
            self.assertEqual(r.status_code, 400, params)

    def test_etiquettes_reservees(self):
        self.client.force_login(etudiant())
        self.assertEqual(self.client.get(self.url, {"notice": self.n.pk}).status_code, 403)

    def test_bouton_sur_la_fiche(self):
        r = self.client.get(reverse("gestion:notice", args=[self.n.pk]))
        self.assertContains(r, self.url)
