from django.test import TestCase
from django.utils import timezone

from apps.common.models import JournalActivite
from apps.common.services import ServiceError
from apps.catalogue.models import Auteur, Site, StatutExemplaire
from apps.catalogue.services import ajouter_exemplaires, changer_statut, creer_notice, modifier_notice

from .fabriques import bibliothecaire, etudiant, site_buc


class NoticeServicesTests(TestCase):
    def setUp(self):
        self.biblio = bibliothecaire()

    def creer(self, donnees=None, auteurs=(), sujets=()):
        return creer_notice(donnees or {"titre": "Agronomie sahélienne"}, auteurs=list(auteurs), sujets=list(sujets), par=self.biblio)

    def test_creer_notice_avec_auteurs_ordonnes_et_sujets(self):
        n = self.creer({"titre": "Agronomie sahélienne", "annee": 2019}, ["Issa, Aïcha", "Garba, Moussa"], ["Agronomie", "Sahel"])
        self.assertEqual([a.nom for a in n.auteurs_ordonnes()], ["Issa, Aïcha", "Garba, Moussa"])
        self.assertEqual(sorted(s.libelle for s in n.sujets.all()), ["Agronomie", "Sahel"])
        self.assertIn("agronomie sahelienne", n.texte_recherche)
        self.assertIn("issa", n.texte_recherche)
        self.assertEqual(JournalActivite.objects.filter(action="notice_creee").count(), 1)

    def test_auteur_existant_reutilise(self):
        self.creer(auteurs=["Issa, Aïcha"])
        n = self.creer(auteurs=["ISSA, Aicha"])
        self.assertEqual(Auteur.objects.count(), 1)
        self.assertEqual(n.auteurs_ordonnes()[0].nom, "Issa, Aïcha")

    def test_entrees_vides_et_doublons_ignores(self):
        n = self.creer(auteurs=["  ", "Issa, Aïcha", "issa, aicha", ""], sujets=["", "Eau", "eau"])
        self.assertEqual(len(n.auteurs_ordonnes()), 1)
        self.assertEqual(n.sujets.count(), 1)

    def test_titre_requis(self):
        with self.assertRaises(ServiceError) as c:
            self.creer({"titre": "   "})
        self.assertEqual(c.exception.code, "titre_requis")

    def test_isbn_invalide(self):
        with self.assertRaises(ServiceError) as c:
            self.creer({"titre": "X", "isbn": "978-2-07-036822-9"})
        self.assertEqual(c.exception.code, "isbn_invalide")

    def test_isbn_valide_stocke_sans_tirets(self):
        self.assertEqual(self.creer({"titre": "X", "isbn": "978-2-07-036822-8"}).isbn, "9782070368228")

    def test_annee_invalide(self):
        for annee in (1200, timezone.now().year + 2):
            with self.assertRaises(ServiceError) as c:
                self.creer({"titre": "X", "annee": annee})
            self.assertEqual(c.exception.code, "annee_invalide")

    def test_modifier_remplace_auteurs(self):
        n = self.creer(auteurs=["Issa, Aïcha"], sujets=["Eau"])
        n = modifier_notice(n, {"titre": "Hydrologie"}, auteurs=["Garba, Moussa"], sujets=[], par=self.biblio)
        self.assertEqual([a.nom for a in n.auteurs_ordonnes()], ["Garba, Moussa"])
        self.assertEqual(n.sujets.count(), 0)
        self.assertIn("hydrologie", n.texte_recherche)
        self.assertNotIn("issa", n.texte_recherche)

    def test_lecteur_sans_droit_refuse(self):
        with self.assertRaises(ServiceError) as c:
            creer_notice({"titre": "X"}, auteurs=[], sujets=[], par=etudiant())
        self.assertEqual(c.exception.code, "interdit")


