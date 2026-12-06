from datetime import timedelta

from django.test import TestCase
from django.urls import reverse

from apps.circulation import services
from apps.circulation.models import Pret, Reservation, StatutReservation, Suspension

from .fabriques import agent, aujourdhui, bibliothecaire, etudiant, ouvrage

URL = reverse("circulation:compte")


class CompteTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()
        self.e = etudiant(nom_complet="Aïcha Issa")
        self.client.force_login(self.e)
        self.notice, (self.ex,) = ouvrage(titre="Hydrologie")
        self.pret = services.preter(self.ex, self.e, par=self.b)

    def test_compte_reserve_aux_connectes(self):
        self.client.logout()
        self.assertEqual(self.client.get(URL).status_code, 302)

    def test_compte_affiche_prets_et_reservations(self):
        autre, (x,) = ouvrage(titre="Agronomie générale")
        services.preter(x, agent(), par=self.b)
        services.reserver(autre, self.e, par=self.e)
        _, (vieux,) = ouvrage(titre="Ancien prêt")
        services.preter(vieux, self.e, par=self.b)
        services.rendre(vieux, par=self.b)
        r = self.client.get(URL)
        self.assertContains(r, "Hydrologie")
        self.assertContains(r, f"{self.pret.echeance:%d/%m/%Y}")
        self.assertContains(r, "Agronomie générale")
        self.assertContains(r, "1<sup>er</sup> dans la file")
        self.assertContains(r, "Ancien prêt")
        self.assertContains(r, "Renouveler")

    def test_compte_signale_retard_et_suspension(self):
        Pret.objects.filter(pk=self.pret.pk).update(echeance=aujourdhui() - timedelta(days=3))
        Suspension.objects.create(lecteur=self.e, debut=aujourdhui(), fin=aujourdhui() + timedelta(days=2), motif="Retard")
        r = self.client.get(URL)
        self.assertContains(r, "3 jours de retard")
        self.assertContains(r, "Suspendu jusqu'au")
        self.assertNotContains(r, ">Renouveler<")

    def test_compte_renouveler_et_annuler(self):
        r = self.client.post(URL, {"action": "renouveler", "pret": self.pret.pk}, follow=True)
        self.assertContains(r, "Renouvelé")
        self.pret.refresh_from_db()
        self.assertEqual(self.pret.renouvellements, 1)
        r = self.client.post(URL, {"action": "renouveler", "pret": self.pret.pk}, follow=True)
        self.assertContains(r, "Nombre de renouvellements atteint.")

        autre, (x,) = ouvrage()
        services.preter(x, agent(), par=self.b)
        res = services.reserver(autre, self.e, par=self.e)
        self.client.post(URL, {"action": "annuler", "reservation": res.pk}, follow=True)
        res.refresh_from_db()
        self.assertEqual(res.statut, StatutReservation.ANNULEE)

    def test_compte_n_affiche_que_ses_prets(self):
        _, (x,) = ouvrage(titre="Le prêt d'un autre")
        autre = agent()
        p = services.preter(x, autre, par=self.b)
        r = self.client.get(URL)
        self.assertNotContains(r, "Le prêt d")
        # Ni renouveler ni annuler chez un autre : même 404 qu'un identifiant absent.
        self.assertEqual(self.client.post(URL, {"action": "renouveler", "pret": p.pk}).status_code, 404)
        n, (y,) = ouvrage()
        services.preter(y, agent(), par=self.b)
        res = services.reserver(n, autre, par=autre)
        self.assertEqual(self.client.post(URL, {"action": "annuler", "reservation": res.pk}).status_code, 404)
        p.refresh_from_db()
        self.assertEqual(p.renouvellements, 0)


class ReserverDepuisLaNoticeTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()
        self.notice, (self.ex,) = ouvrage(titre="Hydrologie")
        self.url_notice = reverse("catalogue:notice", args=[self.notice.pk])

    def test_reserver_depuis_la_notice(self):
        e = etudiant()
        self.client.force_login(e)
        self.assertNotContains(self.client.get(self.url_notice), "Réserver")  # un exemplaire est en rayon
        services.preter(self.ex, agent(), par=self.b)
        self.assertContains(self.client.get(self.url_notice), "Réserver")
        r = self.client.post(reverse("circulation:reserver", args=[self.notice.pk]), follow=True)
        self.assertContains(r, "Réservation enregistrée")
        self.assertEqual(Reservation.objects.get().lecteur, e)
        r = self.client.get(self.url_notice)
        self.assertContains(r, "Vous êtes 1<sup>er</sup> dans la file")
        r = self.client.post(reverse("circulation:reserver", args=[self.notice.pk]), follow=True)
        self.assertContains(r, "déjà réservé")

    def test_notice_explique_le_refus(self):
        services.preter(self.ex, agent(), par=self.b)
        self.client.force_login(etudiant(inscrit=False))
        r = self.client.get(self.url_notice)
        self.assertNotContains(r, ">Réserver<")
        self.assertContains(r, "Inscription à l&#x27;année courante requise.")

    def test_anonyme_invite_a_se_connecter(self):
        services.preter(self.ex, agent(), par=self.b)
        r = self.client.get(self.url_notice)
        self.assertNotContains(r, ">Réserver<")
        self.assertEqual(self.client.post(reverse("circulation:reserver", args=[self.notice.pk])).status_code, 302)
        self.assertFalse(Reservation.objects.exists())
