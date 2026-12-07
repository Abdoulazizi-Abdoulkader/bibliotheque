"""Services d'écriture des documents numériques."""

import shutil
import tempfile
from pathlib import Path
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from apps.common.models import JournalActivite
from apps.common.services import ServiceError
from apps.catalogue.models import ConsultationJournaliere, ModeAcces, RessourceNumerique, Visibilite
from apps.catalogue.services import (
    ajouter_ressource,
    compter_consultation,
    modifier_ressource,
    retablir_ressource,
    retirer_ressource,
)

from .fabriques import bibliothecaire, etudiant, notice
from .test_stockage import epub

PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


def pdf(nom="memoire.pdf", contenu=PDF):
    return SimpleUploadedFile(nom, contenu)


class RessourcesTests(TestCase):
    def setUp(self):
        dossier = tempfile.mkdtemp(prefix="bu-test-")
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        reglage = override_settings(PROTEGE_ROOT=dossier)
        reglage.enable()
        self.addCleanup(reglage.disable)
        self.dossier = Path(dossier)
        self.b = bibliothecaire()
        self.n = notice(titre="Hydrologie du Niger")

    def ajouter(self, **champs):
        valeurs = {"libelle": "Texte intégral", "visibilite": Visibilite.COMMUNAUTE, "mode": ModeAcces.LECTURE_SEULE, "par": self.b}
        valeurs.update(champs)
        return ajouter_ressource(self.n, **valeurs)

    def assertCode(self, code, **champs):
        with self.assertRaises(ServiceError) as c:
            self.ajouter(**champs)
        self.assertEqual(c.exception.code, code)

    def test_ajouter_un_pdf(self):
        r = self.ajouter(fichier=pdf(nom="../../settings.py"))
        self.assertEqual((r.nature, r.taille, r.ajoutee_par), ("PDF", len(PDF), self.b))
        self.assertRegex(r.fichier.name, r"^ressources/[0-9a-f]{32}\.pdf$")
        chemin = self.dossier / r.fichier.name
        self.assertEqual(chemin.read_bytes(), PDF)
        self.assertTrue(JournalActivite.objects.filter(action="ressource_ajoutee", objet_id=str(r.pk)).exists())

    def test_ajouter_un_epub_telechargeable(self):
        r = self.ajouter(fichier=SimpleUploadedFile("l.epub", epub()), mode=ModeAcces.TELECHARGEABLE)
        self.assertEqual(r.nature, "EPUB")
        self.assertTrue(r.fichier.name.endswith(".epub"))

    def test_ajouter_un_lien(self):
        r = self.ajouter(url="https://revues.uddm.edu.ne/article/12")
        self.assertEqual((r.nature, r.url, r.fichier.name), ("LIEN", "https://revues.uddm.edu.ne/article/12", ""))

    def test_lien_http_refuse(self):
        for url in ("http://exemple.ne/a.pdf", "javascript:alert(1)", "ftp://x"):
            with self.subTest(url=url):
                self.assertCode("url_non_securisee", url=url)

    def test_source_requise_et_unique(self):
        self.assertCode("source_requise")
        self.assertCode("source_requise", fichier=pdf(), url="https://exemple.ne/")

    def test_restreint_sans_categorie(self):
        self.assertCode("categories_requises", fichier=pdf(), visibilite=Visibilite.RESTREINT)

    def test_categorie_inconnue(self):
        self.assertCode("categorie_inconnue", fichier=pdf(), visibilite=Visibilite.RESTREINT, categories=["MARTIEN"])

    def test_visibilite_ou_mode_inconnus(self):
        self.assertCode("visibilite_inconnue", fichier=pdf(), visibilite="SECRET")
        self.assertCode("mode_inconnu", fichier=pdf(), mode="IMPRIMER")

    def test_epub_en_lecture_seule_refuse(self):
        self.assertCode("epub_telechargeable_seulement", fichier=SimpleUploadedFile("l.epub", epub()))

    def test_libelle_trop_long(self):
        self.assertCode("champ_trop_long", fichier=pdf(), libelle="x" * 151)

    def test_rien_n_est_ecrit_en_cas_de_refus(self):
        self.assertCode("type_non_accepte", fichier=pdf(contenu=b"MZ executable"))
        self.assertCode("categories_requises", fichier=pdf(), visibilite=Visibilite.RESTREINT)
        self.assertEqual(RessourceNumerique.objects.count(), 0)
        self.assertEqual(list(self.dossier.rglob("*.*")), [])

    def test_lecteur_sans_droit_refuse(self):
        self.assertCode("interdit", fichier=pdf(), par=etudiant())
        self.assertEqual(list(self.dossier.rglob("*.*")), [])

    def test_categories_ignorees_hors_restreint(self):
        r = self.ajouter(fichier=pdf(), categories=["ENSEIGNANT"])
        self.assertEqual(r.categories, [])

    def test_modifier_l_acces(self):
        r = self.ajouter(fichier=pdf())
        modifier_ressource(r, libelle="Version auteur", visibilite=Visibilite.RESTREINT, mode=ModeAcces.TELECHARGEABLE,
                           categories=["ENSEIGNANT"], par=self.b)
        r.refresh_from_db()
        self.assertEqual((r.libelle, r.visibilite, r.mode, r.categories), ("Version auteur", "RESTREINT", "TELECHARGEABLE", ["ENSEIGNANT"]))
        with self.assertRaises(ServiceError) as c:
            modifier_ressource(r, libelle="x", visibilite=Visibilite.RESTREINT, mode=ModeAcces.LECTURE_SEULE, categories=[], par=self.b)
        self.assertEqual(c.exception.code, "categories_requises")

    def test_lien_toujours_en_lecture(self):
        # Un lien n'a rien à télécharger : le mode n'a pas de sens, il est posé à LECTURE_SEULE.
        r = self.ajouter(url="https://exemple.ne/", mode=ModeAcces.TELECHARGEABLE)
        self.assertEqual(r.mode, ModeAcces.LECTURE_SEULE)

    def test_retirer_puis_retablir(self):
        r = self.ajouter(fichier=pdf())
        retirer_ressource(r, par=self.b)
        r.refresh_from_db()
        self.assertTrue(r.retiree)
        self.assertTrue((self.dossier / r.fichier.name).exists())  # le fichier reste (traçabilité)
        retablir_ressource(r, par=self.b)
        r.refresh_from_db()
        self.assertFalse(r.retiree)
        actions = list(JournalActivite.objects.filter(objet_id=str(r.pk)).values_list("action", flat=True))
        self.assertIn("ressource_retiree", actions)
        self.assertIn("ressource_retablie", actions)

    def test_compter_deux_fois_le_meme_jour(self):
        r = self.ajouter(fichier=pdf())
        compter_consultation(r)
        compter_consultation(r)
        self.assertEqual(list(ConsultationJournaliere.objects.values_list("nombre", flat=True)), [2])

    def test_compter_consultation_ne_leve_jamais(self):
        r = self.ajouter(fichier=pdf())
        with mock.patch.object(ConsultationJournaliere.objects, "get_or_create", side_effect=RuntimeError("base en panne")), \
                self.assertLogs("bibliotheque.consultations", level="ERROR"):
            compter_consultation(r)
