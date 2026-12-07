from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from apps.common.services import ServiceError
from apps.catalogue.import_excel import MAX_LIGNES, importer, lire_classeur
from apps.catalogue.models import ImportEnAttente, Exemplaire, Notice, Site
from apps.catalogue.services import creer_notice

from .fabriques import bibliothecaire

ENTETES = ["titre", "auteurs", "annee", "isbn", "type", "exemplaires", "site"]


def classeur(lignes, entetes=ENTETES) -> BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.append(entetes)
    for ligne in lignes:
        ws.append(ligne)
    tampon = BytesIO()
    wb.save(tampon)
    tampon.seek(0)
    return tampon


class LectureTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()

    def test_import_simple(self):
        a = lire_classeur(classeur([["Hydrologie", "Issa, Aïcha; Garba, Moussa", 2019, "", "Livre", 2, "BUC"]]))
        self.assertEqual(a.erreurs, [])
        bilan = importer(a, par=self.b)
        self.assertEqual((bilan["notices"], bilan["exemplaires"]), (1, 2))
        self.assertEqual((bilan["premier_code"], bilan["dernier_code"]), ("EX0000001", "EX0000002"))
        n = Notice.objects.get()
        self.assertEqual([x.nom for x in n.auteurs_ordonnes()], ["Issa, Aïcha", "Garba, Moussa"])
        self.assertEqual(n.annee, 2019)

    def test_valeurs_par_defaut(self):
        a = lire_classeur(classeur([["Hydrologie"]], entetes=["titre"]))
        importer(a, par=self.b)
        n = Notice.objects.get()
        self.assertEqual((n.type_document, n.exemplaires.count(), n.exemplaires.get().site.code), ("LIVRE", 1, "BUC"))

    def test_import_tout_ou_rien_avec_erreurs_par_ligne(self):
        a = lire_classeur(classeur([
            ["Valide", "", 2019, "", "Livre", 1, "BUC"],
            ["", "Issa", 2019, "", "Livre", 1, "BUC"],
            ["ISBN faux", "", 2019, "123", "Livre", 1, "BUC"],
            ["Année en lettres", "", "deux mille", "", "Livre", 1, "BUC"],
            ["Type inconnu", "", 2019, "", "Roman", 1, "BUC"],
        ]))
        self.assertEqual([e.split(" :")[0] for e in a.erreurs], ["Ligne 3", "Ligne 4", "Ligne 5", "Ligne 6"])
        with self.assertRaises(ServiceError):
            importer(a, par=self.b)
        self.assertEqual(Notice.objects.count(), 0)

    def test_lignes_vides_ignorees(self):
        a = lire_classeur(classeur([["A"], [None], [""], ["B"]], entetes=["titre"]))
        self.assertEqual(a.erreurs, [])
        self.assertEqual([l.numero for l in a.lignes], [2, 5])

    def test_colonnes_dans_le_desordre(self):
        a = lire_classeur(classeur([[2019, "Hydrologie", "Issa, Aïcha"]], entetes=["Année", "TITRE", "Auteurs"]))
        self.assertEqual(a.erreurs, [])
        self.assertEqual(a.lignes[0].donnees["titre"], "Hydrologie")
        self.assertEqual(a.lignes[0].donnees["annee"], 2019)
        self.assertEqual(a.lignes[0].auteurs, ["Issa, Aïcha"])

    def test_type_par_libelle_accentue_ou_code(self):
        a = lire_classeur(classeur([["A", "Mémoire"], ["B", "THESE"]], entetes=["titre", "type"]))
        self.assertEqual([l.donnees["type_document"] for l in a.lignes], ["MEMOIRE", "THESE"])

    def test_isbn_numerique_accepte(self):
        a = lire_classeur(classeur([["A", 9782070368228]], entetes=["titre", "isbn"]))
        self.assertEqual(a.erreurs, [])
        self.assertEqual(a.lignes[0].donnees["isbn"], "9782070368228")

    def test_colonne_inconnue_avertit(self):
        a = lire_classeur(classeur([["A", "x"]], entetes=["titre", "prix"]))
        self.assertEqual(a.erreurs, [])
        self.assertTrue(any("prix" in av for av in a.avertissements))

    def test_sans_colonne_titre(self):
        a = lire_classeur(classeur([["Issa"]], entetes=["auteurs"]))
        self.assertTrue(any("titre" in e for e in a.erreurs))

    def test_isbn_existant_ajoute_des_exemplaires(self):
        existante = creer_notice({"titre": "Déjà là", "isbn": "9782070368228"}, auteurs=[], sujets=[], par=self.b)
        a = lire_classeur(classeur([["Autre titre", "978-2-07-036822-8", 3]], entetes=["titre", "isbn", "exemplaires"]))
        self.assertEqual(a.erreurs, [])
        self.assertTrue(any("Déjà là" in av for av in a.avertissements))
        importer(a, par=self.b)
        self.assertEqual(Notice.objects.count(), 1)
        self.assertEqual(existante.exemplaires.count(), 3)

    def test_isbn_double_dans_le_fichier(self):
        a = lire_classeur(classeur([["A", "9782070368228"], ["B", "978-2-07-036822-8"]], entetes=["titre", "isbn"]))
        self.assertEqual([e.split(" :")[0] for e in a.erreurs], ["Ligne 3"])

    def test_site_inconnu(self):
        a = lire_classeur(classeur([["A", "XYZ"]], entetes=["titre", "site"]))
        self.assertEqual(a.erreurs, ["Ligne 2 : site « XYZ » inconnu ou fermé."])

    def test_nombre_d_exemplaires_invalide(self):
        a = lire_classeur(classeur([["A", 500], ["B", "trois"], ["C", 0]], entetes=["titre", "exemplaires"]))
        self.assertEqual([e.split(" :")[0] for e in a.erreurs], ["Ligne 2", "Ligne 3"])

    def test_fichier_illisible(self):
        a = lire_classeur(BytesIO(b"pas un classeur"))
        self.assertEqual(len(a.erreurs), 1)
        self.assertEqual(a.lignes, [])

    def test_plus_de_2000_lignes(self):
        a = lire_classeur(classeur([[f"Titre {i}"] for i in range(MAX_LIGNES + 1)], entetes=["titre"]))
        self.assertEqual(len(a.erreurs), 1)
        self.assertIn(str(MAX_LIGNES), a.erreurs[0])

    def test_analyse_perimee_a_la_confirmation(self):
        a = lire_classeur(classeur([["A", "BUC"]], entetes=["titre", "site"]))
        Site.objects.filter(code="BUC").update(actif=False)
        with self.assertRaises(ServiceError):
            importer(a, par=self.b)
        self.assertEqual(Notice.objects.count(), 0)


