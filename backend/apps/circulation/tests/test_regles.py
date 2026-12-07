from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.common.models import JournalActivite
from apps.common.services import ServiceError
from apps.circulation import services
from apps.circulation.models import Pret, RegleCirculation, Suspension
from apps.circulation.regles import motif_refus, regle_pour, suspendu_jusqua
from apps.comptes.models import Categorie

from .fabriques import admin_bu, agent, aujourdhui, bibliothecaire, etudiant, ouvrage


class ReglesParDefautTests(TestCase):
    def test_regles_par_defaut_de_la_spec(self):
        lignes = set(RegleCirculation.objects.values_list("categorie", "type_document", "max_prets", "duree_jours", "renouvellements"))
        self.assertEqual(lignes, {
            ("ETUDIANT", "", 3, 14, 1),
            ("ENSEIGNANT", "", 5, 30, 2),
            ("PAT", "", 5, 30, 2),
        })

    def test_regle_specifique_avant_generale(self):
        RegleCirculation.objects.create(categorie="ETUDIANT", type_document="THESE", max_prets=3, duree_jours=7, renouvellements=0)
        e = etudiant()
        self.assertEqual(regle_pour(e, "THESE").duree_jours, 7)
        self.assertEqual(regle_pour(e, "LIVRE").duree_jours, 14)
        self.assertIsNone(regle_pour(agent(categorie=Categorie.TECHNIQUE), "LIVRE"))


class MotifsTests(TestCase):
    def test_motifs_de_refus(self):
        cas = [
            ("inactif", etudiant(is_active=False), "désactivé"),
            ("technique", agent(categorie=Categorie.TECHNIQUE), "n'emprunte pas"),
            ("non inscrit", etudiant(inscrit=False), "Inscription à l'année courante requise."),
            ("périmé", etudiant(synchro_il_y_a=200), "Reconnectez-vous une fois pour mettre à jour votre inscription."),
        ]
        for nom, lecteur, attendu in cas:
            with self.subTest(nom):
                for pour in ("emprunter", "renouveler", "reserver"):
                    self.assertIn(attendu, motif_refus(lecteur, pour=pour))

        with self.subTest("suspendu"):
            e = etudiant()
            fin = aujourdhui() + timedelta(days=4)
            Suspension.objects.create(lecteur=e, debut=aujourdhui(), fin=fin, motif="Retard")
            self.assertEqual(motif_refus(e, pour="emprunter"), f"Suspendu jusqu'au {fin:%d/%m/%Y}.")

        with self.subTest("en retard"):
            e = etudiant()
            _, (ex,) = ouvrage()
            Pret.objects.create(exemplaire=ex, lecteur=e, echeance=aujourdhui() - timedelta(days=1))
            self.assertEqual(motif_refus(e, pour="emprunter"), "Rendez d'abord les documents en retard.")

        with self.subTest("ordre : non inscrit avant suspendu"):
            e = etudiant(inscrit=False)
            Suspension.objects.create(lecteur=e, debut=aujourdhui(), fin=aujourdhui(), motif="Retard")
            self.assertEqual(motif_refus(e, pour="emprunter"), "Inscription à l'année courante requise.")

        with self.subTest("en règle"):
            self.assertIsNone(motif_refus(etudiant(), pour="emprunter"))
            self.assertIsNone(motif_refus(agent(categorie=Categorie.PAT), pour="reserver"))

    def test_pour_inconnu(self):
        with self.assertRaises(ValueError):
            motif_refus(etudiant(), pour="voler")

    def test_etudiant_perime_refuse(self):
        self.assertIsNotNone(motif_refus(etudiant(synchro_il_y_a=121), pour="emprunter"))
        self.assertIsNone(motif_refus(etudiant(synchro_il_y_a=119), pour="emprunter"))
        self.assertIsNone(motif_refus(agent(synchro_il_y_a=400), pour="emprunter"))
        jamais = etudiant()
        jamais.derniere_synchro = None
        self.assertIsNotNone(motif_refus(jamais, pour="emprunter"))

    @override_settings(CIRCULATION_FRAICHEUR_JOURS=30)
    def test_fraicheur_reglable(self):
        self.assertIsNotNone(motif_refus(etudiant(synchro_il_y_a=31), pour="emprunter"))

    def test_suspension_levee_ne_compte_plus(self):
        e = etudiant()
        s = Suspension.objects.create(lecteur=e, debut=aujourdhui(), fin=aujourdhui() + timedelta(days=9), motif="Retard")
        self.assertEqual(suspendu_jusqua(e), s.fin)
        s.levee_le = timezone.now()
        s.save()
        self.assertIsNone(suspendu_jusqua(e))
        self.assertIsNone(motif_refus(e, pour="emprunter"))

    def test_suspension_terminee_ne_compte_plus(self):
        e = etudiant()
        Suspension.objects.create(lecteur=e, debut=aujourdhui() - timedelta(days=5), fin=aujourdhui() - timedelta(days=1), motif="Retard")
        self.assertIsNone(suspendu_jusqua(e))
        # Le dernier jour de suspension compte encore.
        Suspension.objects.create(lecteur=e, debut=aujourdhui() - timedelta(days=5), fin=aujourdhui(), motif="Retard")
        self.assertEqual(suspendu_jusqua(e), aujourdhui())


