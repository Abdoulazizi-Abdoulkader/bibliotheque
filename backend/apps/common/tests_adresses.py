"""Lot 8 : adresses absolues tirées de `SITE_URL`.

Sur o2switch, LiteSpeed termine le TLS ; si le schéma d'origine n'arrive pas à Django, une adresse construite depuis la
requête partirait en `http://`. L'adresse de retour OIDC ne correspondrait alors plus à celle déclarée chez le
fournisseur (comparée à l'identique), et la connexion échouerait.
"""

from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponseRedirect
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.api.tests.test_catalogue import ApiBase
from apps.common.adresses import absolue
from apps.comptes import oidc
from apps.comptes.tests.donnees import USERINFO_ETUDIANT
from apps.comptes.tests.test_oidc import DEUX_FOURNISSEURS


class AbsolueTests(SimpleTestCase):
    def setUp(self):
        self.requete = RequestFactory().get("/")

    @override_settings(SITE_URL="https://bu.test")
    def test_site_url_impose_schema_et_hote(self):
        self.assertEqual(
            absolue(self.requete, "/comptes/oidc/escolarite/retour/"),
            "https://bu.test/comptes/oidc/escolarite/retour/",
        )

    @override_settings(SITE_URL="")
    def test_sans_site_url_la_requete(self):
        self.assertEqual(absolue(self.requete, "/x/"), "http://testserver/x/")

    @override_settings(SITE_URL="")
    def test_sans_requete_ni_site_url(self):
        with self.assertRaises(ImproperlyConfigured):
            absolue(None, "/x/")

    @override_settings(SITE_URL="https://bu.test")
    def test_sans_requete_avec_site_url(self):
        self.assertEqual(absolue(None, "/"), "https://bu.test/")


@override_settings(SITE_URL="https://bu.test", OIDC_FOURNISSEURS=DEUX_FOURNISSEURS)
class ConnexionTests(TestCase):
    def test_retour_oidc_annonce_au_fournisseur(self):
        with mock.patch.object(
            oidc, "rediriger_vers", return_value=HttpResponseRedirect("https://escolarite.test/")
        ) as rediriger:
            self.client.get(reverse("comptes:oidc_debut", args=["escolarite"]))
        self.assertEqual(rediriger.call_args.args[2], "https://bu.test/comptes/oidc/escolarite/retour/")

    def test_fin_de_session_revient_en_https(self):
        with mock.patch.object(oidc, "terminer", return_value=USERINFO_ETUDIANT):
            self.client.get(reverse("comptes:oidc_retour", args=["escolarite"]))
        with mock.patch.object(oidc, "url_fin_de_session", return_value=None) as appel:
            self.client.post(reverse("comptes:deconnexion"))
        self.assertEqual(appel.call_args.args, ("escolarite", "https://bu.test/"))


@override_settings(SITE_URL="https://bu.test")
class ApiEtOaiTests(ApiBase):
    def test_adresse_signee_en_https(self):
        url = self.acces(self.ressource()).json()["url"]
        self.assertTrue(url.startswith("https://bu.test/api/v1/fichiers/"), url)

    def test_oai_en_https(self):
        r = self.client.get("/oai/", {"verb": "Identify"})
        self.assertContains(r, "<baseURL>https://bu.test/oai/</baseURL>")