class ParcoursWebTests(TestCase):
    url = reverse("gestion:import")

    def setUp(self):
        self.client.force_login(bibliothecaire())

    def envoyer(self, lignes, entetes=ENTETES):
        fichier = SimpleUploadedFile("catalogue.xlsx", classeur(lignes, entetes).read())
        return self.client.post(self.url, {"fichier": fichier})

    def test_parcours_web_apercu_puis_confirmation(self):
        r = self.envoyer([["Hydrologie", "", 2019, "", "Livre", 2, "BUC"]])
        self.assertContains(r, "Hydrologie")
        self.assertContains(r, "Confirmer")
        self.assertEqual(Notice.objects.count(), 0)
        r = self.client.post(self.url, {"confirmer": "1", "jeton": r.context["jeton"]}, follow=True)
        self.assertEqual(Notice.objects.count(), 1)
        self.assertEqual(Exemplaire.objects.count(), 2)
        self.assertContains(r, "1 notice")
        self.assertContains(r, reverse("gestion:etiquettes"))
        self.assertFalse(ImportEnAttente.objects.exists())

    def test_erreurs_affichees_rien_ecrit(self):
        r = self.envoyer([["", "", 2019, "", "Livre", 1, "BUC"]])
        self.assertContains(r, "Ligne 2")
        self.assertNotContains(r, "Confirmer")
        self.assertEqual(Notice.objects.count(), 0)

    def test_confirmation_sans_apercu(self):
        r = self.client.post(self.url, {"confirmer": "1"}, follow=True)
        self.assertContains(r, "aperçu")
        self.assertEqual(Notice.objects.count(), 0)

    def test_modele_telechargeable(self):
        r = self.client.get(reverse("gestion:import_modele"))
        self.assertEqual(r.status_code, 200)
        ws = load_workbook(BytesIO(r.content)).active
        entetes = [c.value for c in ws[1]]
        self.assertEqual(entetes[:3], ["titre", "sous_titre", "auteurs"])
        self.assertIn("exemplaires", entetes)

    def test_import_reserve(self):
        from .fabriques import etudiant

        self.client.force_login(etudiant())
        self.assertEqual(self.client.get(self.url).status_code, 403)
