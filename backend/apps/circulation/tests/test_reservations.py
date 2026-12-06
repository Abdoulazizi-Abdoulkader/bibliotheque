from datetime import timedelta
from unittest import mock

from django.core import mail
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.catalogue.models import Exemplaire, StatutExemplaire
from apps.common.services import ServiceError
from apps.circulation import notifications, services
from apps.circulation.models import Reservation, StatutReservation, Suspension

from .fabriques import agent, aujourdhui, bibliothecaire, etudiant, ouvrage


def statut(ex) -> str:
    return Exemplaire.objects.get(pk=ex.pk).statut


class Base(TestCase):
    def setUp(self):
        self.b = bibliothecaire()
        self.notice, (self.ex,) = ouvrage()
        self.emprunteur = agent()
        self.pret = services.preter(self.ex, self.emprunteur, par=self.b)

    def assertCode(self, code, fonction, *args, **kwargs):
        with self.assertRaises(ServiceError) as c:
            fonction(*args, **kwargs)
        self.assertEqual(c.exception.code, code)
        return c.exception


class ReserverTests(Base):
    def test_reserver_si_rien_en_rayon(self):
        e = etudiant()
        r = services.reserver(self.notice, e, par=e)
        self.assertEqual((r.statut, r.lecteur, r.exemplaire), (StatutReservation.EN_ATTENTE, e, None))
        self.assertEqual(services.rang_dans_la_file(r), 1)
        r2 = services.reserver(self.notice, etudiant(), par=self.b)
        self.assertEqual(services.rang_dans_la_file(r2), 2)

    def test_refus_si_disponible(self):
        notice, _ = ouvrage(2)
        e = etudiant()
        erreur = self.assertCode("exemplaire_disponible", services.reserver, notice, e, par=e)
        self.assertEqual(erreur.message, "Un exemplaire est en rayon : empruntez-le au guichet.")

    def test_notice_sans_exemplaire(self):
        notice, (ex,) = ouvrage()
        Exemplaire.objects.filter(pk=ex.pk).update(statut=StatutExemplaire.PERDU)
        e = etudiant()
        self.assertCode("aucun_exemplaire", services.reserver, notice, e, par=e)

    def test_limites(self):
        e = etudiant()
        services.reserver(self.notice, e, par=e)
        with self.subTest("déjà réservée"):
            self.assertCode("deja_reservee", services.reserver, self.notice, e, par=e)
        with self.subTest("déjà empruntée"):
            self.assertCode("deja_empruntee", services.reserver, self.notice, self.emprunteur, par=self.emprunteur)
        with self.subTest("3 au plus"):
            for _ in range(2):
                n, (x,) = ouvrage()
                services.preter(x, agent(), par=self.b)
                services.reserver(n, e, par=e)
            n, (x,) = ouvrage()
            services.preter(x, agent(), par=self.b)
            self.assertCode("trop_de_reservations", services.reserver, n, e, par=e)
        with self.subTest("lecteur refusé"):
            s = etudiant()
            Suspension.objects.create(lecteur=s, debut=aujourdhui(), fin=aujourdhui(), motif="Retard")
            self.assertCode("lecteur_refuse", services.reserver, self.notice, s, par=s)
        with self.subTest("pour un autre"):
            autre = etudiant()
            self.assertCode("interdit", services.reserver, self.notice, autre, par=etudiant())


class ContrainteTests(Base):
    def test_une_seule_reservation_active_par_lecteur_et_notice_en_base(self):
        e = etudiant()
        services.reserver(self.notice, e, par=e)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Reservation.objects.create(notice=self.notice, lecteur=e)
        # Les réservations closes ne gênent pas.
        Reservation.objects.create(notice=self.notice, lecteur=e, statut=StatutReservation.ANNULEE)
        Reservation.objects.create(notice=self.notice, lecteur=e, statut=StatutReservation.EXPIREE)


