import time
from unittest import mock

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

from apps.catalogue.models import ModeAcces, StatutExemplaire, Visibilite
from apps.catalogue.services import retirer_ressource
from apps.catalogue.tests.fabriques import exemplaire, notice
from apps.catalogue.tests.test_lecture import Base
from apps.catalogue.tests.test_stockage import epub
from apps.circulation import services as circulation
from apps.circulation.tests.fabriques import agent, etudiant


class ApiBase(Base):
    def setUp(self):
        super().setUp()
        self.api = APIClient()

    def get(self, nom, *args, lecteur=None, **params):
        self.api.force_authenticate(user=lecteur)
        return self.api.get(reverse(f"api:{nom}", args=args), params)

    def acces(self, ressource, lecteur=None):
        return self.get("acces", ressource.pk, lecteur=lecteur)

    def telecharger(self, url):
        self.api.force_authenticate(user=None)
        return self.api.get(url)


class RechercheTests(ApiBase):
    def test_recherche_paginee_et_filtres(self):
        exemplaire(self.n)
        notice(titre="Agronomie générale", type_document="THESE")
        r = self.get("catalogue", q="hydrologie etiages")
        self.assertEqual(r.status_code, 200)
        corps = r.json()
        self.assertEqual(corps["count"], 1)
        n = corps["results"][0]
        self.assertEqual((n["id"], n["titre"], n["exemplaires"], n["exemplaires_disponibles"], n["numerique"]),
                         (self.n.pk, self.n.titre, 1, 1, False))
        self.assertEqual(n["type_libelle"], "Livre")
        self.assertEqual(self.get("catalogue", type="THESE").json()["count"], 1)
        self.assertEqual(self.get("catalogue", disponible="1").json()["count"], 1)

    def test_recherche_nombre_de_requetes_constant(self):
        def requetes():
            with CaptureQueriesContext(connection) as c:
                self.assertEqual(self.get("catalogue").status_code, 200)
            return len(c)

        for _ in range(2):
            exemplaire(notice())
        peu = requetes()
        for _ in range(8):
            exemplaire(notice())
        self.assertEqual(requetes(), peu)


class NoticeTests(ApiBase):
    def test_notice_detail_et_disponibilite(self):
        exemplaire(self.n)
        exemplaire(self.n, statut=StatutExemplaire.EN_REPARATION)
        self.ressource()
        r = self.get("notice", self.n.pk).json()
        (ligne,) = r["disponibilite"]
        self.assertEqual((ligne["site_code"], ligne["disponibles"], ligne["total"]), ("BUC", 1, 2))
        self.assertEqual(len(r["ressources"]), 1)
        self.assertTrue(r["ressources"][0]["lisible"])
        self.assertIsNone(r["reservation"])
        self.assertEqual(self.get("notice", 999999).status_code, 404)

    def test_notice_reservation_selon_le_lecteur(self):
        ex = exemplaire(self.n, code_barres="EX0000001")
        circulation.preter(ex, agent(), par=self.b)
        e = etudiant()
        r = self.get("notice", self.n.pk, lecteur=e).json()
        self.assertEqual(r["reservation"]["peut_reserver"], True)
        self.assertEqual(r["reservation"]["reservee"], False)
        self.assertEqual(r["exemplaires_disponibles"], 0)


class AccesTests(ApiBase):
    def test_acces_pdf_public_puis_fichier(self):
        res = self.ressource()
        r = self.acces(res)
        self.assertEqual(r.status_code, 200)
        corps = r.json()
        self.assertEqual((corps["nature"], corps["expire_dans"], corps["telechargeable"]), ("PDF", 300, False))
        self.assertTrue(corps["url"].startswith("http://testserver/api/v1/fichiers/"))
        f = self.telecharger(corps["url"])
        self.assertEqual(f.status_code, 200)
        self.assertEqual(f["Content-Type"], "application/pdf")
        self.assertEqual(f["Content-Disposition"], "inline")
        self.assertEqual(f["Cache-Control"], "private, no-store")
        self.assertTrue(b"".join(f.streaming_content).startswith(b"%PDF"))

    def test_api_fichier_signe_accepte_les_plages(self):
        url = self.acces(self.ressource()).json()["url"]
        self.api.force_authenticate(user=None)
        r = self.api.get(url, HTTP_RANGE="bytes=0-3")
        self.assertEqual(r.status_code, 206)
        self.assertEqual(b"".join(r.streaming_content), b"%PDF")
        self.assertEqual(r["Accept-Ranges"], "bytes")

    def test_acces_communaute_refuse_a_l_anonyme_404(self):
        res = self.ressource(Visibilite.COMMUNAUTE)
        self.assertEqual(self.acces(res).status_code, 404)
        self.assertEqual(self.acces(res, lecteur=self.etudiant()).status_code, 200)
        self.assertEqual(self.get("acces", 999999).status_code, 404)

    def test_adresse_signee_revérifie_la_regle(self):
        res = self.ressource(Visibilite.COMMUNAUTE)
        e = self.etudiant()
        url = self.acces(res, lecteur=e).json()["url"]
        with self.subTest("jeton modifié"):
            self.assertEqual(self.telecharger(url[:-2] + ("AA" if not url.endswith("AA/") else "BB") + "/").status_code, 404)
        with self.subTest("expiré"):
            with mock.patch("django.core.signing.time.time", return_value=time.time() + 301):
                self.assertEqual(self.telecharger(url).status_code, 404)
        with self.subTest("droit perdu depuis la signature"):
            e.inscrit_annee_courante = False
            e.save()
            self.assertEqual(self.telecharger(url).status_code, 404)
            e.inscrit_annee_courante = True
            e.save()
            self.assertEqual(self.telecharger(url).status_code, 200)
        with self.subTest("ressource retirée"):
            retirer_ressource(res, par=self.b)
            self.assertEqual(self.telecharger(url).status_code, 404)

    def test_jeton_anonyme_ne_sert_pas_une_ressource_restreinte(self):
        public = self.ressource()
        url = self.acces(public).json()["url"]
        public.visibilite = Visibilite.COMMUNAUTE
        public.save()
        self.assertEqual(self.telecharger(url).status_code, 404)

    def test_epub_telechargeable(self):
        libre = self.ressource(contenu=epub(), nom="l.epub", mode=ModeAcces.TELECHARGEABLE)
        corps = self.acces(libre).json()
        self.assertEqual((corps["nature"], corps["telechargeable"]), ("EPUB", True))
        f = self.telecharger(corps["url"])
        self.assertEqual(f.status_code, 200)
        self.assertIn("attachment", f["Content-Disposition"])

    def test_lien_rend_l_adresse_externe(self):
        res = self.ressource(url="https://revues.example.org/article/42")
        corps = self.acces(res).json()
        self.assertEqual((corps["nature"], corps["url"], corps["expire_dans"]), ("LIEN", "https://revues.example.org/article/42", None))
