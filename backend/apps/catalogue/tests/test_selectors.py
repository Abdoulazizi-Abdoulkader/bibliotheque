"""Règle de lecture unique des documents numériques : `peut_lire`, `raison_refus`, `ressources_listees`."""

from django.contrib.auth.models import AnonymousUser
from django.test import TestCase

from apps.catalogue.models import NatureRessource, RessourceNumerique
from apps.catalogue.selectors import est_membre_en_regle, peut_lire, raison_refus, ressources_listees
from apps.comptes.models import Categorie, Fournisseur

from .fabriques import bibliothecaire, lecteur, notice

CAS = [  # (visibilite, categories, lecteur, attendu)
    ("PUBLIC", [], "anonyme", True),
    ("PUBLIC", [], "etudiant_non_inscrit", True),
    ("COMMUNAUTE", [], "anonyme", False),
    ("COMMUNAUTE", [], "etudiant_inscrit", True),
    ("COMMUNAUTE", [], "etudiant_non_inscrit", False),
    ("COMMUNAUTE", [], "pat", True),
    ("COMMUNAUTE", [], "technique", False),
    ("COMMUNAUTE", [], "inactif", False),
    ("RESTREINT", ["ENSEIGNANT"], "enseignant", True),
    ("RESTREINT", ["ENSEIGNANT"], "etudiant_inscrit", False),
    ("RESTREINT", ["ENSEIGNANT", "ETUDIANT"], "etudiant_inscrit", True),
    ("RESTREINT", ["ETUDIANT"], "etudiant_non_inscrit", False),
    ("RESTREINT", ["ENSEIGNANT"], "bibliothecaire_pat", True),  # personnel de la BU
]


def etudiant(inscrit: bool):
    l = lecteur(categorie=Categorie.ETUDIANT, fournisseur=Fournisseur.ESCOLARITE)
    l.inscrit_annee_courante = inscrit
    l.save()
    return l


class LectureTests(TestCase):
    def setUp(self):
        inactif = lecteur(categorie=Categorie.PAT)
        inactif.is_active = False
        inactif.save()
        self.lecteurs = {
            "anonyme": AnonymousUser(),
            "etudiant_inscrit": etudiant(True),
            "etudiant_non_inscrit": etudiant(False),
            "pat": lecteur(categorie=Categorie.PAT),
            "enseignant": lecteur(categorie=Categorie.ENSEIGNANT),
            "technique": lecteur(categorie=Categorie.TECHNIQUE, fournisseur=Fournisseur.LOCAL),
            "inactif": inactif,
            "bibliothecaire_pat": bibliothecaire(),
        }
        self.notice = notice()

    def ressource(self, visibilite="COMMUNAUTE", categories=(), **champs):
        return RessourceNumerique.objects.create(
            notice=self.notice, nature=NatureRessource.PDF, visibilite=visibilite, categories=list(categories), **champs
        )

    def test_matrice_peut_lire(self):
        for visibilite, categories, qui, attendu in CAS:
            with self.subTest(visibilite=visibilite, categories=categories, qui=qui):
                self.assertIs(peut_lire(self.lecteurs[qui], self.ressource(visibilite, categories)), attendu)

    def test_membre_en_regle(self):
        self.assertFalse(est_membre_en_regle(None))
        self.assertTrue(est_membre_en_regle(self.lecteurs["enseignant"]))
        self.assertFalse(est_membre_en_regle(self.lecteurs["etudiant_non_inscrit"]))

    def test_ressource_retiree_illisible_sauf_personnel(self):
        r = self.ressource("PUBLIC", retiree=True)
        self.assertFalse(peut_lire(self.lecteurs["anonyme"], r))
        self.assertFalse(peut_lire(self.lecteurs["enseignant"], r))
        self.assertTrue(peut_lire(self.lecteurs["bibliothecaire_pat"], r))

    def test_raisons_de_refus(self):
        communaute, restreinte = self.ressource(), self.ressource("RESTREINT", ["ENSEIGNANT", "PAT"])
        self.assertEqual(raison_refus(self.lecteurs["anonyme"], communaute), "Connectez-vous pour consulter ce document.")
        self.assertEqual(
            raison_refus(self.lecteurs["etudiant_non_inscrit"], communaute),
            "Réservé aux membres de l'UDDM inscrits cette année.",
        )
        self.assertEqual(
            raison_refus(self.lecteurs["etudiant_inscrit"], restreinte),
            "Réservé aux : Enseignant, Personnel administratif et technique.",
        )
        self.assertIsNone(raison_refus(self.lecteurs["pat"], restreinte))

    def test_ressources_listees_cache_les_retirees(self):
        visible = self.ressource("PUBLIC")
        retiree = self.ressource("PUBLIC", retiree=True)
        refusee = self.ressource()
        pour_anonyme = ressources_listees(self.notice, self.lecteurs["anonyme"])
        self.assertEqual([e["ressource"] for e in pour_anonyme], [visible, refusee])
        self.assertEqual([e["lisible"] for e in pour_anonyme], [True, False])
        self.assertEqual(pour_anonyme[1]["raison"], "Connectez-vous pour consulter ce document.")
        pour_bu = ressources_listees(self.notice, self.lecteurs["bibliothecaire_pat"])
        self.assertEqual([e["ressource"] for e in pour_bu], [visible, retiree, refusee])