class MiseDeCoteTests(Base):
    def test_retour_met_de_cote_pour_le_premier(self):
        premier, second = etudiant(email="premier@etu.uddm.edu.ne"), etudiant(email="second@etu.uddm.edu.ne")
        r1 = services.reserver(self.notice, premier, par=premier)
        r2 = services.reserver(self.notice, second, par=second)
        with self.captureOnCommitCallbacks(execute=True):
            bilan = services.rendre(self.ex, par=self.b)
        r1.refresh_from_db()
        r2.refresh_from_db()
        self.assertEqual(bilan["reservation"], r1)
        self.assertEqual((r1.statut, r1.exemplaire, r1.expire_le), (StatutReservation.MISE_DE_COTE, self.ex, aujourdhui() + timedelta(days=3)))
        self.assertIsNotNone(r1.mise_de_cote_le)
        self.assertEqual(r2.statut, StatutReservation.EN_ATTENTE)
        self.assertEqual(statut(self.ex), StatutExemplaire.RESERVE)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["premier@etu.uddm.edu.ne"])
        self.assertIn(self.notice.titre, mail.outbox[0].body)
        self.assertNotIn("&#", mail.outbox[0].body)
        self.assertEqual(services.rang_dans_la_file(r2), 1)

    def test_exemplaire_mis_de_cote_reserve_a_son_lecteur(self):
        e = etudiant()
        r = services.reserver(self.notice, e, par=e)
        services.rendre(self.ex, par=self.b)
        self.assertCode("exemplaire_reserve_pour_un_autre", services.preter, self.ex, etudiant(), par=self.b)
        p = services.preter(self.ex, e, par=self.b)
        r.refresh_from_db()
        self.assertEqual(r.statut, StatutReservation.HONOREE)
        self.assertEqual(statut(self.ex), StatutExemplaire.PRETE)
        self.assertEqual(p.lecteur, e)

    def test_emprunt_d_un_autre_exemplaire_honore_la_reservation(self):
        e = etudiant()
        r = services.reserver(self.notice, e, par=e)
        # Un exemplaire ajouté au fonds entre-temps, prêté directement au lecteur qui attendait.
        nouveau = Exemplaire.objects.create(notice=self.notice, code_barres="EX0999999", site=self.ex.site)
        services.preter(nouveau, e, par=self.b)
        r.refresh_from_db()
        self.assertEqual(r.statut, StatutReservation.HONOREE)
        services.rendre(self.ex, par=self.b)
        self.assertEqual(statut(self.ex), StatutExemplaire.DISPONIBLE)

    def test_renouvellement_refuse_si_file(self):
        e = etudiant()
        services.reserver(self.notice, e, par=e)
        self.assertCode("reservation_en_attente", services.renouveler, self.pret, par=self.emprunteur)

    def test_annuler_en_attente(self):
        e = etudiant()
        r = services.reserver(self.notice, e, par=e)
        self.assertCode("interdit", services.annuler_reservation, r, par=etudiant())
        services.annuler_reservation(r, par=e)
        r.refresh_from_db()
        self.assertEqual(r.statut, StatutReservation.ANNULEE)
        self.assertCode("reservation_close", services.annuler_reservation, r, par=e)
        # Une fois annulée, le lecteur peut réserver de nouveau.
        services.reserver(self.notice, e, par=e)

    def test_annuler_mise_de_cote_passe_au_suivant(self):
        premier, second = etudiant(), etudiant()
        r1 = services.reserver(self.notice, premier, par=premier)
        r2 = services.reserver(self.notice, second, par=second)
        services.rendre(self.ex, par=self.b)
        services.annuler_reservation(r1, par=self.b)
        r2.refresh_from_db()
        self.assertEqual((r2.statut, r2.exemplaire), (StatutReservation.MISE_DE_COTE, self.ex))
        services.annuler_reservation(r2, par=second)
        self.assertEqual(statut(self.ex), StatutExemplaire.DISPONIBLE)


class ExpirationTests(Base):
    def test_expiration_passe_au_suivant_puis_en_rayon(self):
        premier, second = etudiant(), etudiant()
        r1 = services.reserver(self.notice, premier, par=premier)
        r2 = services.reserver(self.notice, second, par=second)
        services.rendre(self.ex, par=self.b)
        self.assertEqual(services.expirer_reservations(aujourdhui() + timedelta(days=3)), 0)
        self.assertEqual(services.expirer_reservations(aujourdhui() + timedelta(days=4)), 1)
        r1.refresh_from_db()
        r2.refresh_from_db()
        self.assertEqual(r1.statut, StatutReservation.EXPIREE)
        self.assertEqual(r2.statut, StatutReservation.MISE_DE_COTE)
        self.assertEqual(statut(self.ex), StatutExemplaire.RESERVE)
        self.assertEqual(services.expirer_reservations(r2.expire_le + timedelta(days=1)), 1)
        self.assertEqual(statut(self.ex), StatutExemplaire.DISPONIBLE)

    def test_expiration_idempotente(self):
        e = etudiant()
        r = services.reserver(self.notice, e, par=e)
        services.rendre(self.ex, par=self.b)
        jour = aujourdhui() + timedelta(days=4)
        self.assertEqual(services.expirer_reservations(jour), 1)
        self.assertEqual(services.expirer_reservations(jour), 0)
        r.refresh_from_db()
        self.assertEqual(r.statut, StatutReservation.EXPIREE)
        self.assertEqual(statut(self.ex), StatutExemplaire.DISPONIBLE)


