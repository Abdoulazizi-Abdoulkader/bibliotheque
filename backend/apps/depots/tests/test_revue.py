"""Corrections de la revue finale du lot 6c."""

import xml.etree.ElementTree as ET
from datetime import timedelta

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.catalogue.services import ajouter_ressource, creer_notice, modifier_ressource
from apps.circulation import conservation
from apps.common.models import JournalActivite
from apps.common.services import ServiceError
from apps.depots import doublons, services
from apps.depots.models import Depot

from .fabriques import bibliothecaire, depot, donnees, etudiant, pdf

NS = {"o": "http://www.openarchives.org/OAI/2.0/"}


class OaiRobusteTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()

    def test_identifiants_non_ascii(self):
        d = depot()
        services.valider(d, par=self.b)
        for suffixe in ("²", "١", f"{d.pk}٠"):
            with self.subTest(suffixe=suffixe):
                r = self.client.get("/oai/", {"verb": "GetRecord", "metadataPrefix": "oai_dc",
                                              "identifier": f"oai:bibliotheque.uddm.edu.ne:depot/{suffixe}"})
                self.assertEqual(r.status_code, 200)
                self.assertEqual(ET.fromstring(r.content).find("o:error", NS).get("code"), "idDoesNotExist")

    def test_caracteres_de_controle_toujours_xml_valide(self):
        services.valider(depot(resume="Résumé copié d'un PDF\x0cavec un saut de page et\x01 des caractères de contrôle à retirer."), par=self.b)
        requetes = [
            {"verb": "ListRecords", "metadataPrefix": "oai_dc"},
            {"verb": "GetRecord", "identifier": "x\x0b", "metadataPrefix": "oai_dc"},
            {"verb": "ListRecords", "resumptionToken": "\x01"},
            {"verb": "ListIdentifiers", "metadataPrefix": "oai_dc", "set": "\x0c"},
        ]
        for params in requetes:
            with self.subTest(params=list(params.values())):
                ET.fromstring(self.client.get("/oai/", params).content)  # lève si mal formé


class DiffusionApresValidationTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()

    def test_catalogue_ne_peut_pas_elargir_un_depot(self):
        notice = services.valider(depot(diffusion="COMMUNAUTE", licence="TOUS_DROITS"), par=self.b)
        r = notice.ressources.get()
        for visibilite, mode in (("PUBLIC", "LECTURE_SEULE"), ("COMMUNAUTE", "TELECHARGEABLE")):
            with self.subTest(visibilite=visibilite, mode=mode), self.assertRaises(ServiceError) as e:
                modifier_ressource(r, libelle="Texte", visibilite=visibilite, mode=mode, categories=[], par=self.b)
            self.assertEqual(e.exception.code, "diffusion_elargie")
        modifier_ressource(r, libelle="Texte", visibilite="RESTREINT", mode="LECTURE_SEULE", categories=["ENSEIGNANT"], par=self.b)
        with self.assertRaises(ServiceError) as e:
            ajouter_ressource(notice, libelle="Annexe", visibilite="PUBLIC", mode="LECTURE_SEULE", fichier=pdf(), par=self.b)
        self.assertEqual(e.exception.code, "diffusion_elargie")

    def test_signalement_sans_document_ajoute(self):
        notice = services.valider(depot(diffusion="SIGNALEMENT"), par=self.b)
        with self.assertRaises(ServiceError) as e:
            ajouter_ressource(notice, libelle="Texte", visibilite="RESTREINT", mode="LECTURE_SEULE",
                              categories=["ENSEIGNANT"], fichier=pdf(), par=self.b)
        self.assertEqual(e.exception.code, "diffusion_elargie")

    def test_notice_sans_depot_inchangee(self):
        n = creer_notice({"titre": "Livre"}, auteurs=[], sujets=[], par=self.b)
        r = ajouter_ressource(n, libelle="T", visibilite="PUBLIC", mode="TELECHARGEABLE", fichier=pdf(), par=self.b)
        self.assertEqual(r.visibilite, "PUBLIC")


