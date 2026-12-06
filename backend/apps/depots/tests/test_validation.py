"""Validation des dépôts par la BU, entrée au catalogue et embargo (lot 6c, tâche 2)."""

from datetime import date, timedelta
from unittest import mock

from django.contrib.auth.models import AnonymousUser
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils.html import escape
from django.utils import timezone

from apps.catalogue.models import ModeAcces, Notice, RessourceNumerique, Visibilite
from apps.catalogue.selectors import peut_lire, raison_refus
from apps.circulation import conservation
from apps.common.services import ServiceError
from apps.depots import services
from apps.depots.models import Depot, StatutDepot

from .fabriques import bibliothecaire, depot, etudiant


class ValidationTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()

    def valider(self, d, **corrections):
        with self.captureOnCommitCallbacks(execute=True):
            return services.valider(d, par=self.b, corrections=corrections or None)

    def test_valider_cree_notice_et_ressource(self):
        e = etudiant(nom_complet="Aïcha Issa", email="aicha@etu.uddm.edu.ne")
        d = depot(e, co_auteurs=["Moussa Garba"])
        notice = self.valider(d)
        self.assertEqual((notice.type_document, notice.titre, notice.annee), ("MEMOIRE", d.titre, 2026))
        self.assertEqual(notice.editeur, "Université Dan Dicko Dankoulodo de Maradi")
        self.assertEqual([a.nom for a in notice.auteurs_ordonnes()], ["Aïcha Issa", "Moussa Garba"])
        self.assertEqual(sorted(s.libelle for s in notice.sujets.all()), sorted(d.mots_cles))
        self.assertIn("maggia", notice.texte_recherche)
        r = notice.ressources.get()
        self.assertEqual((r.visibilite, r.mode, r.nature, r.embargo_jusqua), (Visibilite.COMMUNAUTE, ModeAcces.LECTURE_SEULE, "PDF", None))
        d.refresh_from_db()
        self.assertEqual((d.statut, d.notice, d.traite_par), (StatutDepot.VALIDE, notice, self.b))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("validé", mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to, ["aicha@etu.uddm.edu.ne"])

    def test_licence_cc_rend_telechargeable(self):
        self.assertEqual(self.valider(depot(licence="CC_BY")).ressources.get().mode, ModeAcces.TELECHARGEABLE)

    def test_signalement_sans_ressource(self):
        notice = self.valider(depot(diffusion="SIGNALEMENT"))
        self.assertFalse(notice.ressources.exists())

    def test_validation_ne_peut_pas_elargir_la_diffusion(self):
        for choisie, demandee in (("COMMUNAUTE", "PUBLIC"), ("SIGNALEMENT", "COMMUNAUTE")):
            d = depot(diffusion=choisie)
            with self.subTest(choisie), self.assertRaises(ServiceError) as e:
                self.valider(d, diffusion=demandee)
            self.assertEqual(e.exception.code, "diffusion_elargie")
        self.assertFalse(Notice.objects.exists())
        notice = self.valider(depot(diffusion="PUBLIC"), diffusion="COMMUNAUTE", titre="Titre revu par la BU", cote="630 ISS")
        self.assertEqual((notice.titre, notice.cote, notice.ressources.get().visibilite), ("Titre revu par la BU", "630 ISS", "COMMUNAUTE"))

    def test_embargo_bloque_puis_libere(self):
        notice = self.valider(depot(diffusion="PUBLIC", embargo_mois=12, motif_embargo="Publication en cours"))
        r = notice.ressources.get()
        fin = r.embargo_jusqua
        aujourdhui = timezone.localdate()
        self.assertEqual(fin, date(aujourdhui.year + 1, aujourdhui.month, aujourdhui.day))
        membre = etudiant()
        for lecteur in (AnonymousUser(), membre):
            self.assertFalse(peut_lire(lecteur, r))
            self.assertEqual(raison_refus(lecteur, r), f"Sous embargo jusqu'au {fin:%d/%m/%Y}.")
        self.assertTrue(peut_lire(self.b, r))
        with mock.patch("django.utils.timezone.localdate", return_value=fin):
            self.assertTrue(peut_lire(AnonymousUser(), r))

    def test_corriger_et_refuser_exigent_un_motif(self):
        d = depot()
        for action in (services.demander_correction, services.refuser):
            with self.subTest(action.__name__), self.assertRaises(ServiceError) as e:
                action(d, "  ", par=self.b)
            self.assertEqual(e.exception.code, "motif_requis")
        with self.captureOnCommitCallbacks(execute=True):
            d = services.demander_correction(d, "Le résumé est incomplet.", par=self.b)
        self.assertEqual((d.statut, d.motif_decision), (StatutDepot.A_CORRIGER, "Le résumé est incomplet."))
        self.assertIn("corriger", mail.outbox[-1].subject)
        with self.captureOnCommitCallbacks(execute=True):
            d = services.refuser(d, "Ce n'est pas la version du jury.", par=self.b)
        self.assertEqual(d.statut, StatutDepot.REFUSE)
        self.assertIn("refusé", mail.outbox[-1].subject)
        with self.assertRaises(ServiceError) as e:
            services.demander_correction(d, "encore", par=self.b)
        self.assertEqual(e.exception.code, "depot_deja_traite")

    def test_etudiant_ne_valide_pas(self):
        d = depot()
        with self.assertRaises(ServiceError) as e:
            services.valider(d, par=d.deposant)
        self.assertEqual(e.exception.code, "interdit")

    def test_validation_idempotente(self):
        d = depot()
        self.valider(d)
        with self.assertRaises(ServiceError) as e:
            self.valider(d)
        self.assertEqual(e.exception.code, "depot_deja_traite")
        self.assertEqual(Notice.objects.count(), 1)
        self.assertEqual(RessourceNumerique.objects.count(), 1)

    def test_depot_a_corriger_ne_se_valide_pas(self):
        d = services.demander_correction(depot(), "Résumé", par=self.b)
        with self.assertRaises(ServiceError) as e:
            self.valider(d)
        self.assertEqual(e.exception.code, "depot_deja_traite")

    def test_depots_refuses_purges_apres_12_mois(self):
        refuse = services.refuser(depot(), "Hors sujet", par=self.b)
        valide = depot()
        self.valider(valide)
        valide.refresh_from_db()
        stockage, nom = refuse.fichier.storage, refuse.fichier.name
        Depot.objects.filter(pk__in=[refuse.pk, valide.pk]).update(modifie_le=timezone.now() - timedelta(days=400))
        bilan = conservation.anonymiser()
        self.assertEqual(bilan["depots"], 1)
        self.assertFalse(Depot.objects.filter(pk=refuse.pk).exists())
        self.assertFalse(stockage.exists(nom))
        self.assertTrue(Depot.objects.filter(pk=valide.pk).exists())


class GestionTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()

    def test_ecran_gestion_reserve_au_personnel(self):
        d = depot()
        self.client.force_login(etudiant())
        self.assertEqual(self.client.get(reverse("depots_gestion:liste")).status_code, 403)
        self.assertEqual(self.client.get(reverse("depots_gestion:depot", args=[d.pk])).status_code, 403)
        self.client.force_login(self.b)
        self.assertContains(self.client.get(reverse("depots_gestion:liste")), escape(d.titre))
        self.assertContains(self.client.get(reverse("gestion:accueil")), "Dépôts à traiter (1)")

    def test_valider_par_l_ecran(self):
        d = depot()
        self.client.force_login(self.b)
        url = reverse("depots_gestion:depot", args=[d.pk])
        r = self.client.post(url, {"action": "valider", "version": d.modifie_le.isoformat(), "titre": d.titre, "sous_titre": "", "resume": d.resume,
                                   "mots_cles": "irrigation ; Maggia", "cote": "", "diffusion": "COMMUNAUTE"}, follow=True)
        notice = Notice.objects.get()
        self.assertRedirects(r, reverse("gestion:notice", args=[notice.pk]))
        r = self.client.post(url, {"action": "refuser", "motif": "Doublon"}, follow=True)
        self.assertContains(r, "déjà été traité")

    def test_corriger_par_l_ecran_sans_motif(self):
        d = depot()
        self.client.force_login(self.b)
        r = self.client.post(reverse("depots_gestion:depot", args=[d.pk]), {"action": "corriger", "motif": ""})
        self.assertContains(r, "Indiquez le motif")
        d.refresh_from_db()
        self.assertEqual(d.statut, StatutDepot.SOUMIS)

    def test_etudiant_voit_le_motif_de_correction(self):
        d = services.demander_correction(depot(), "Ajoutez la page de garde signée.", par=self.b)
        self.client.force_login(d.deposant)
        self.assertContains(self.client.get(reverse("depots:depot", args=[d.pk])), "Ajoutez la page de garde signée.")

    def test_api_notice_raison_embargo(self):
        d = depot(diffusion="PUBLIC", embargo_mois=6, motif_embargo="Brevet")
        notice = services.valider(d, par=self.b)
        fin = notice.ressources.get().embargo_jusqua
        r = self.client.get(reverse("api:notice", args=[notice.pk]))
        self.assertEqual(r.json()["ressources"][0]["raison"], f"Sous embargo jusqu'au {fin:%d/%m/%Y}.")