class NotificationsTests(Base):
    def test_email_sans_adresse_ou_en_echec_ne_bloque_rien(self):
        sans = etudiant(email="")
        r = services.reserver(self.notice, sans, par=sans)
        with self.captureOnCommitCallbacks(execute=True):
            services.rendre(self.ex, par=self.b)
        r.refresh_from_db()
        self.assertEqual(r.statut, StatutReservation.MISE_DE_COTE)
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(notifications.envoyer(sans, "reservation_prete", {"reservation": r}))

        avec = etudiant()
        with mock.patch("apps.circulation.notifications.EmailMessage.send", side_effect=OSError("SMTP injoignable")), \
                self.assertLogs("bibliotheque.notifications", level="WARNING"):
            self.assertFalse(notifications.envoyer(avec, "reservation_prete", {"reservation": r}))

    def test_modele_inconnu_ne_leve_pas(self):
        with self.assertLogs("bibliotheque.notifications", level="WARNING"):
            self.assertFalse(notifications.envoyer(etudiant(), "inexistant", {}))


class RetourEnRayonParLeCatalogueTests(TestCase):
    """Un exemplaire qui redevient disponible hors du guichet sert d'abord la file d'attente."""

    def setUp(self):
        from apps.catalogue import services as catalogue

        self.catalogue = catalogue
        self.b = bibliothecaire()
        self.notice, (self.ex,) = ouvrage()
        self.lecteur = etudiant(email="file@etu.uddm.edu.ne")

    def test_exemplaire_repare_sert_la_file(self):
        Exemplaire.objects.filter(pk=self.ex.pk).update(statut=StatutExemplaire.EN_REPARATION)
        r = services.reserver(self.notice, self.lecteur, par=self.lecteur)
        with self.captureOnCommitCallbacks(execute=True):
            self.catalogue.changer_statut(self.ex, StatutExemplaire.DISPONIBLE, par=self.b)
        r.refresh_from_db()
        self.assertEqual((r.statut, r.exemplaire), (StatutReservation.MISE_DE_COTE, self.ex))
        self.assertEqual(statut(self.ex), StatutExemplaire.RESERVE)
        self.assertEqual(mail.outbox[0].to, ["file@etu.uddm.edu.ne"])

    def test_exemplaire_ajoute_sert_la_file(self):
        services.preter(self.ex, agent(), par=self.b)
        r = services.reserver(self.notice, self.lecteur, par=self.lecteur)
        (nouveau,) = self.catalogue.ajouter_exemplaires(self.notice, 1, site=self.ex.site, par=self.b)
        r.refresh_from_db()
        self.assertEqual((r.statut, r.exemplaire), (StatutReservation.MISE_DE_COTE, nouveau))
        self.assertEqual(statut(nouveau), StatutExemplaire.RESERVE)

    def test_site_rouvert_sert_la_file(self):
        from apps.catalogue.tests.fabriques import admin_bu

        site = self.ex.site
        site.actif = False
        site.save()
        r = services.reserver(self.notice, self.lecteur, par=self.lecteur)
        self.catalogue.basculer_site(site, par=admin_bu())
        r.refresh_from_db()
        self.assertEqual(r.statut, StatutReservation.MISE_DE_COTE)
        self.assertEqual(statut(self.ex), StatutExemplaire.RESERVE)

    def test_sans_file_l_exemplaire_reste_disponible(self):
        Exemplaire.objects.filter(pk=self.ex.pk).update(statut=StatutExemplaire.EN_REPARATION)
        self.catalogue.changer_statut(self.ex, StatutExemplaire.DISPONIBLE, par=self.b)
        self.assertEqual(statut(self.ex), StatutExemplaire.DISPONIBLE)
