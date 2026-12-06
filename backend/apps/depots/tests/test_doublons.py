"""Recherche de sujets déjà traités, pour SysUDDM (lot 6c, tâche 4)."""

import hashlib
import re
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework_simplejwt.tokens import RefreshToken

from apps.catalogue.services import creer_notice
from apps.depots import doublons, services

from .fabriques import bibliothecaire, depot, etudiant

CLE = "cle-de-test-sysuddm"
CLES = {"sysuddm": hashlib.sha256(CLE.encode()).hexdigest()}


class ChercherTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()

    def notice(self, titre, type_document="THESE", sujets=(), annee=2024):
        return creer_notice({"titre": titre, "type_document": type_document, "annee": annee},
                            auteurs=["Zeinabou Hama"], sujets=list(sujets), par=self.b)

    def test_sujet_proche_trouve(self):
        n = self.notice("Gestion de l'eau d'irrigation dans la vallée de la Maggia")
        self.notice("Histoire de la ville de Maradi")
        r = doublons.chercher("irrigation vallée Maggia gestion eau")
        self.assertEqual(len(r), 1)
        self.assertGreaterEqual(r[0]["score"], 0.6)
        self.assertEqual((r[0]["titre"], r[0]["statut"], r[0]["auteurs"], r[0]["annee"], r[0]["type_document"]),
                         (n.titre, "CATALOGUE", ["Zeinabou Hama"], 2024, "THESE"))
        self.assertEqual(r[0]["url"], reverse("catalogue:notice", args=[n.pk]))

    def test_accents_et_mots_vides_ignores(self):
        self.notice("Étude de la qualité des eaux du fleuve Niger")
        r = doublons.chercher("QUALITE eaux fleuve niger")
        self.assertEqual(r[0]["score"], 1.0)
        self.assertEqual(doublons.chercher("étude de la"), [])

    def test_sujets_comptent(self):
        self.notice("Rendement du mil", sujets=["sécheresse", "Sahel"])
        self.assertGreaterEqual(doublons.chercher("mil secheresse Sahel rendement")[0]["score"], 0.9)

    def test_livres_exclus(self):
        self.notice("Gestion de l'eau d'irrigation", type_document="LIVRE")
        self.assertEqual(doublons.chercher("gestion eau irrigation"), [])

    def test_depot_en_cours_sans_auteur(self):
        d = depot(etudiant(nom_complet="Aïcha Issa"))
        r = doublons.chercher("irrigation Maggia gestion eau vallée")
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["statut"], r[0]["auteurs"], r[0]["url"], r[0]["entite"]), ("EN_COURS", [], None, d.entite_libelle))
        services.refuser(d, "Hors sujet", par=self.b)
        self.assertEqual(doublons.chercher("irrigation Maggia gestion eau vallée"), [])

    def test_seuil_et_limite(self):
        for i in range(12):
            self.notice(f"Irrigation goutte à goutte {i}")
        self.notice("Irrigation et économie rurale des oasis du Kawar")
        r = doublons.chercher("irrigation goutte goutte")
        self.assertEqual(len(r), 10)
        self.assertEqual([x["score"] for x in r], sorted((x["score"] for x in r), reverse=True))
        self.assertTrue(all(x["score"] >= 0.3 for x in r))
        self.assertEqual(len(doublons.chercher("irrigation goutte goutte", limite=3)), 3)

    def test_requete_vide(self):
        self.notice("Gestion de l'eau")
        for texte in ("", "   ", "de la du", "a b"):
            self.assertEqual(doublons.chercher(texte), [])


@override_settings(SERVICES_CLES=CLES)
class ApiTests(TestCase):
    url = "/api/v1/doublons/"

    def test_api_cle_requise(self):
        creer_notice({"titre": "Gestion de l'eau d'irrigation", "type_document": "MEMOIRE"}, auteurs=[], sujets=[], par=bibliothecaire())
        jeton = str(RefreshToken.for_user(etudiant()).access_token)
        for entetes in ({}, {"HTTP_X_CLE_SERVICE": "fausse"}, {"HTTP_AUTHORIZATION": f"Bearer {jeton}"}):
            with self.subTest(entetes=list(entetes)):
                r = self.client.get(self.url, {"q": "irrigation"}, **entetes)
                self.assertEqual(r.status_code, 401)
                self.assertEqual(r.json(), {"detail": "Clé de service invalide.", "code": "cle_invalide"})
        r = self.client.get(self.url, {"q": "gestion eau irrigation"}, HTTP_X_CLE_SERVICE=CLE)
        self.assertEqual(r.status_code, 200)
        resultat = r.json()["resultats"][0]
        self.assertEqual(resultat["statut"], "CATALOGUE")
        self.assertTrue(resultat["url"].startswith("http://testserver/catalogue/notice/"))

    def test_requete_trop_longue(self):
        r = self.client.get(self.url, {"q": "x" * 501}, HTTP_X_CLE_SERVICE=CLE)
        self.assertEqual((r.status_code, r.json()["code"]), (400, "requete_trop_longue"))

    @override_settings(SERVICES_CLES={})
    def test_aucune_cle_configuree(self):
        self.assertEqual(self.client.get(self.url, {"q": "eau"}, HTTP_X_CLE_SERVICE="").status_code, 401)


class CommandeTests(TestCase):
    def test_commande_cle_service(self):
        sortie = StringIO()
        call_command("cle_service", "--nom", "sysuddm", stdout=sortie)
        texte = sortie.getvalue()
        cle = re.search(r"Clé : (\S+)", texte).group(1)
        empreinte = re.search(r"SERVICES_CLES=sysuddm:([0-9a-f]{64})", texte).group(1)
        self.assertEqual(empreinte, hashlib.sha256(cle.encode()).hexdigest())
        self.assertGreaterEqual(len(cle), 40)
