from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.test import TestCase

from apps.circulation import services
from apps.circulation.models import Pret, StatutReservation

from .fabriques import agent, aujourdhui, bibliothecaire, etudiant, ouvrage


class RelancesTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()
        self.e = etudiant(email="aicha@etu.uddm.edu.ne")
        _, (self.ex,) = ouvrage(titre="Hydrologie")
        self.pret = services.preter(self.ex, self.e, par=self.b)  # échéance J+14

    def test_rappel_j_moins_2(self):
        echeance = self.pret.echeance
        self.assertEqual(services.relancer(echeance - timedelta(days=3)), {"rappels": 0, "retards": 0})
        self.assertEqual(services.relancer(echeance - timedelta(days=2)), {"rappels": 1, "retards": 0})
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["aicha@etu.uddm.edu.ne"])
        self.assertIn("Hydrologie", mail.outbox[0].body)
        self.assertIn(f"{echeance:%d/%m/%Y}", mail.outbox[0].subject)

    def test_retard_j_plus_1_puis_hebdomadaire(self):
        echeance = self.pret.echeance
        envoyes = {}
        for decalage in (0, 1, 3, 7, 8, 14, 15):
            envoyes[decalage] = services.relancer(echeance + timedelta(days=decalage))["retards"]
        self.assertEqual(envoyes, {0: 0, 1: 1, 3: 0, 7: 0, 8: 1, 14: 0, 15: 1})
        self.assertIn("1 jour de retard", mail.outbox[0].body)

    def test_relances_idempotentes(self):
        echeance = self.pret.echeance
        services.relancer(echeance - timedelta(days=2))
        services.relancer(echeance - timedelta(days=2))
        services.relancer(echeance + timedelta(days=1))
        services.relancer(echeance + timedelta(days=1))
        self.assertEqual(len(mail.outbox), 2)

    def test_pret_rendu_non_relance(self):
        services.rendre(self.ex, par=self.b)
        self.assertEqual(services.relancer(self.pret.echeance + timedelta(days=1)), {"rappels": 0, "retards": 0})

    def test_email_en_echec_ne_bloque_pas_les_autres(self):
        _, (x,) = ouvrage()
        autre = services.preter(x, agent(email="agent@uddm.edu.ne"), par=self.b)
        Pret.objects.filter(pk=autre.pk).update(echeance=self.pret.echeance)
        with mock.patch("apps.circulation.notifications.EmailMessage.send", side_effect=[OSError("SMTP"), 1]), \
                self.assertLogs("bibliotheque.notifications", level="WARNING"):
            bilan = services.relancer(self.pret.echeance + timedelta(days=1))
        self.assertEqual(bilan["retards"], 1)


class CommandesTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()

    def test_commande_relancer_retards(self):
        _, (ex,) = ouvrage()
        p = services.preter(ex, etudiant(), par=self.b)
        sortie = StringIO()
        call_command("relancer_retards", "--jour", f"{p.echeance + timedelta(days=1):%Y-%m-%d}", stdout=sortie)
        self.assertIn("0 rappel(s), 1 relance(s) de retard", sortie.getvalue())
        call_command("relancer_retards", stdout=StringIO())  # sans --jour : aujourd'hui

    def test_commande_expirer_reservations(self):
        notice, (ex,) = ouvrage()
        services.preter(ex, agent(), par=self.b)
        e = etudiant()
        r = services.reserver(notice, e, par=e)
        services.rendre(ex, par=self.b)
        sortie = StringIO()
        call_command("expirer_reservations", "--jour", f"{aujourdhui() + timedelta(days=4):%Y-%m-%d}", stdout=sortie)
        self.assertIn("1 réservation(s) expirée(s)", sortie.getvalue())
        r.refresh_from_db()
        self.assertEqual(r.statut, StatutReservation.EXPIREE)

    def test_jour_mal_forme(self):
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            call_command("relancer_retards", "--jour", "06/12/2026", stdout=StringIO())
