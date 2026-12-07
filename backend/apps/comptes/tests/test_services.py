from django.test import TestCase

from apps.common.models import JournalActivite
from apps.common.services import ServiceError
from apps.comptes.models import Lecteur
from apps.comptes.services import synchroniser_lecteur

from .donnees import USERINFO_AGENT, USERINFO_ETUDIANT


class SynchroniserLecteurTests(TestCase):
    def test_etudiant_inscrit(self):
        l = synchroniser_lecteur("escolarite", USERINFO_ETUDIANT)
        self.assertEqual((l.categorie, l.inscrit_annee_courante, l.annee_academique), ("ETUDIANT", True, "2026-2027"))
        self.assertEqual((l.nom_complet, l.email), ("Aïcha Issa", "aicha.issa@etu.uddm.edu.ne"))
        self.assertEqual((l.entite_code, l.section_code, l.section_libelle, l.cycle), ("FSA", "L1AGRO", "Licence 1 Agronomie", "LICENCE"))
        self.assertFalse(l.has_usable_password())
        self.assertIsNotNone(l.derniere_synchro)

    def test_agent_enseignant(self):
        l = synchroniser_lecteur("ent", USERINFO_AGENT)
        self.assertEqual((l.categorie, l.entite_libelle), ("ENSEIGNANT", "Faculté des sciences agronomiques"))
        self.assertFalse(l.inscrit_annee_courante)

    def test_agent_administratif(self):
        l = synchroniser_lecteur("ent", {**USERINFO_AGENT, "est_enseignant": False})
        self.assertEqual(l.categorie, "PAT")

    def test_meme_sub_deux_fournisseurs_deux_lecteurs(self):
        a = synchroniser_lecteur("escolarite", USERINFO_ETUDIANT)
        b = synchroniser_lecteur("ent", USERINFO_AGENT)
        self.assertNotEqual(a.pk, b.pk)
        self.assertEqual(Lecteur.objects.count(), 2)
        self.assertEqual(a.categorie, "ETUDIANT")

    def test_resynchronisation_met_a_jour_sans_dupliquer(self):
        a = synchroniser_lecteur("escolarite", USERINFO_ETUDIANT)
        uddm = {**USERINFO_ETUDIANT["uddm"], "inscrit_annee_courante": False}
        b = synchroniser_lecteur("escolarite", {**USERINFO_ETUDIANT, "uddm": uddm})
        self.assertEqual(a.pk, b.pk)
        self.assertFalse(b.inscrit_annee_courante)
        self.assertEqual(Lecteur.objects.count(), 1)

    def test_etudiant_sans_inscription(self):
        uddm = {"profil": "ETUDIANT", "entite": None, "section": None, "cycle": None, "annee": None}
        l = synchroniser_lecteur("escolarite", {**USERINFO_ETUDIANT, "uddm": uddm})
        self.assertEqual((l.entite_code, l.section_code, l.cycle, l.annee_academique), ("", "", "", ""))
        self.assertFalse(l.inscrit_annee_courante)

    def test_portee_uddm_absente(self):
        infos = {k: v for k, v in USERINFO_ETUDIANT.items() if k != "uddm"}
        l = synchroniser_lecteur("escolarite", infos)
        self.assertFalse(l.inscrit_annee_courante)

    def test_actif_faux_refuse_et_desactive(self):
        l = synchroniser_lecteur("escolarite", USERINFO_ETUDIANT)
        with self.assertRaises(ServiceError) as c:
            synchroniser_lecteur("escolarite", {**USERINFO_ETUDIANT, "actif": False})
        self.assertEqual(c.exception.code, "compte_ferme")
        l.refresh_from_db()
        self.assertFalse(l.is_active)

    def test_actif_faux_ne_cree_pas_de_compte(self):
        with self.assertRaises(ServiceError):
            synchroniser_lecteur("escolarite", {**USERINFO_ETUDIANT, "actif": False})
        self.assertEqual(Lecteur.objects.count(), 0)

    def test_compte_rouvert_reactive(self):
        synchroniser_lecteur("escolarite", USERINFO_ETUDIANT)
        with self.assertRaises(ServiceError):
            synchroniser_lecteur("escolarite", {**USERINFO_ETUDIANT, "actif": False})
        self.assertTrue(synchroniser_lecteur("escolarite", USERINFO_ETUDIANT).is_active)

    def test_sub_vide_refuse(self):
        for sub in ("", "   ", None):
            with self.assertRaises(ServiceError) as c:
                synchroniser_lecteur("escolarite", {**USERINFO_ETUDIANT, "sub": sub})
            self.assertEqual(c.exception.code, "identite_incomplete")
        self.assertEqual(Lecteur.objects.count(), 0)

    def test_fournisseur_local_refuse(self):
        with self.assertRaises(ServiceError) as c:
            synchroniser_lecteur("local", USERINFO_ETUDIANT)
        self.assertEqual(c.exception.code, "fournisseur_inconnu")

    def test_journal_ecrit(self):
        l = synchroniser_lecteur("escolarite", USERINFO_ETUDIANT)
        synchroniser_lecteur("escolarite", USERINFO_ETUDIANT)
        actions = list(JournalActivite.objects.order_by("pk").values_list("action", flat=True))
        self.assertEqual(actions, ["connexion_sso_creation", "connexion_sso_maj"])
        self.assertEqual(JournalActivite.objects.first().acteur, l)