class ExemplairesServicesTests(TestCase):
    def setUp(self):
        self.biblio = bibliothecaire()
        self.notice = creer_notice({"titre": "Hydrologie"}, auteurs=[], sujets=[], par=self.biblio)
        self.buc = site_buc()

    def test_codes_en_serie_sans_trou_ni_doublon(self):
        a = ajouter_exemplaires(self.notice, 3, site=self.buc, par=self.biblio)
        b = ajouter_exemplaires(self.notice, 2, site=self.buc, par=self.biblio)
        self.assertEqual([e.code_barres for e in a + b], ["EX0000001", "EX0000002", "EX0000003", "EX0000004", "EX0000005"])
        self.assertTrue(all(e.statut == StatutExemplaire.DISPONIBLE for e in a + b))

    def test_cote_des_exemplaires(self):
        (e,) = ajouter_exemplaires(self.notice, 1, site=self.buc, cote="551 ISS", par=self.biblio)
        self.assertEqual(e.cote, "551 ISS")

    def test_nombre_invalide(self):
        for nombre in (0, 201):
            with self.assertRaises(ServiceError) as c:
                ajouter_exemplaires(self.notice, nombre, site=self.buc, par=self.biblio)
            self.assertEqual(c.exception.code, "nombre_invalide")

    def test_site_inactif(self):
        ferme = Site.objects.create(code="OLD", libelle="Ancienne salle", actif=False)
        with self.assertRaises(ServiceError) as c:
            ajouter_exemplaires(self.notice, 1, site=ferme, par=self.biblio)
        self.assertEqual(c.exception.code, "site_inactif")

    def test_journal_des_exemplaires(self):
        ajouter_exemplaires(self.notice, 2, site=self.buc, par=self.biblio)
        ligne = JournalActivite.objects.get(action="exemplaires_ajoutes")
        self.assertIn("EX0000001", ligne.details)
        self.assertIn("EX0000002", ligne.details)

    def test_statut_pret_interdit_ici(self):
        (e,) = ajouter_exemplaires(self.notice, 1, site=self.buc, par=self.biblio)
        for statut in (StatutExemplaire.PRETE, StatutExemplaire.RESERVE):
            with self.assertRaises(ServiceError) as c:
                changer_statut(e, statut, par=self.biblio)
            self.assertEqual(c.exception.code, "statut_reserve_a_la_circulation")

    def test_statut_inconnu(self):
        (e,) = ajouter_exemplaires(self.notice, 1, site=self.buc, par=self.biblio)
        with self.assertRaises(ServiceError) as c:
            changer_statut(e, "VOLE", par=self.biblio)
        self.assertEqual(c.exception.code, "statut_inconnu")

    def test_exemplaire_prete_intouchable(self):
        (e,) = ajouter_exemplaires(self.notice, 1, site=self.buc, par=self.biblio)
        e.statut = StatutExemplaire.PRETE
        e.save()
        with self.assertRaises(ServiceError) as c:
            changer_statut(e, StatutExemplaire.RETIRE, par=self.biblio)
        self.assertEqual(c.exception.code, "exemplaire_en_circulation")

    def test_retirer_un_exemplaire(self):
        (e,) = ajouter_exemplaires(self.notice, 1, site=self.buc, par=self.biblio)
        changer_statut(e, StatutExemplaire.RETIRE, par=self.biblio, motif="Pages arrachées")
        e.refresh_from_db()
        self.assertEqual(e.statut, StatutExemplaire.RETIRE)
        ligne = JournalActivite.objects.get(action="statut_exemplaire")
        self.assertIn("Pages arrachées", ligne.details)
        self.assertIn("DISPONIBLE", ligne.details)

    def test_lecteur_sans_droit_refuse(self):
        (e,) = ajouter_exemplaires(self.notice, 1, site=self.buc, par=self.biblio)
        intrus = etudiant()
        for appel in (
            lambda: ajouter_exemplaires(self.notice, 1, site=self.buc, par=intrus),
            lambda: changer_statut(e, StatutExemplaire.RETIRE, par=intrus),
            lambda: modifier_notice(self.notice, {"titre": "X"}, auteurs=[], sujets=[], par=intrus),
        ):
            with self.assertRaises(ServiceError) as c:
                appel()
            self.assertEqual(c.exception.code, "interdit")
