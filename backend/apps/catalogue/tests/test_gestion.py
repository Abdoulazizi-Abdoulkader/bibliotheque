from django.test import TestCase
from django.urls import reverse

from apps.catalogue.models import Exemplaire, Notice, Site, StatutExemplaire
from apps.catalogue.services import ajouter_exemplaires, creer_notice

from .fabriques import admin_bu, bibliothecaire, etudiant, site_buc

SAISIE = {
    "titre": "Hydrologie",
    "auteurs": "Issa, Aïcha\r\nGarba, Moussa",
    "sujets": "Eau",
    "type_document": "LIVRE",
    "langue": "Français",
    "nombre_exemplaires": 3,
}


class AccesTests(TestCase):
    def test_gestion_reservee(self):
        url = reverse("gestion:accueil")
        self.assertRedirects(self.client.get(url), f"{reverse('comptes:connexion')}?next={url}", fetch_redirect_response=False)
        self.client.force_login(etudiant())
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(bibliothecaire())
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_lien_gestion_dans_l_entete(self):
        self.client.force_login(bibliothecaire())
        self.assertContains(self.client.get(reverse("accueil")), reverse("gestion:accueil"))
        self.client.force_login(etudiant())
        self.assertNotContains(self.client.get(reverse("accueil")), reverse("gestion:accueil"))


class SaisieTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()
        self.client.force_login(self.b)
        self.url = reverse("gestion:notice_nouvelle")

    def test_formulaire_s_affiche_avec_la_bu_par_defaut(self):
        r = self.client.get(self.url)
        self.assertContains(r, "BU centrale")
        self.assertEqual(r.context["form"]["site"].value(), site_buc().pk)

    def test_saisie_rapide_cree_notice_et_exemplaires(self):
        r = self.client.post(self.url, {**SAISIE, "site": site_buc().pk})
        n = Notice.objects.get()
        self.assertRedirects(r, reverse("gestion:notice", args=[n.pk]), fetch_redirect_response=False)
        self.assertEqual(n.exemplaires.count(), 3)
        self.assertEqual([a.nom for a in n.auteurs_ordonnes()], ["Issa, Aïcha", "Garba, Moussa"])
        self.assertContains(self.client.get(r["Location"]), "EX0000001 à EX0000003")

    def test_saisie_isbn_faux_n_ecrit_rien(self):
        r = self.client.post(self.url, {**SAISIE, "isbn": "978-2-07-036822-9", "site": site_buc().pk})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "ISBN invalide")
        self.assertEqual(Notice.objects.count(), 0)

    def test_saisie_site_ferme_n_ecrit_rien(self):
        ferme = Site.objects.create(code="OLD", libelle="Ancienne salle", actif=False)
        r = self.client.post(self.url, {**SAISIE, "site": ferme.pk})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((Notice.objects.count(), Exemplaire.objects.count()), (0, 0))

    def test_saisie_sans_exemplaire(self):
        self.client.post(self.url, {**SAISIE, "nombre_exemplaires": 0, "site": site_buc().pk})
        self.assertEqual(Notice.objects.get().exemplaires.count(), 0)


class FicheTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()
        self.client.force_login(self.b)
        self.n = creer_notice({"titre": "Hydrologie"}, auteurs=["Issa, Aïcha"], sujets=["Eau"], par=self.b)
        (self.e,) = ajouter_exemplaires(self.n, 1, site=site_buc(), par=self.b)
        self.url = reverse("gestion:notice", args=[self.n.pk])

    def test_fiche_liste_les_exemplaires(self):
        self.assertContains(self.client.get(self.url), "EX0000001")

    def test_ajouter_des_exemplaires(self):
        self.client.post(self.url, {"action": "ajouter", "nombre": 2, "site": site_buc().pk, "cote": "551"})
        self.assertEqual(self.n.exemplaires.count(), 3)

    def test_changer_statut_depuis_la_fiche(self):
        self.client.post(self.url, {"action": "statut", "exemplaire": self.e.pk, "statut": "RETIRE", "motif": "Abîmé"})
        self.e.refresh_from_db()
        self.assertEqual(self.e.statut, StatutExemplaire.RETIRE)

    def test_statut_prete_absent_du_formulaire(self):
        r = self.client.post(self.url, {"action": "statut", "exemplaire": self.e.pk, "statut": "PRETE"}, follow=True)
        self.e.refresh_from_db()
        self.assertEqual(self.e.statut, StatutExemplaire.DISPONIBLE)
        self.assertContains(r, "Demande invalide")
        self.assertNotContains(r, 'value="PRETE"')

    def test_exemplaire_d_une_autre_notice_refuse(self):
        autre = creer_notice({"titre": "Autre"}, auteurs=[], sujets=[], par=self.b)
        (e2,) = ajouter_exemplaires(autre, 1, site=site_buc(), par=self.b)
        self.client.post(self.url, {"action": "statut", "exemplaire": e2.pk, "statut": "RETIRE"})
        e2.refresh_from_db()
        self.assertEqual(e2.statut, StatutExemplaire.DISPONIBLE)

    def test_modifier_notice(self):
        url = reverse("gestion:notice_modifier", args=[self.n.pk])
        r = self.client.get(url)
        self.assertContains(r, "Issa, Aïcha")
        self.client.post(url, {"titre": "Hydrologie appliquée", "auteurs": "Garba, Moussa", "sujets": "", "type_document": "LIVRE", "langue": "Français"})
        self.n.refresh_from_db()
        self.assertEqual(self.n.titre, "Hydrologie appliquée")
        self.assertEqual([a.nom for a in self.n.auteurs_ordonnes()], ["Garba, Moussa"])


class SitesTests(TestCase):
    url = reverse("gestion:sites")

    def test_sites_reserves_admin_bu(self):
        self.client.force_login(bibliothecaire())
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_admin_cree_un_site(self):
        self.client.force_login(admin_bu())
        self.client.post(self.url, {"action": "creer", "code": "bufsa", "libelle": "Bibliothèque FSA"})
        self.assertTrue(Site.objects.filter(code="BUFSA", libelle="Bibliothèque FSA").exists())

    def test_code_existant_refuse(self):
        self.client.force_login(admin_bu())
        r = self.client.post(self.url, {"action": "creer", "code": "BUC", "libelle": "Doublon"}, follow=True)
        self.assertContains(r, "existe déjà")
        self.assertEqual(Site.objects.filter(code="BUC").count(), 1)

    def test_admin_ferme_puis_rouvre_un_site(self):
        self.client.force_login(admin_bu())
        buc = site_buc()
        self.client.post(self.url, {"action": "basculer", "site": buc.pk})
        buc.refresh_from_db()
        self.assertFalse(buc.actif)
        self.client.post(self.url, {"action": "basculer", "site": buc.pk})
        buc.refresh_from_db()
        self.assertTrue(buc.actif)
