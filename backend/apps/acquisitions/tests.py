"""Suggestions d'achat des lecteurs (lot 6d, tâche 4)."""

from datetime import date, timedelta

from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from apps.acquisitions import services
from apps.acquisitions.models import StatutSuggestion as S, Suggestion
from apps.catalogue.tests.fabriques import notice
from apps.circulation import conservation
from apps.circulation.tests.fabriques import bibliothecaire, etudiant
from apps.common.models import JournalActivite
from apps.common.services import ServiceError


class Base(TestCase):
    def setUp(self):
        self.lecteur, self.biblio = etudiant(), bibliothecaire()

    def suggestion(self, titre="Précis d'hydrologie", **champs):
        return services.suggerer(self.lecteur, titre=titre, **champs)

    def code(self, appel):
        with self.assertRaises(ServiceError) as e:
            appel()
        return e.exception.code


class SuggererTests(Base):
    def test_suggerer(self):
        s = self.suggestion(auteur="  Réméniéras, Gaston ", editeur="Eyrolles", isbn="978-0-306-40615-7", motif="Cours de L3")
        self.assertEqual((s.statut, s.lecteur, s.auteur), (S.NOUVELLE, self.lecteur, "Réméniéras, Gaston"))
        self.assertEqual(self.code(lambda: self.suggestion(titre="  ")), "titre_requis")
        self.assertEqual(self.code(lambda: self.suggestion(isbn="123")), "isbn_invalide")
        self.assertEqual(self.code(lambda: self.suggestion(titre="x" * 301)), "champ_trop_long")
        self.assertEqual(self.code(lambda: self.suggestion(motif="x" * 501)), "champ_trop_long")
        self.assertTrue(JournalActivite.objects.filter(action="suggestion_creee").exists())

    def test_limite_de_cinq(self):
        faites = [self.suggestion(titre=f"Titre {i}") for i in range(5)]
        self.assertEqual(self.code(lambda: self.suggestion(titre="Sixième")), "trop_de_suggestions")
        services.refuser(faites[0], "Hors budget", par=self.biblio)
        self.suggestion(titre="Sixième")  # une suggestion close libère une place
        self.assertEqual(Suggestion.objects.filter(lecteur=self.lecteur).count(), 6)

    def test_isbn_deja_au_catalogue(self):
        notice(titre="Le petit prince", isbn="9782070612758")
        with self.assertRaises(ServiceError) as e:
            self.suggestion(isbn="2-07-061275-9")  # ISBN-10 de la même édition
        self.assertEqual(e.exception.code, "deja_au_catalogue")
        self.assertIn("Le petit prince", e.exception.message)


class DecisionsTests(Base):
    def test_accepter_refuser_arrivee_et_emails(self):
        s = self.suggestion(titre="L'eau et les hommes")
        with self.captureOnCommitCallbacks(execute=True):
            services.accepter(s, par=self.biblio, reponse="Commandé chez l'éditeur")
        s.refresh_from_db()
        self.assertEqual((s.statut, s.traitee_par), (S.ACCEPTEE, self.biblio))
        self.assertIsNotNone(s.traitee_le)
        self.assertEqual(mail.outbox[-1].to, ["etudiant@etu.uddm.edu.ne"])
        self.assertIn("L'eau et les hommes", mail.outbox[-1].body)
        self.assertIn("Commandé chez l'éditeur", mail.outbox[-1].body)
        n = notice(titre="L'eau et les hommes")
        with self.captureOnCommitCallbacks(execute=True):
            services.marquer_arrivee(s, n, par=self.biblio)
        s.refresh_from_db()
        self.assertEqual((s.statut, s.notice), (S.ARRIVEE, n))
        self.assertIn("L'eau et les hommes", mail.outbox[-1].body)
        autre = self.suggestion(titre="Atlas")
        with self.captureOnCommitCallbacks(execute=True):
            services.refuser(autre, "Déjà commandé l'an dernier", par=self.biblio)
        self.assertIn("Déjà commandé l'an dernier", mail.outbox[-1].body)
        self.assertEqual(len(mail.outbox), 3)
        for action in ("suggestion_acceptee", "suggestion_arrivee", "suggestion_refusee"):
            self.assertTrue(JournalActivite.objects.filter(action=action).exists(), action)

    def test_refus_exige_un_motif(self):
        s = self.suggestion()
        self.assertEqual(self.code(lambda: services.refuser(s, "  ", par=self.biblio)), "motif_requis")

    def test_transition_interdite(self):
        s = self.suggestion()
        self.assertEqual(self.code(lambda: services.marquer_arrivee(s, notice(), par=self.biblio)), "suggestion_deja_traitee")
        services.refuser(s, "Non", par=self.biblio)
        for appel in (
            lambda: services.accepter(s, par=self.biblio),
            lambda: services.refuser(s, "Encore", par=self.biblio),
        ):
            self.assertEqual(self.code(appel), "suggestion_deja_traitee")
        self.assertEqual(self.code(lambda: services.accepter(self.suggestion(titre="Autre"), par=self.lecteur)), "interdit")


