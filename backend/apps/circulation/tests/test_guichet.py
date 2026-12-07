from datetime import timedelta

from django.test import TestCase
from django.urls import reverse

from apps.catalogue.models import Exemplaire, StatutExemplaire
from apps.common.services import ServiceError
from apps.circulation import guichet, services
from apps.circulation.models import Pret, Reservation, StatutReservation

from .fabriques import agent, aujourdhui, bibliothecaire, etudiant, ouvrage

URL = reverse("circulation:guichet")


class LectureDesCodesTests(TestCase):
    def test_normaliser_code(self):
        self.assertEqual(guichet.normaliser_code("  ex 000 0001\n"), "EX0000001")

    def test_identifier_lecteur_par_matricule_ou_nom(self):
        e = etudiant(sub="UDDM26001", nom_complet="Aïcha Issa")
        self.assertEqual(guichet.identifier_lecteur(" uddm26001 "), [e])
        self.assertEqual(guichet.identifier_lecteur("Issa"), [e])
        self.assertEqual(guichet.identifier_lecteur("Is"), [])
        self.assertEqual(guichet.identifier_lecteur("UDDM00000"), [])

    def test_identifier_exemplaire(self):
        _, (ex,) = ouvrage()
        self.assertEqual(guichet.identifier_exemplaire(f" {ex.code_barres.lower()} "), ex)
        for code, attendu in [("UDDM26001", "code_lecteur"), ("EX0000000", "exemplaire_inconnu"), ("", "exemplaire_inconnu")]:
            with self.subTest(code=code), self.assertRaises(ServiceError) as c:
                guichet.identifier_exemplaire(code)
            self.assertEqual(c.exception.code, attendu)
        with self.assertRaises(ServiceError) as c:
            guichet.identifier_lecteur(ex.code_barres)
        self.assertEqual(c.exception.code, "code_exemplaire")


class GuichetTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()
        self.client.force_login(self.b)
        self.lecteur = etudiant(sub="UDDM26001", nom_complet="Aïcha Issa")
        self.notice, (self.ex,) = ouvrage(titre="Hydrologie")

    def post(self, **donnees):
        return self.client.post(URL, donnees, follow=True)

    def test_guichet_reserve_au_personnel(self):
        self.client.force_login(etudiant())
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(URL).status_code, 302)

    def test_parcours_pret_en_deux_gestes(self):
        r = self.post(action="lecteur", code="UDDM26001")
        self.assertContains(r, "Aïcha Issa")
        self.assertContains(r, "0 prêt en cours sur 3")
        r = self.post(action="preter", code=self.ex.code_barres)
        self.assertContains(r, "Prêté")
        self.assertContains(r, "Hydrologie")
        pret = Pret.objects.get()
        self.assertEqual((pret.lecteur, pret.exemplaire), (self.lecteur, self.ex))
        # Le lecteur reste à l'écran pour enchaîner, jusqu'à « Lecteur suivant ».
        self.assertContains(r, "1 prêt en cours sur 3")
        r = self.post(action="suivant")
        self.assertNotContains(r, "Aïcha Issa")
        r = self.post(action="preter", code=self.ex.code_barres)
        self.assertContains(r, "Scannez d&#x27;abord la carte du lecteur")

    def test_parcours_retour_en_un_geste(self):
        services.preter(self.ex, self.lecteur, par=self.b)
        Pret.objects.update(echeance=aujourdhui() - timedelta(days=2))
        r = self.post(action="retour", code=self.ex.code_barres)
        self.assertContains(r, "Retour enregistré")
        self.assertContains(r, "2 jours de retard")
        self.assertContains(r, "suspendu jusqu&#x27;au")
        self.assertEqual(Exemplaire.objects.get(pk=self.ex.pk).statut, StatutExemplaire.DISPONIBLE)

    def test_guichet_codes_croises(self):
        cas = [
            ({"action": "lecteur", "code": self.ex.code_barres}, "code d&#x27;exemplaire"),
            ({"action": "lecteur", "code": "UDDM00000"}, "se connecte une fois"),
            ({"action": "retour", "code": "UDDM26001"}, "carte de lecteur"),
            ({"action": "retour", "code": "EX0000000"}, "inconnu"),
        ]
        for donnees, attendu in cas:
            with self.subTest(donnees):
                self.assertContains(self.post(**donnees), attendu)
        self.post(action="lecteur", code="UDDM26001")
        self.assertContains(self.post(action="preter", code="UDDM26001"), "carte de lecteur")
        self.assertFalse(Pret.objects.exists())
        # Espaces et minuscules de la douchette acceptés.
        self.post(action="preter", code=f"  {self.ex.code_barres.lower()} ")
        self.assertTrue(Pret.objects.exists())

    def test_matricule_chez_deux_fournisseurs_fait_choisir(self):
        a = agent(sub="UDDM26001", nom_complet="Moussa Garba")
        r = self.post(action="lecteur", code="UDDM26001")
        self.assertContains(r, "Aïcha Issa")
        self.assertContains(r, "Moussa Garba")
        self.assertContains(r, "Choisissez")
        r = self.post(action="choisir", lecteur=a.pk)
        self.post(action="preter", code=self.ex.code_barres)
        self.assertEqual(Pret.objects.get().lecteur, a)

    def test_lecteur_jamais_connecte(self):
        r = self.post(action="lecteur", code="UDDM99999")
        self.assertContains(r, "se connecte une fois")

    def test_refus_affiche_le_motif(self):
        self.lecteur.inscrit_annee_courante = False
        self.lecteur.save()
        r = self.post(action="lecteur", code="UDDM26001")
        self.assertContains(r, "Inscription à l&#x27;année courante requise.")
        r = self.post(action="preter", code=self.ex.code_barres)
        self.assertContains(r, "Inscription à l&#x27;année courante requise.")
        self.assertFalse(Pret.objects.exists())

    def test_retour_annonce_la_mise_de_cote(self):
        services.preter(self.ex, agent(), par=self.b)
        services.reserver(self.notice, self.lecteur, par=self.lecteur)
        r = self.post(action="retour", code=self.ex.code_barres)
        self.assertContains(r, "Mettre de côté pour Aïcha Issa")

    def test_renouveler_et_declarer_perdu_depuis_la_fiche(self):
        p = services.preter(self.ex, self.lecteur, par=self.b)
        self.post(action="lecteur", code="UDDM26001")
        r = self.post(action="renouveler", pret=p.pk)
        self.assertContains(r, "Renouvelé")
        r = self.post(action="perdu", pret=p.pk, motif="")
        self.assertContains(r, "motif")
        r = self.post(action="perdu", pret=p.pk, motif="Perdu au bus")
        self.assertContains(r, "perdu")
        self.assertEqual(Exemplaire.objects.get(pk=self.ex.pk).statut, StatutExemplaire.PERDU)

    def test_fiche_montre_mise_de_cote(self):
        services.preter(self.ex, agent(), par=self.b)
        services.reserver(self.notice, self.lecteur, par=self.lecteur)
        services.rendre(self.ex, par=self.b)
        r = self.post(action="lecteur", code="UDDM26001")
        self.assertContains(r, self.ex.code_barres)
        self.assertContains(r, "mis de côté")
        self.assertEqual(Reservation.objects.get().statut, StatutReservation.MISE_DE_COTE)


class LeverSuspensionTests(TestCase):
    def setUp(self):
        from apps.circulation.models import Suspension

        from .fabriques import admin_bu

        self.lecteur = etudiant(sub="UDDM26001", nom_complet="Aïcha Issa")
        self.suspension = Suspension.objects.create(
            lecteur=self.lecteur, debut=aujourdhui(), fin=aujourdhui() + timedelta(days=9), motif="Retard"
        )
        self.admin = admin_bu()

    def test_admin_bu_leve_la_suspension_depuis_la_fiche(self):
        self.client.force_login(self.admin)
        r = self.client.post(URL, {"action": "lecteur", "code": "UDDM26001"}, follow=True)
        self.assertContains(r, "Lever la suspension")
        r = self.client.post(URL, {"action": "lever", "suspension": self.suspension.pk, "motif": ""}, follow=True)
        self.assertContains(r, "motif")
        r = self.client.post(URL, {"action": "lever", "suspension": self.suspension.pk, "motif": "Erreur de saisie"}, follow=True)
        self.assertContains(r, "Suspension levée")
        self.suspension.refresh_from_db()
        self.assertIsNotNone(self.suspension.levee_le)

    def test_bibliothecaire_ne_leve_pas(self):
        self.client.force_login(bibliothecaire())
        r = self.client.post(URL, {"action": "lecteur", "code": "UDDM26001"}, follow=True)
        self.assertNotContains(r, "Lever la suspension")
        self.client.post(URL, {"action": "lever", "suspension": self.suspension.pk, "motif": "x"}, follow=True)
        self.suspension.refresh_from_db()
        self.assertIsNone(self.suspension.levee_le)
