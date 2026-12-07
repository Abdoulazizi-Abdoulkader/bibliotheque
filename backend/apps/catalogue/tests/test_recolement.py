"""Récolement par site : pointage à la douchette, bilan, clôture (lot 6d, tâche 3)."""

from django.test import TestCase
from django.urls import reverse
from django.utils.html import escape
from django.utils import timezone

from apps.catalogue import recolement
from apps.catalogue.models import Exemplaire, PointageRecolement, Recolement, Site, StatutExemplaire as S
from apps.catalogue.signaux import exemplaires_en_rayon
from apps.common.models import JournalActivite
from apps.common.services import ServiceError

from .fabriques import admin_bu, bibliothecaire, exemplaire, notice, site_buc


class Base(TestCase):
    def setUp(self):
        self.admin, self.biblio = admin_bu(), bibliothecaire()
        self.site = site_buc()
        self.autre = Site.objects.create(code="FSA", libelle="Bibliothèque de la FSA")
        self.n = notice(titre="Algèbre")
        self.ex = {c: exemplaire(self.n, code_barres=c) for c in ("EX0000001", "EX0000002", "EX0000003")}
        self.r = recolement.ouvrir(self.site, par=self.admin)

    def statut(self, code):
        return Exemplaire.objects.get(code_barres=code).statut


class OuvrirEtPointerTests(Base):
    def test_ouvrir_une_seule_campagne_par_site(self):
        with self.assertRaises(ServiceError) as e:
            recolement.ouvrir(self.site, par=self.admin)
        self.assertEqual(e.exception.code, "recolement_deja_ouvert")
        recolement.ouvrir(self.autre, par=self.admin)
        recolement.cloturer(self.r, par=self.admin, declarer_perdus=False)
        recolement.ouvrir(self.site, par=self.admin)
        self.assertEqual(Recolement.objects.filter(site=self.site).count(), 2)
        self.assertTrue(JournalActivite.objects.filter(action="recolement_ouvert").exists())

    def test_pointage(self):
        r = recolement.pointer(self.r, "EX0000001", par=self.biblio)
        self.assertEqual((r["statut"], r["exemplaire"]), ("vu", self.ex["EX0000001"]))
        self.assertIn("Algèbre", r["message"])
        self.assertEqual(recolement.pointer(self.r, "ex000 0001 ", par=self.biblio)["statut"], "deja_vu")
        ailleurs = exemplaire(self.n, code_barres="EX0000009", site=self.autre)
        r = recolement.pointer(self.r, "EX0000009", par=self.biblio)
        self.assertEqual((r["statut"], r["exemplaire"]), ("autre_site", ailleurs))
        self.assertIn("FSA", r["message"])
        r = recolement.pointer(self.r, "EX9999999", par=self.biblio)
        self.assertEqual((r["statut"], r["exemplaire"]), ("inconnu", None))
        self.assertIn("EX9999999", r["message"])
        self.assertEqual(recolement.pointer(self.r, "   ", par=self.biblio)["statut"], "inconnu")
        self.assertEqual(PointageRecolement.objects.count(), 1)

    def test_perdu_retrouve_remis_en_rayon(self):
        Exemplaire.objects.filter(code_barres="EX0000002").update(statut=S.PERDU)
        recus = []
        recepteur = lambda sender, exemplaires, **kw: recus.extend(exemplaires)
        exemplaires_en_rayon.connect(recepteur)
        self.addCleanup(exemplaires_en_rayon.disconnect, recepteur)
        r = recolement.pointer(self.r, "EX0000002", par=self.biblio)
        self.assertEqual(r["statut"], "retrouve")
        self.assertEqual(self.statut("EX0000002"), S.DISPONIBLE)
        self.assertEqual([e.code_barres for e in recus], ["EX0000002"])
        self.assertTrue(PointageRecolement.objects.filter(exemplaire__code_barres="EX0000002").exists())