class EcransTests(Base):
    def test_anonyme_redirige_vers_connexion(self):
        r = self.client.get(reverse("acquisitions:suggerer"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("comptes:connexion"), r["Location"])

    def test_compte_montre_mes_suggestions(self):
        self.client.force_login(self.lecteur)
        r = self.client.post(reverse("acquisitions:suggerer"), {"titre": "Hydrologie du Sahel", "motif": "Mémoire"})
        self.assertEqual(r.status_code, 302)
        r = self.client.post(reverse("acquisitions:suggerer"), {"titre": "", "motif": "x"})
        self.assertContains(r, "titre est obligatoire")
        services.suggerer(etudiant(sub="UDDM900999"), titre="Suggestion d'un autre")
        r = self.client.get(reverse("circulation:compte"))
        self.assertContains(r, "Mes suggestions")
        self.assertContains(r, "Hydrologie du Sahel")
        self.assertNotContains(r, escape("Suggestion d'un autre"))

    def test_gestion_reservee_au_personnel(self):
        s = self.suggestion()
        url = reverse("acquisitions_gestion:suggestion", args=[s.pk])
        self.client.force_login(self.lecteur)
        self.assertEqual(self.client.get(reverse("acquisitions_gestion:liste")).status_code, 403)
        self.assertEqual(self.client.post(url, {"action": "accepter"}).status_code, 403)
        self.client.force_login(self.biblio)
        self.assertContains(self.client.get(reverse("acquisitions_gestion:liste")), escape(s.titre))
        r = self.client.post(url, {"action": "refuser", "reponse": ""})
        self.assertContains(r, "motif")
        r = self.client.post(url, {"action": "accepter", "reponse": "Commandé"})
        self.assertRedirects(r, url)
        n = notice(titre="Arrivé")
        r = self.client.post(url, {"action": "arrivee", "notice": n.pk})
        s.refresh_from_db()
        self.assertEqual((s.statut, s.notice), (S.ARRIVEE, n))


class ConservationTests(Base):
    def test_anonymisees_apres_12_mois(self):
        vieille, recente, ouverte = self.suggestion(titre="A", motif="perso"), self.suggestion(titre="B"), self.suggestion(titre="C")
        services.refuser(vieille, "Non", par=self.biblio)
        services.refuser(recente, "Non", par=self.biblio)
        jour = date(2027, 12, 6)
        Suggestion.objects.filter(pk=vieille.pk).update(traitee_le=timezone.make_aware(timezone.datetime(2026, 12, 1)))
        Suggestion.objects.filter(pk=recente.pk).update(traitee_le=timezone.make_aware(timezone.datetime(2027, 1, 1)))
        Suggestion.objects.filter(pk=ouverte.pk).update(creee_le=timezone.make_aware(timezone.datetime(2025, 1, 1)))
        bilan = conservation.anonymiser(jour)
        self.assertEqual(bilan["suggestions"], 1)
        self.assertEqual(
            {s.titre: s.lecteur_id for s in Suggestion.objects.all()},
            {"A": None, "B": self.lecteur.pk, "C": self.lecteur.pk},
        )
        self.assertEqual(conservation.anonymiser(jour)["suggestions"], 0)
        self.assertEqual(Suggestion.objects.get(titre="A").motif, "")

    def test_acceptee_jamais_arrivee_anonymisee_aussi(self):
        """Revue finale n° 5 et 12 : une acceptation est une réponse ; le motif libre du lecteur disparaît."""
        s = self.suggestion(titre="Commande perdue", motif="Pour mon mémoire avec Pr Moussa")
        services.accepter(s, par=self.biblio)
        Suggestion.objects.filter(pk=s.pk).update(traitee_le=timezone.make_aware(timezone.datetime(2026, 12, 1)))
        self.assertEqual(conservation.anonymiser(date(2027, 12, 6))["suggestions"], 1)
        s.refresh_from_db()
        self.assertEqual((s.lecteur, s.motif), (None, ""))
        for action in ("suggestion_creee", "suggestion_acceptee", "suggestion_refusee", "suggestion_arrivee"):
            self.assertIn(action, conservation.ACTIONS_NOMINATIVES)
