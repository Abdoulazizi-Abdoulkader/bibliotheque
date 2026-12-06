"""Dépôt d'un mémoire ou d'une thèse par l'étudiant (lot 6c, tâche 1)."""

from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.catalogue.tests.test_stockage import epub
from apps.common.services import ServiceError
from apps.depots import services
from apps.depots.models import Depot, StatutDepot

from .fabriques import agent, bibliothecaire, depot, donnees, etudiant, pdf


class DepotTests(TestCase):
    def test_etudiant_depose_un_memoire(self):
        d = depot()
        self.assertEqual(d.statut, StatutDepot.SOUMIS)
        self.assertEqual((d.entite_libelle, d.section_libelle, d.cycle), ("Faculté des sciences agronomiques", "Agronomie", "Master"))
        self.assertEqual(d.consentement_version, "2026-12")
        self.assertIsNotNone(d.consenti_le)
        self.assertEqual(d.diffusion, "COMMUNAUTE")
        self.assertEqual(d.mots_cles, ["irrigation", "Maggia", "gestion de l'eau"])
        self.assertTrue(d.fichier.name.endswith(".pdf"))
        self.assertNotIn("memoire", d.fichier.name)

    def test_etudiant_non_inscrit_peut_deposer(self):
        self.assertEqual(depot(etudiant(inscrit=False)).statut, StatutDepot.SOUMIS)

    def test_personnel_ne_depose_pas(self):
        with self.assertRaises(ServiceError) as e:
            services.deposer(agent(), donnees(), pdf(), attestations=True)
        self.assertEqual(e.exception.code, "depot_reserve_aux_etudiants")

    def test_consentement_obligatoire(self):
        with self.assertRaises(ServiceError) as e:
            services.deposer(etudiant(), donnees(), pdf(), attestations=False)
        self.assertEqual(e.exception.code, "consentement_requis")
        self.assertFalse(Depot.objects.exists())

    def test_embargo_sans_motif_refuse(self):
        with self.assertRaises(ServiceError) as e:
            depot(embargo_mois=12)
        self.assertEqual(e.exception.code, "motif_embargo_requis")
        with self.assertRaises(ServiceError) as e:
            depot(embargo_mois=7, motif_embargo="Brevet")
        self.assertEqual(e.exception.code, "embargo_inconnu")
        self.assertEqual(depot(embargo_mois=12, motif_embargo="Publication en cours").embargo_mois, 12)

    def test_seul_un_pdf_est_accepte(self):
        e = etudiant()
        for fichier, code in ((SimpleUploadedFile("t.epub", epub()), "pdf_requis"), (SimpleUploadedFile("t.txt", b"bonjour"), "type_non_accepte")):
            with self.subTest(code), self.assertRaises(ServiceError) as err:
                services.deposer(e, donnees(), fichier, attestations=True)
            self.assertEqual(err.exception.code, code)

    def test_controles_des_champs(self):
        demain = timezone.localdate() + timedelta(days=1)
        from datetime import date

        cas = [
            ({"date_soutenance": demain}, "date_soutenance_invalide"),
            ({"date_soutenance": date(1989, 12, 31)}, "date_soutenance_invalide"),
            ({"resume": "x" * 49}, "resume_trop_court"),
            ({"mots_cles": []}, "mots_cles_invalides"),
            ({"mots_cles": [f"mot{i}" for i in range(11)]}, "mots_cles_invalides"),
            ({"titre": "x" * 301}, "champ_trop_long"),
            ({"titre": "  "}, "titre_requis"),
            ({"co_auteurs": ["A", "B", "C", "D"]}, "co_auteurs_invalides"),
            ({"type_document": "LIVRE"}, "type_inconnu"),
            ({"diffusion": "TOUT"}, "diffusion_inconnue"),
            ({"licence": "GPL"}, "licence_inconnue"),
        ]
        for champs, code in cas:
            with self.subTest(code=code, champs=str(champs)[:40]), self.assertRaises(ServiceError) as e:
                depot(**champs)
            self.assertEqual(e.exception.code, code)

    def test_correction_repasse_en_soumis(self):
        d = depot()
        Depot.objects.filter(pk=d.pk).update(statut=StatutDepot.A_CORRIGER, motif_decision="Résumé incomplet")
        d.refresh_from_db()
        d = services.modifier_depot(d, donnees(resume="Résumé complété : " + "r" * 60), par=d.deposant, attestations=True)
        self.assertEqual(d.statut, StatutDepot.SOUMIS)
        self.assertTrue(d.resume.startswith("Résumé complété"))
        ancien = d.fichier.name
        d = services.modifier_depot(d, donnees(), pdf(), par=d.deposant, attestations=True)
        self.assertNotEqual(d.fichier.name, ancien)

    def test_seul_le_deposant_modifie(self):
        d = depot()
        with self.assertRaises(ServiceError) as e:
            services.modifier_depot(d, donnees(), par=etudiant(), attestations=True)
        self.assertEqual(e.exception.code, "depot_non_modifiable")

    def test_depot_valide_non_modifiable(self):
        d = depot()
        Depot.objects.filter(pk=d.pk).update(statut=StatutDepot.VALIDE)
        d.refresh_from_db()
        for action in (lambda: services.modifier_depot(d, donnees(), par=d.deposant, attestations=True), lambda: services.retirer_depot(d, par=d.deposant)):
            with self.assertRaises(ServiceError) as e:
                action()
            self.assertEqual(e.exception.code, "depot_non_modifiable")

    def test_retrait_par_l_etudiant(self):
        d = depot()
        self.assertEqual(services.retirer_depot(d, par=d.deposant).statut, StatutDepot.RETIRE)