class BilanEtClotureTests(Base):
    def setUp(self):
        super().setUp()
        self.prete = exemplaire(self.n, code_barres="EX0000004", statut=S.PRETE)
        self.reserve = exemplaire(self.n, code_barres="EX0000005", statut=S.RESERVE)
        self.reparation = exemplaire(self.n, code_barres="EX0000006", statut=S.EN_REPARATION)
        exemplaire(self.n, code_barres="EX0000007", statut=S.RETIRE)
        exemplaire(self.n, code_barres="EX0000008", site=self.autre)
        recolement.pointer(self.r, "EX0000001", par=self.biblio)

    def test_bilan_et_manquants(self):
        b = recolement.bilan(self.r)
        self.assertEqual((b["vus"], b["presents_en_circulation"], b["en_reparation"], b["total"]), (1, 2, 1, 6))
        self.assertEqual([e.code_barres for e in b["manquants"]], ["EX0000002", "EX0000003"])

    def test_prete_jamais_manquant(self):
        recolement.cloturer(self.r, par=self.admin, declarer_perdus=True)
        self.assertEqual(self.statut("EX0000004"), S.PRETE)
        self.assertEqual(self.statut("EX0000005"), S.RESERVE)
        self.assertEqual(self.statut("EX0000006"), S.EN_REPARATION)

    def test_cloture_declare_perdus(self):
        b = recolement.cloturer(self.r, par=self.admin, declarer_perdus=True)
        self.assertEqual(len(b["manquants"]), 2)
        self.assertEqual((self.statut("EX0000002"), self.statut("EX0000003"), self.statut("EX0000001")), (S.PERDU, S.PERDU, S.DISPONIBLE))
        self.r.refresh_from_db()
        self.assertIsNotNone(self.r.clos_le)
        self.assertEqual(self.r.clos_par, self.admin)
        self.assertTrue(self.r.manquants_declares_perdus)
        jour = timezone.localdate().strftime("%d/%m/%Y")
        self.assertTrue(JournalActivite.objects.filter(action="statut_exemplaire", details__contains=f"Récolement du {jour}").exists())
        self.assertEqual([m["code_barres"] for m in self.r.bilan_cloture["manquants"]], ["EX0000002", "EX0000003"])
        self.assertTrue(JournalActivite.objects.filter(action="recolement_clos").exists())

    def test_cloture_sans_declarer(self):
        recolement.cloturer(self.r, par=self.admin, declarer_perdus=False)
        self.assertEqual(self.statut("EX0000002"), S.DISPONIBLE)
        self.r.refresh_from_db()
        self.assertFalse(self.r.manquants_declares_perdus)

    def test_cloture_unique(self):
        recolement.cloturer(self.r, par=self.admin, declarer_perdus=False)
        for action in (
            lambda: recolement.cloturer(self.r, par=self.admin, declarer_perdus=True),
            lambda: recolement.pointer(self.r, "EX0000002", par=self.biblio),
        ):
            with self.assertRaises(ServiceError) as e:
                action()
            self.assertEqual(e.exception.code, "recolement_clos")
        self.assertEqual(self.statut("EX0000002"), S.DISPONIBLE)
        self.assertEqual(JournalActivite.objects.filter(action="recolement_clos").count(), 1)

    def test_bilan_pdf(self):
        self.assertTrue(recolement.bilan_pdf(self.r).startswith(b"%PDF"))
        recolement.cloturer(self.r, par=self.admin, declarer_perdus=True)
        self.r.refresh_from_db()
        self.assertTrue(recolement.bilan_pdf(self.r).startswith(b"%PDF"))

    def test_droits(self):
        with self.assertRaises(ServiceError):
            recolement.ouvrir(self.autre, par=self.biblio)
        with self.assertRaises(ServiceError):
            recolement.cloturer(self.r, par=self.biblio, declarer_perdus=True)
        self.assertEqual(recolement.pointer(self.r, "EX0000002", par=self.biblio)["statut"], "vu")


class EcranTests(Base):
    def test_ecran_pointage_douchette(self):
        self.client.force_login(self.biblio)
        url = reverse("gestion:recolement", args=[self.r.pk])
        r = self.client.get(url)
        self.assertContains(r, "data-guichet")
        self.assertContains(r, 'autofocus')
        r = self.client.post(url, {"action": "pointer", "code": "EX0000001"})
        self.assertContains(r, "Algèbre")
        self.assertEqual(PointageRecolement.objects.count(), 1)
        r = self.client.post(url, {"action": "pointer", "code": "EX9999999"})
        self.assertContains(r, "Code inconnu")
        self.assertEqual(self.client.get(reverse("gestion:recolement_pdf", args=[self.r.pk]))["Content-Type"], "application/pdf")
        r = self.client.post(url, {"action": "cloturer", "declarer_perdus": "on"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, escape("Réservé au chef de la bibliothèque"))
        self.r.refresh_from_db()
        self.assertIsNone(self.r.clos_le)

    def test_ecrans_admin(self):
        self.client.force_login(self.admin)
        liste = reverse("gestion:recolements")
        self.assertContains(self.client.get(liste), "Bibliothèque de la FSA")
        r = self.client.post(liste, {"site": self.autre.pk})
        nouveau = Recolement.objects.get(site=self.autre)
        self.assertRedirects(r, reverse("gestion:recolement", args=[nouveau.pk]))
        r = self.client.post(reverse("gestion:recolement", args=[self.r.pk]), {"action": "cloturer", "declarer_perdus": "on"})
        self.assertRedirects(r, reverse("gestion:recolement", args=[self.r.pk]))
        self.assertEqual(self.statut("EX0000002"), S.PERDU)


class MouvementsPendantLaCampagneTests(Base):
    """Revue finale n° 1 : ce qui revient en rayon pendant la campagne n'est jamais manquant."""

    def test_rendu_pendant_la_campagne_jamais_perdu(self):
        from apps.circulation import services as circulation
        from apps.circulation.tests.fabriques import etudiant as lecteur_inscrit

        from apps.catalogue.models import Compteur

        Compteur.objects.update_or_create(nom="exemplaire", defaults={"valeur": 5000})
        ex = self.ex["EX0000003"]
        pret = circulation.preter(ex, lecteur_inscrit(), par=self.biblio)
        circulation.rendre(pret.exemplaire, par=self.biblio)
        ajoute = services_catalogue().ajouter_exemplaires(self.n, 1, site=self.site, par=self.biblio)[0]
        Exemplaire.objects.filter(code_barres="EX0000002").update(statut=S.EN_REPARATION)
        services_catalogue().changer_statut(self.ex["EX0000002"], S.DISPONIBLE, par=self.biblio)
        b = recolement.cloturer(self.r, par=self.admin, declarer_perdus=True)
        self.assertEqual([e.code_barres for e in b["manquants"]], ["EX0000001"])
        for code in ("EX0000002", "EX0000003", ajoute.code_barres):
            self.assertEqual(self.statut(code), S.DISPONIBLE, code)

    def test_ecran_ne_charge_que_200_manquants(self):
        from apps.catalogue.tests.fabriques import exemplaire as fabrique

        for i in range(250):
            fabrique(self.n, code_barres=f"EM{i:07d}")
        b = recolement.bilan(self.r, limite=200)
        self.assertEqual((len(b["manquants"]), b["nb_manquants"]), (200, 253))
        r = self.client
        r.force_login(self.biblio)
        self.assertContains(r.get(reverse("gestion:recolement", args=[self.r.pk])), "Manquants : 253")


def services_catalogue():
    from apps.catalogue import services

    return services
