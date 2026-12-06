from django.db import IntegrityError
from django.test import TestCase

from apps.comptes.models import Categorie, Fournisseur, Lecteur


def creer(**champs):
    valeurs = {"fournisseur": Fournisseur.ESCOLARITE, "sub": "UDDM26001", "categorie": Categorie.ETUDIANT}
    valeurs.update(champs)
    return Lecteur.objects.create(**valeurs)


class LecteurTests(TestCase):
    def test_username_derive_du_fournisseur_et_du_sub(self):
        self.assertEqual(creer().username, "escolarite:UDDM26001")

    def test_unicite_fournisseur_sub(self):
        creer()
        with self.assertRaises(IntegrityError):
            Lecteur.objects.create(fournisseur="escolarite", sub="UDDM26001", categorie="ETUDIANT", username="autre")

    def test_meme_sub_chez_deux_fournisseurs_admis(self):
        creer()
        creer(fournisseur=Fournisseur.ENT, categorie=Categorie.PAT)
        self.assertEqual(Lecteur.objects.count(), 2)

    def test_etudiant_non_inscrit_ne_peut_emprunter(self):
        self.assertFalse(creer(inscrit_annee_courante=False).peut_emprunter)

    def test_etudiant_inscrit_peut_emprunter(self):
        self.assertTrue(creer(inscrit_annee_courante=True).peut_emprunter)

    def test_personnel_peut_emprunter_sans_inscription(self):
        self.assertTrue(creer(fournisseur=Fournisseur.ENT, categorie=Categorie.PAT).peut_emprunter)

    def test_compte_technique_ne_peut_emprunter(self):
        self.assertFalse(creer(fournisseur=Fournisseur.LOCAL, sub="admin", categorie=Categorie.TECHNIQUE).peut_emprunter)

    def test_compte_inactif_ne_peut_emprunter(self):
        self.assertFalse(creer(inscrit_annee_courante=True, is_active=False).peut_emprunter)

    def test_str_prefere_le_nom_complet(self):
        self.assertEqual(str(creer(nom_complet="Aïcha Issa")), "Aïcha Issa")
        self.assertEqual(str(creer(sub="X1")), "escolarite:X1")