class VuesTests(TestCase):
    def test_fichier_du_depot_reserve_au_deposant_et_a_la_bu(self):
        d = depot()
        url = reverse("depots:fichier", args=[d.pk])
        absent = reverse("depots:fichier", args=[99999])
        self.client.force_login(etudiant())
        r, r_absent = self.client.get(url), self.client.get(absent)
        self.assertEqual((r.status_code, r_absent.status_code), (404, 404))
        self.assertEqual(r.content, r_absent.content)
        self.assertEqual(self.client.get(reverse("depots:depot", args=[d.pk])).status_code, 404)
        for qui in (d.deposant, bibliothecaire()):
            self.client.force_login(qui)
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200)
            self.assertEqual((r["Content-Type"], r["Cache-Control"]), ("application/pdf", "private, no-store"))
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_formulaire_web_de_bout_en_bout(self):
        e = etudiant()
        self.client.force_login(e)
        self.assertContains(self.client.get(reverse("depots:mes_depots")), "Déposer")
        d = donnees()
        champs = {**d, "mots_cles": "irrigation ; Maggia ; gestion de l'eau", "co_auteurs": "", "date_soutenance": "2026-07-15",
                  "fichier": pdf(), "attestation_auteur": "on", "attestation_diffusion": "on"}
        r = self.client.post(reverse("depots:nouveau"), champs, follow=True)
        depot_cree = Depot.objects.get()
        self.assertRedirects(r, reverse("depots:depot", args=[depot_cree.pk]))
        self.assertContains(r, "Votre dépôt est enregistré")
        self.assertEqual(depot_cree.mots_cles, ["irrigation", "Maggia", "gestion de l'eau"])

    def test_formulaire_sans_attestation(self):
        self.client.force_login(etudiant())
        champs = {**donnees(), "mots_cles": "irrigation", "co_auteurs": "", "date_soutenance": "2026-07-15", "fichier": pdf()}
        r = self.client.post(reverse("depots:nouveau"), champs)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Depot.objects.exists())

    def test_personnel_n_a_pas_de_formulaire(self):
        self.client.force_login(agent())
        self.assertEqual(self.client.get(reverse("depots:nouveau")).status_code, 403)