class ValidationConcurrenteTests(TestCase):
    def test_depot_modifie_entre_temps(self):
        b = bibliothecaire()
        d = depot()
        version = d.modifie_le.isoformat()
        services.modifier_depot(d, donnees(titre="Titre changé par l'étudiant"), par=d.deposant, attestations=True)
        with self.assertRaises(ServiceError) as e:
            services.valider(d, par=b, version=version)
        self.assertEqual(e.exception.code, "depot_modifie_entre_temps")
        d.refresh_from_db()
        services.valider(d, par=b, version=d.modifie_le.isoformat())

    def test_ecran_transmet_la_version(self):
        b = bibliothecaire()
        d = depot()
        self.client.force_login(b)
        page = self.client.get(reverse("depots_gestion:depot", args=[d.pk]))
        self.assertContains(page, 'name="version"')
        services.modifier_depot(d, donnees(), pdf(), par=d.deposant, attestations=True)
        r = self.client.post(reverse("depots_gestion:depot", args=[d.pk]), {
            "action": "valider", "version": page.context["form"].initial["version"], "titre": d.titre, "sous_titre": "",
            "resume": d.resume, "mots_cles": "irrigation", "cote": "", "diffusion": "COMMUNAUTE"})
        self.assertContains(r, "modifié par l")
        self.assertFalse(Depot.objects.get().notice_id)


class EmailsTests(TestCase):
    def test_emails_non_echappes(self):
        e = etudiant(nom_complet="Aïcha N'Diaye", email="a@etu.uddm.edu.ne")
        d = depot(e)
        with self.captureOnCommitCallbacks(execute=True):
            services.demander_correction(d, 'Ce n\'est pas la version "finale" <jury>', par=bibliothecaire())
        corps = mail.outbox[0].body
        self.assertIn("Aïcha N'Diaye", corps)
        self.assertIn("Gestion de l'eau", corps)
        self.assertIn('"finale" <jury>', corps)


class DoublonsTests(TestCase):
    def test_mot_frequent_ne_masque_pas_le_doublon(self):
        b = bibliothecaire()
        from apps.catalogue.models import Notice

        Notice.objects.bulk_create([Notice(titre=f"Niger region {i}", type_document="MEMOIRE", texte_recherche=f"niger region {i}")
                                    for i in range(520)])
        cible = creer_notice({"titre": "Zones humides du bassin de la Maggia au Niger", "type_document": "THESE"},
                             auteurs=[], sujets=[], par=b)
        r = doublons.chercher("zones humides bassin maggia niger")
        self.assertEqual(r[0]["url"], reverse("catalogue:notice", args=[cible.pk]))


class ConsentementEtDonneesTests(TestCase):
    def test_modification_reenregistre_le_consentement(self):
        d = depot()
        avant = d.consenti_le
        with self.assertRaises(ServiceError) as e:
            services.modifier_depot(d, donnees(diffusion="PUBLIC"), par=d.deposant, attestations=False)
        self.assertEqual(e.exception.code, "consentement_requis")
        with override_settings(CONSENTEMENT_VERSION="2027-01"):
            d = services.modifier_depot(d, donnees(diffusion="PUBLIC", licence="CC_BY"), par=d.deposant, attestations=True)
        self.assertEqual(d.consentement_version, "2027-01")
        self.assertGreater(d.consenti_le, avant)

    def test_actes_de_l_etudiant_purges_a_12_mois(self):
        self.assertIn("depot_soumis", conservation.ACTIONS_NOMINATIVES)
        depot()
        JournalActivite.objects.filter(action="depot_soumis").update(horodatage=timezone.now() - timedelta(days=400))
        conservation.anonymiser()
        self.assertFalse(JournalActivite.objects.filter(action="depot_soumis").exists())

    def test_confidentialite_parle_des_depots(self):
        r = self.client.get(reverse("confidentialite"))
        self.assertContains(r, "Mémoires et thèses déposés")
        self.assertContains(r, "OAI-PMH")
