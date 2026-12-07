from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.catalogue.models import Notice, Site, StatutExemplaire
from apps.catalogue.recherche import disponibilite, rechercher
from apps.catalogue.services import creer_notice

from .fabriques import bibliothecaire, exemplaire, site_buc


class RechercheTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()

    def creer(self, titre, **champs):
        auteurs = champs.pop("auteurs", [])
        sujets = champs.pop("sujets", [])
        return creer_notice({"titre": titre, **champs}, auteurs=auteurs, sujets=sujets, par=self.b)

    def test_recherche_insensible_aux_accents_et_a_la_casse(self):
        n = self.creer("Mémoire de fin d'études — Agronomie")
        self.assertEqual(list(rechercher("memoire AGRONOMIE")), [n])

    def test_tous_les_termes_requis(self):
        self.creer("Mémoire de fin d'études — Agronomie")
        self.assertEqual(list(rechercher("agronomie physique")), [])

    def test_recherche_par_auteur_et_sujet(self):
        n = self.creer("Hydrologie", auteurs=["Issa, Aïcha"], sujets=["Eau souterraine"])
        self.creer("Physique")
        self.assertEqual(list(rechercher("aicha")), [n])
        self.assertEqual(list(rechercher("souterraine")), [n])

    def test_filtre_type_et_annees(self):
        these = self.creer("Sols du Sahel", type_document="THESE", annee=2015)
        self.creer("Sols tropicaux", type_document="LIVRE", annee=2015)
        self.creer("Sols anciens", type_document="THESE", annee=1990)
        self.assertEqual(list(rechercher("sols", type_document="THESE", annee_min=2000, annee_max=2020)), [these])

    def test_filtre_disponible(self):
        dispo, reparation = self.creer("Chimie A"), self.creer("Chimie B")
        exemplaire(dispo)
        exemplaire(reparation, statut=StatutExemplaire.EN_REPARATION)
        self.assertEqual(list(rechercher("chimie", disponible=True)), [dispo])

    def test_filtre_site(self):
        fsa = Site.objects.create(code="FSA", libelle="Bibliothèque FSA")
        a, b = self.creer("Botanique A"), self.creer("Botanique B")
        exemplaire(a, site=fsa)
        exemplaire(b)
        exemplaire(b, site=fsa, statut=StatutExemplaire.RETIRE)
        self.assertEqual(list(rechercher("botanique", site="FSA")), [a])

    def test_sans_doublon_avec_plusieurs_exemplaires(self):
        n = self.creer("Statistique")
        exemplaire(n)
        exemplaire(n)
        self.assertEqual(list(rechercher("statistique", disponible=True)), [n])

    def test_sans_q_les_plus_recentes_d_abord(self):
        ancienne, recente = self.creer("Ancienne"), self.creer("Récente")
        Notice.objects.filter(pk=ancienne.pk).update(cree_le=timezone.now() - timedelta(days=3))
        self.assertEqual(list(rechercher()), [recente, ancienne])

    def test_avec_q_tri_par_titre(self):
        b, a = self.creer("Zoologie générale"), self.creer("Atlas de zoologie")
        self.assertEqual(list(rechercher("zoologie")), [a, b])


class DisponibiliteTests(TestCase):
    def test_disponibilite_exclut_retires_et_perdus(self):
        n = Notice.objects.create(titre="X")
        buc = site_buc()
        for statut in (StatutExemplaire.DISPONIBLE, StatutExemplaire.PRETE, StatutExemplaire.RETIRE, StatutExemplaire.PERDU):
            exemplaire(n, statut=statut)
        self.assertEqual(disponibilite(n), [{"site": buc, "total": 2, "disponibles": 1}])

    def test_sites_sans_exemplaire_omis_et_tries(self):
        n = Notice.objects.create(titre="X")
        Site.objects.create(code="VIDE", libelle="Annexe vide")
        fsa = Site.objects.create(code="FSA", libelle="Bibliothèque FSA")
        exemplaire(n)
        exemplaire(n, site=fsa)
        self.assertEqual([d["site"].code for d in disponibilite(n)], ["FSA", "BUC"])

    def test_notice_sans_exemplaire(self):
        self.assertEqual(disponibilite(Notice.objects.create(titre="X")), [])
