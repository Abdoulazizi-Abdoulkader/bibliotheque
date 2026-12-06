"""Jours de fermeture : échéances, retards et retraits en jours ouverts (décision 4 du lot 6b)."""

from datetime import date, timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework_simplejwt.tokens import RefreshToken

from apps.circulation import calendrier, regles, services
from apps.circulation.models import Fermeture, Pret, StatutReservation
from apps.common.services import ServiceError

from .fabriques import admin_bu, agent, aujourdhui, bibliothecaire, etudiant, ouvrage


@override_settings(CIRCULATION_JOURS_FERMES=[])
class CalendrierTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()
        self.admin = admin_bu()

    def fermer(self, debut, fin, motif="Vacances"):
        return services.enregistrer_fermeture(debut, fin, motif, par=self.admin)

    def test_dimanche_ferme_par_defaut(self):
        from bibliotheque_uddm.settings import base

        self.assertEqual(base.CIRCULATION_JOURS_FERMES, [6])
        with self.settings(CIRCULATION_JOURS_FERMES=[6]):
            self.assertFalse(calendrier.est_ouvert(date(2026, 12, 6)))
            self.assertTrue(calendrier.est_ouvert(date(2026, 12, 7)))
            self.assertEqual(calendrier.prochain_jour_ouvert(date(2026, 12, 6)), date(2026, 12, 7))
            self.assertEqual(calendrier.jours_ouverts_entre(date(2026, 12, 5), date(2026, 12, 7)), 1)

    def test_echeance_reportee_au_prochain_jour_ouvert(self):
        j = aujourdhui()
        self.fermer(j + timedelta(days=14), j + timedelta(days=16))
        _, (ex,) = ouvrage()
        p = services.preter(ex, etudiant(), par=self.b)  # étudiant : 14 jours
        self.assertEqual(p.echeance, j + timedelta(days=17))
        p = services.renouveler(p, par=self.b)
        self.assertTrue(calendrier.est_ouvert(p.echeance))

    def test_retard_ne_compte_que_les_jours_ouverts(self):
        e = date(2026, 3, 2)
        self.fermer(e + timedelta(days=1), e + timedelta(days=10))
        _, (ex,) = ouvrage()
        p = services.preter(ex, etudiant(), par=self.b)
        Pret.objects.filter(pk=p.pk).update(echeance=e)
        p.refresh_from_db()
        self.assertEqual(p.jours_de_retard(e + timedelta(days=12)), 2)
        self.assertEqual(p.jours_de_retard(e + timedelta(days=5)), 0)

    def test_suspension_suit_les_jours_ouverts_de_retard(self):
        j = aujourdhui()
        self.fermer(j - timedelta(days=11), j - timedelta(days=2))
        _, (ex,) = ouvrage()
        p = services.preter(ex, etudiant(), par=self.b)
        Pret.objects.filter(pk=p.pk).update(echeance=j - timedelta(days=12))
        bilan = services.rendre(ex, par=self.b)
        self.assertEqual(bilan["jours_de_retard"], 2)
        self.assertEqual((bilan["suspension"].debut, bilan["suspension"].fin), (j, j + timedelta(days=1)))

    def test_retrait_de_reservation_en_jours_ouverts(self):
        j = aujourdhui()
        self.fermer(j + timedelta(days=1), j + timedelta(days=2))
        notice, (ex,) = ouvrage()
        services.preter(ex, agent(), par=self.b)
        e = etudiant()
        r = services.reserver(notice, e, par=e)
        services.rendre(ex, par=self.b)
        r.refresh_from_db()
        self.assertEqual((r.statut, r.expire_le), (StatutReservation.MISE_DE_COTE, j + timedelta(days=5)))

    def test_fermeture_ajoutee_apres_le_pret(self):
        _, (ex,) = ouvrage()
        p = services.preter(ex, etudiant(), par=self.b)
        echeance = p.echeance
        self.fermer(echeance, echeance + timedelta(days=5), "Grève")
        p.refresh_from_db()
        self.assertEqual(p.echeance, echeance)
        # Rendu le jour de la réouverture : à l'heure (l'échéance tombait pendant la fermeture).
        self.assertEqual(p.jours_de_retard(echeance + timedelta(days=6)), 0)
        self.assertEqual(p.jours_de_retard(echeance + timedelta(days=7)), 1)
        self.assertEqual(services.relancer(echeance + timedelta(days=1))["retards"], 0)
        self.assertEqual(services.relancer(echeance + timedelta(days=6))["retards"], 0)
        self.assertFalse(regles.a_un_retard(p.lecteur, echeance + timedelta(days=3)))
        self.assertFalse(regles.a_un_retard(p.lecteur, echeance + timedelta(days=6)))
        self.assertTrue(regles.a_un_retard(p.lecteur, echeance + timedelta(days=7)))

    def test_echeance_un_dimanche_rendue_le_lundi(self):
        with self.settings(CIRCULATION_JOURS_FERMES=[6]):
            _, (ex,) = ouvrage()
            p = services.preter(ex, etudiant(), par=self.b)
            Pret.objects.filter(pk=p.pk).update(echeance=date(2026, 12, 6))  # dimanche, prêt antérieur au calendrier
            p.refresh_from_db()
            self.assertEqual(p.jours_de_retard(date(2026, 12, 7)), 0)
            self.assertEqual(p.jours_de_retard(date(2026, 12, 8)), 1)

    def test_dates_invalides(self):
        with self.assertRaises(ServiceError) as e:
            self.fermer(date(2026, 5, 2), date(2026, 5, 1))
        self.assertEqual(e.exception.code, "dates_invalides")
        with self.assertRaises(ServiceError) as e:
            services.enregistrer_fermeture(date(2026, 5, 1), date(2026, 5, 2), "Férié", par=self.b)
        self.assertEqual(e.exception.code, "interdit")

    def test_ecran_fermetures_admin_bu_seulement(self):
        url = reverse("circulation:fermetures")
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.admin)
        r = self.client.post(url, {"debut": "2026-12-24", "fin": "2027-01-02", "motif": "Vacances de fin d'année"}, follow=True)
        self.assertContains(r, "Vacances de fin d")
        f = Fermeture.objects.get()
        r = self.client.post(url, {"debut": "2027-01-05", "fin": "2027-01-01", "motif": "Erreur"}, follow=True)
        self.assertContains(r, "La fin précède le début")
        r = self.client.post(url, {"action": "supprimer", "fermeture": f.pk}, follow=True)
        self.assertFalse(Fermeture.objects.exists())

    def test_calendrier_entierement_ferme(self):
        with self.settings(CIRCULATION_JOURS_FERMES=list(range(7))):
            with self.assertRaises(ServiceError) as e:
                calendrier.prochain_jour_ouvert(date(2026, 12, 7))
            self.assertEqual(e.exception.code, "calendrier_ferme")
            _, (ex,) = ouvrage()
            with self.assertRaises(ServiceError):
                services.preter(ex, etudiant(), par=self.b)

    def test_api_jours_de_retard(self):
        j = aujourdhui()
        self.fermer(j - timedelta(days=11), j - timedelta(days=2))
        e = etudiant()
        _, (ex,) = ouvrage()
        p = services.preter(ex, e, par=self.b)
        Pret.objects.filter(pk=p.pk).update(echeance=j - timedelta(days=12))
        jeton = str(RefreshToken.for_user(e).access_token)
        r = self.client.get(reverse("api:moi"), HTTP_AUTHORIZATION=f"Bearer {jeton}")
        self.assertEqual(r.json()["prets"][0]["jours_de_retard"], 2)
