"""Défauts relevés par la relecture finale du lot 3 : chaque test les reproduit."""

from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from apps.common.services import ServiceError
from apps.common.texte import normaliser
from apps.catalogue import import_excel
from apps.catalogue.import_excel import importer, lire_classeur
from apps.catalogue.models import Exemplaire, Notice, Site, StatutExemplaire
from apps.catalogue.recherche import rechercher
from apps.catalogue.services import creer_notice

from .fabriques import bibliothecaire, exemplaire, site_buc
from .test_import import classeur


class DoubleConfirmationTests(TestCase):
    """Important 1 : deux confirmations concurrentes importaient le fichier deux fois."""

    def test_double_confirmation_n_importe_qu_une_fois(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_login(bibliothecaire())
        url = reverse("gestion:import")
        fichier = SimpleUploadedFile("c.xlsx", classeur([["Doublon import"]], entetes=["titre"]).read())
        apercu = self.client.post(url, {"fichier": fichier})
        jeton = apercu.context["jeton"]
        session_avant = dict(self.client.session)  # la seconde requête a lu la session avant la première
        self.client.post(url, {"confirmer": "1", "jeton": jeton})
        session = self.client.session
        session.update(session_avant)
        session.save()
        r = self.client.post(url, {"confirmer": "1", "jeton": jeton}, follow=True)
        self.assertEqual(Notice.objects.filter(titre="Doublon import").count(), 1)
        self.assertContains(r, "déjà été importé")

    def test_jeton_d_un_autre_bibliothecaire_refuse(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        url = reverse("gestion:import")
        self.client.force_login(bibliothecaire())
        fichier = SimpleUploadedFile("c.xlsx", classeur([["A"]], entetes=["titre"]).read())
        jeton = self.client.post(url, {"fichier": fichier}).context["jeton"]
        self.client.force_login(bibliothecaire())
        self.client.post(url, {"confirmer": "1", "jeton": jeton})
        self.assertEqual(Notice.objects.count(), 0)


class LongueursTests(TestCase):
    """Important 2 : une saisie trop longue passait sous SQLite et ferait une 500 sur MariaDB."""

    def setUp(self):
        self.b = bibliothecaire()

    def test_titre_trop_long(self):
        with self.assertRaises(ServiceError) as c:
            creer_notice({"titre": "x" * 301}, auteurs=[], sujets=[], par=self.b)
        self.assertEqual(c.exception.code, "champ_trop_long")
        self.assertIn("301", c.exception.message)

    def test_auteur_et_sujet_trop_longs(self):
        for auteurs, sujets in ((["x" * 201], []), ([], ["x" * 151])):
            with self.assertRaises(ServiceError) as c:
                creer_notice({"titre": "T"}, auteurs=auteurs, sujets=sujets, par=self.b)
            self.assertEqual(c.exception.code, "champ_trop_long")
        self.assertEqual(Notice.objects.count(), 0)

    def test_import_signale_la_ligne_trop_longue(self):
        a = lire_classeur(classeur([["x" * 301, "Court"], ["Titre", "a" * 201]], entetes=["titre", "auteurs"]))
        self.assertEqual([e.split(" :")[0] for e in a.erreurs], ["Ligne 2", "Ligne 3"])
        self.assertIn("trop long", a.erreurs[0])

    def test_formulaire_auteur_trop_long_n_ecrit_rien(self):
        self.client.force_login(self.b)
        r = self.client.post(
            reverse("gestion:notice_nouvelle"),
            {"titre": "T", "auteurs": "x" * 201, "type_document": "LIVRE", "langue": "Français", "nombre_exemplaires": 0},
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Notice.objects.count(), 0)


class AdminLectureSeuleTests(TestCase):
    """Important 3 : l'admin Django écrivait sans les services (recherche périmée, sans journal)."""

    def setUp(self):
        su = get_user_model().objects.create(fournisseur="local", sub="su", categorie="TECHNIQUE", is_staff=True, is_superuser=True)
        self.client.force_login(su)
        self.n = Notice.objects.create(titre="Ancien titre")

    def test_ajout_et_modification_refuses(self):
        for nom in ("notice", "site", "exemplaire"):
            self.assertEqual(self.client.get(f"/admin/catalogue/{nom}/add/").status_code, 403, nom)
        r = self.client.post(f"/admin/catalogue/notice/{self.n.pk}/change/", {"titre": "Nouveau titre"})
        self.n.refresh_from_db()
        self.assertEqual(self.n.titre, "Ancien titre")
        self.assertNotEqual(r.status_code, 302)

    def test_suppression_refusee(self):
        self.assertEqual(self.client.get(f"/admin/catalogue/notice/{self.n.pk}/delete/").status_code, 403)

    def test_consultation_possible(self):
        self.assertEqual(self.client.get(f"/admin/catalogue/notice/{self.n.pk}/change/").status_code, 200)


class FiltresCombinesTests(TestCase):
    """Important 4 : « Disponible » + « Site » devait vouloir dire disponible DANS ce site."""

    def test_disponible_dans_le_site_choisi(self):
        b = bibliothecaire()
        fac = Site.objects.create(code="FAC", libelle="Bibliothèque FAC")
        piege = creer_notice({"titre": "Géologie A"}, auteurs=[], sujets=[], par=b)
        exemplaire(piege, site=fac, statut=StatutExemplaire.PRETE)
        exemplaire(piege)  # disponible, mais à la BU centrale
        bonne = creer_notice({"titre": "Géologie B"}, auteurs=[], sujets=[], par=b)
        exemplaire(bonne, site=fac)
        self.assertEqual(list(rechercher("geologie", site="FAC", disponible=True)), [bonne])


class VerrouImportTests(TestCase):
    """Important 5 : les codes d'un import se réservent d'un coup, hors de la longue transaction."""

    def test_codes_reserves_en_une_fois_avant_l_import(self):
        b = bibliothecaire()
        a = lire_classeur(classeur([["A", 2], ["B", 3], ["C", 0]], entetes=["titre", "exemplaires"]))
        with mock.patch("apps.catalogue.import_excel.prochains_codes", wraps=import_excel.prochains_codes) as reserve:
            bilan = importer(a, par=b)
        reserve.assert_called_once_with(5)
        self.assertEqual(bilan["exemplaires"], 5)
        self.assertEqual(sorted(Exemplaire.objects.values_list("code_barres", flat=True)), [f"EX000000{i}" for i in range(1, 6)])

    def test_import_echoue_ne_laisse_rien_mais_consomme_ses_codes(self):
        b = bibliothecaire()
        a = lire_classeur(classeur([["A", 2, "BUC"]], entetes=["titre", "exemplaires", "site"]))
        Site.objects.filter(code="BUC").update(actif=False)
        with self.assertRaises(ServiceError):
            importer(a, par=b)
        self.assertEqual((Notice.objects.count(), Exemplaire.objects.count()), (0, 0))


class LigaturesTests(SimpleTestCase):
    """Relevé mineur, reclassé : « coeur » doit trouver « cœur »."""

    def test_ligatures(self):
        self.assertEqual(normaliser("Œuvres du cœur, Ægée, Straße"), "oeuvres du coeur aegee strasse")
