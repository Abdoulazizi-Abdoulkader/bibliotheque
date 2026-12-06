"""Stockage protégé et contrôle du contenu des fichiers déposés."""

import zipfile
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings

from apps.common.services import ServiceError
from apps.catalogue.stockage import nom_de_stockage, stockage_protege, valider_fichier


def fichier(contenu: bytes, nom="document.pdf"):
    return SimpleUploadedFile(nom, contenu)


def zip_avec(membres: dict) -> bytes:
    tampon = BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        for nom, contenu in membres.items():
            z.writestr(nom, contenu)
    return tampon.getvalue()


def epub() -> bytes:
    return zip_avec({"mimetype": "application/epub+zip", "META-INF/container.xml": "<container/>"})


def zip_quelconque() -> bytes:
    return zip_avec({"lisez-moi.txt": "bonjour"})


class ValiderFichierTests(SimpleTestCase):
    def test_pdf_reconnu(self):
        self.assertEqual(valider_fichier(fichier(b"%PDF-1.7\n...")), ("PDF", 12))

    def test_epub_reconnu(self):
        contenu = epub()
        self.assertEqual(valider_fichier(fichier(contenu, nom="livre.epub")), ("EPUB", len(contenu)))

    def test_contenu_verifie_pas_l_extension(self):
        for contenu in (b"MZ\x90\x00exe", b"<html><script>", zip_quelconque()):
            with self.subTest(contenu=contenu[:8]), self.assertRaises(ServiceError) as c:
                valider_fichier(fichier(contenu, nom="these.pdf"))
            self.assertEqual(c.exception.code, "type_non_accepte")

    def test_pdf_nomme_epub_reste_un_pdf(self):
        self.assertEqual(valider_fichier(fichier(b"%PDF-1.4", nom="x.epub"))[0], "PDF")

    def test_fichier_vide(self):
        with self.assertRaises(ServiceError) as c:
            valider_fichier(fichier(b""))
        self.assertEqual(c.exception.code, "fichier_vide")

    @override_settings(RESSOURCE_TAILLE_MAX=100)
    def test_taille_maximale(self):
        with self.assertRaises(ServiceError) as c:
            valider_fichier(fichier(b"%PDF-" + b"x" * 96))
        self.assertEqual(c.exception.code, "fichier_trop_gros")
        self.assertIn("Mo", c.exception.message)
        self.assertEqual(valider_fichier(fichier(b"%PDF-" + b"x" * 95)), ("PDF", 100))

    def test_fichier_rembobine(self):
        f = fichier(b"%PDF-1.7 contenu")
        valider_fichier(f)
        self.assertEqual(f.read(), b"%PDF-1.7 contenu")


class StockageTests(SimpleTestCase):
    def test_nom_de_stockage_aleatoire(self):
        a, b = nom_de_stockage("PDF"), nom_de_stockage("PDF")
        self.assertNotEqual(a, b)
        self.assertRegex(a, r"^ressources/[0-9a-f]{32}\.pdf$")
        self.assertRegex(nom_de_stockage("EPUB"), r"^ressources/[0-9a-f]{32}\.epub$")

    def test_stockage_hors_media(self):
        emplacement = Path(stockage_protege.location).resolve()
        self.assertEqual(emplacement, Path(settings.PROTEGE_ROOT).resolve())
        self.assertFalse(emplacement.is_relative_to(Path(settings.MEDIA_ROOT).resolve()))
        with self.assertRaises(ValueError):
            stockage_protege.url("ressources/x.pdf")

    def test_stockage_suit_les_reglages(self):
        with override_settings(PROTEGE_ROOT="/tmp/ailleurs-protege"):
            self.assertEqual(stockage_protege.location, "/tmp/ailleurs-protege")
