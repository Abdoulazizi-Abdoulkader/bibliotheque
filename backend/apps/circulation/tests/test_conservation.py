"""Anonymisation des prêts et conservation du journal (décisions 1 et 2 du lot 6b)."""

from datetime import date, datetime, timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from apps.circulation import conservation, services
from apps.circulation.models import Pret, Reservation, StatutReservation, Suspension
from apps.common.models import JournalActivite
from apps.statistiques import calculs

from .fabriques import bibliothecaire, etudiant, ouvrage

JOUR = date(2026, 12, 6)


def instant(jour: date) -> datetime:
    return timezone.make_aware(datetime(jour.year, jour.month, jour.day, 10))


class AnonymisationTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()
        self.e = etudiant(entite_libelle="Faculté des sciences")

    def pret_rendu(self, rendu: date, titre="Hydrologie"):
        _, (ex,) = ouvrage(titre=titre)
        p = services.preter(ex, self.e, par=self.b)
        services.rendre(ex, par=self.b)
        Pret.objects.filter(pk=p.pk).update(date_pret=instant(rendu - timedelta(days=10)), date_retour=instant(rendu), echeance=rendu)
        return p

    def test_pret_rendu_depuis_plus_de_12_mois_anonymise(self):
        p = self.pret_rendu(date(2025, 12, 5))
        bilan = conservation.anonymiser(JOUR)
        self.assertEqual(bilan["prets"], 1)
        p.refresh_from_db()
        self.assertIsNone(p.lecteur)
        self.assertEqual((p.categorie_lecteur, p.entite_libelle), ("ETUDIANT", "Faculté des sciences"))
        self.assertEqual(p.prete_par, self.b)

    def test_ce_qui_n_est_pas_anonymise(self):
        recent = self.pret_rendu(date(2026, 1, 6))  # 11 mois
        litige = self.pret_rendu(date(2025, 1, 1))
        _, (ex,) = ouvrage()
        en_cours = services.preter(ex, self.e, par=self.b)
        Pret.objects.filter(pk=en_cours.pk).update(date_pret=instant(date(2024, 1, 1)), echeance=date(2024, 1, 15))
        Suspension.objects.create(lecteur=self.e, debut=date(2025, 1, 1), fin=date(2027, 1, 1), motif="Retard", pret=litige)
        self.assertEqual(conservation.anonymiser(JOUR)["prets"], 0)
        for p in (recent, en_cours, litige):
            p.refresh_from_db()
            self.assertEqual(p.lecteur, self.e)

    def test_reservations_et_suspensions_anciennes_supprimees(self):
        n, _ = ouvrage()
        vieille = Reservation.objects.create(notice=n, lecteur=self.e, statut=StatutReservation.HONOREE, creee_le=instant(date(2025, 11, 1)))
        active = Reservation.objects.create(notice=ouvrage()[0], lecteur=self.e, creee_le=instant(date(2025, 11, 1)))
        recente = Reservation.objects.create(notice=ouvrage()[0], lecteur=self.e, statut=StatutReservation.ANNULEE, creee_le=instant(date(2026, 3, 1)))
        ancienne = Suspension.objects.create(lecteur=self.e, debut=date(2025, 10, 1), fin=date(2025, 11, 1), motif="Retard")
        levee = Suspension.objects.create(lecteur=self.e, debut=date(2025, 10, 1), fin=date(2026, 6, 1), motif="Retard",
                                          levee_le=instant(date(2025, 11, 2)))
        en_cours = Suspension.objects.create(lecteur=self.e, debut=date(2025, 10, 1), fin=date(2026, 12, 20), motif="Retard")
        bilan = conservation.anonymiser(JOUR)
        self.assertEqual((bilan["reservations"], bilan["suspensions"]), (1, 2))
        self.assertEqual(set(Reservation.objects.filter(lecteur__isnull=False).values_list("pk", flat=True)), {active.pk, recente.pk})
        vieille.refresh_from_db()
        self.assertEqual((vieille.lecteur, vieille.statut), (None, StatutReservation.HONOREE))
        self.assertEqual(list(Suspension.objects.values_list("pk", flat=True)), [en_cours.pk])
        self.assertFalse(Suspension.objects.filter(pk__in=[ancienne.pk, levee.pk]).exists())

    def test_journal_circulation_supprime_ip_effacee_reste_conserve(self):
        def ligne(action, jour):
            j = JournalActivite.objects.create(action=action, details="x", ip="10.0.0.1")
            JournalActivite.objects.filter(pk=j.pk).update(horodatage=instant(jour))
            return j

        pret_vieux = ligne("pret", date(2025, 12, 1))
        connexion_vieille = ligne("connexion", date(2025, 12, 1))
        pret_recent = ligne("pret", date(2026, 6, 1))
        notice_vieille = ligne("notice_creee", date(2025, 12, 1))
        notice_tres_vieille = ligne("notice_creee", date(2023, 12, 1))
        bilan = conservation.anonymiser(JOUR)
        self.assertEqual(bilan["journal_supprime"], 3)
        self.assertEqual(bilan["ip_effacees"], 1)
        restant = dict(JournalActivite.objects.values_list("pk", "ip"))
        self.assertEqual(restant, {pret_recent.pk: "10.0.0.1", notice_vieille.pk: None})
        for j in (pret_vieux, connexion_vieille, notice_tres_vieille):
            self.assertNotIn(j.pk, restant)

    def test_lecteur_avec_pret_en_cours_non_supprimable(self):
        from django.db.models import ProtectedError

        _, (ex,) = ouvrage()
        services.preter(ex, self.e, par=self.b)
        with self.assertRaises(ProtectedError):
            self.e.delete()

    def test_toutes_les_actions_journalisees_sont_classees(self):
        import ast
        from pathlib import Path

        racine = Path(__file__).resolve().parents[2]
        actions = set()
        for fichier in racine.rglob("*.py"):
            if "tests" in fichier.parts or "migrations" in fichier.parts or fichier.name.startswith("tests"):
                continue
            for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
                if isinstance(noeud, ast.Call) and getattr(noeud.func, "id", getattr(noeud.func, "attr", None)) == "journaliser" and noeud.args:
                    actions |= {c.value for c in ast.walk(noeud.args[0]) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
        self.assertIn("connexion_sso_maj", actions)
        inconnues = actions - set(conservation.ACTIONS_NOMINATIVES) - set(conservation.ACTIONS_NON_NOMINATIVES)
        self.assertEqual(inconnues, set(), "classer ces actions dans conservation.py")

    def test_connexion_ancienne_supprimee(self):
        j = JournalActivite.objects.create(action="connexion_sso_maj", details="")
        JournalActivite.objects.filter(pk=j.pk).update(horodatage=instant(date(2025, 6, 1)))
        conservation.anonymiser(JOUR)
        self.assertFalse(JournalActivite.objects.filter(pk=j.pk).exists())

    def test_idempotent(self):
        self.pret_rendu(date(2025, 1, 1))
        self.assertEqual(conservation.anonymiser(JOUR)["prets"], 1)
        self.assertEqual(conservation.anonymiser(JOUR), {"prets": 0, "reservations": 0, "suspensions": 0, "journal_supprime": 0, "ip_effacees": 0, "depots": 0, "suggestions": 0})

    @override_settings(DONNEES_HISTORIQUE_MOIS=6)
    def test_duree_reglable(self):
        self.pret_rendu(date(2026, 5, 1))
        self.assertEqual(conservation.anonymiser(JOUR)["prets"], 1)

    def test_compte_et_api_apres_anonymisation(self):
        self.pret_rendu(date(2025, 1, 1), titre="Titre ancien")
        self.pret_rendu(date(2026, 11, 1), titre="Titre récent")
        conservation.anonymiser(JOUR)
        self.client.force_login(self.e)
        r = self.client.get(reverse("circulation:compte"))
        self.assertContains(r, "Titre récent")
        self.assertNotContains(r, "Titre ancien")
        self.client.logout()
        jeton = str(RefreshToken.for_user(self.e).access_token)
        r = self.client.get(reverse("api:moi"), HTTP_AUTHORIZATION=f"Bearer {jeton}")
        self.assertEqual([h["titre"] for h in r.json()["historique"]], ["Titre récent"])
        self.client.force_login(self.b)
        r = self.client.post(reverse("circulation:guichet"), {"action": "lecteur", "code": self.e.sub}, follow=True)
        self.assertContains(r, self.e.nom_complet)
        self.assertEqual(services.relancer(JOUR), {"rappels": 0, "retards": 0})
        self.assertIn("anonymisé", str(Pret.objects.get(lecteur__isnull=True)))

    def test_statistiques_survivent_a_l_anonymisation(self):
        self.pret_rendu(date(2025, 1, 20))
        r = Reservation.objects.create(notice=ouvrage()[0], lecteur=self.e, statut=StatutReservation.EXPIREE, creee_le=instant(date(2025, 1, 5)))
        avant = calculs.calculer(date(2025, 1, 1), date(2025, 1, 31))
        conservation.anonymiser(JOUR)
        apres = calculs.calculer(date(2025, 1, 1), date(2025, 1, 31))
        self.assertEqual(avant["reservations"]["expirees"], 1)
        for cle in ("prets_par_mois", "prets_par_categorie", "prets_par_entite", "plus_empruntes", "retards", "reservations"):
            self.assertEqual(avant[cle], apres[cle], cle)
        self.assertEqual((avant["lecteurs_actifs"], apres["lecteurs_actifs"]), (1, 0))

    def test_commande(self):
        self.pret_rendu(date(2025, 1, 1))
        sortie = StringIO()
        call_command("anonymiser", "--jour", "2026-12-06", stdout=sortie)
        self.assertIn("1 prêt(s) et 0 réservation(s) anonymisé(s)", sortie.getvalue())


class ConfidentialiteTests(TestCase):
    @override_settings(DONNEES_HISTORIQUE_MOIS=12, JOURNAL_CONSERVATION_MOIS=36)
    def test_page_confidentialite_publique(self):
        r = self.client.get(reverse("confidentialite"))
        self.assertContains(r, "12 mois")
        self.assertContains(r, "36 mois")
        r = self.client.get(reverse("accueil"))
        self.assertContains(r, reverse("confidentialite"))