class EcranReglesTests(TestCase):
    url = reverse("circulation:regles")

    def test_regles_editables_par_admin_bu_seulement(self):
        self.client.force_login(bibliothecaire())
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_login(etudiant())
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(admin_bu())
        r = self.client.get(self.url)
        self.assertContains(r, "Étudiant")
        r = self.client.post(self.url, {"categorie": "ETUDIANT", "type_document": "", "max_prets": 4, "duree_jours": 21, "renouvellements": 1}, follow=True)
        self.assertContains(r, "Règle enregistrée")
        self.assertEqual(RegleCirculation.objects.get(categorie="ETUDIANT", type_document="").max_prets, 4)

    def test_ajout_et_suppression_d_une_regle_par_type(self):
        a = admin_bu()
        self.client.force_login(a)
        self.client.post(self.url, {"categorie": "ETUDIANT", "type_document": "THESE", "max_prets": 3, "duree_jours": 7, "renouvellements": 0})
        r = RegleCirculation.objects.get(type_document="THESE")
        self.client.post(self.url, {"action": "supprimer", "regle": r.pk})
        self.assertFalse(RegleCirculation.objects.filter(type_document="THESE").exists())

    def test_regle_generale_non_supprimable(self):
        with self.assertRaises(ServiceError) as c:
            services.supprimer_regle(RegleCirculation.objects.get(categorie="PAT"), par=admin_bu())
        self.assertEqual(c.exception.code, "regle_generale")

    def test_valeurs_de_regle_bornees(self):
        a = admin_bu()
        base = {"max_prets": 3, "duree_jours": 14, "renouvellements": 1}
        for champ, valeur in [("max_prets", 0), ("max_prets", 51), ("duree_jours", 0), ("duree_jours", 366), ("renouvellements", 11), ("renouvellements", -1)]:
            with self.subTest(champ=champ, valeur=valeur):
                with self.assertRaises(ServiceError) as c:
                    services.enregistrer_regle("ETUDIANT", "", **{**base, champ: valeur}, par=a)
                self.assertEqual(c.exception.code, "valeur_hors_bornes")
        with self.assertRaises(ServiceError) as c:
            services.enregistrer_regle("TECHNIQUE", "", **base, par=a)
        self.assertEqual(c.exception.code, "categorie_inconnue")
        with self.assertRaises(ServiceError) as c:
            services.enregistrer_regle("ETUDIANT", "ROMAN", **base, par=a)
        self.assertEqual(c.exception.code, "type_inconnu")
        with self.assertRaises(ServiceError) as c:
            services.enregistrer_regle("ETUDIANT", "", **base, par=bibliothecaire())
        self.assertEqual(c.exception.code, "interdit")

    def test_enregistrement_journalise(self):
        services.enregistrer_regle("PAT", "", max_prets=6, duree_jours=30, renouvellements=2, par=admin_bu())
        self.assertTrue(JournalActivite.objects.filter(action="regle_circulation").exists())
