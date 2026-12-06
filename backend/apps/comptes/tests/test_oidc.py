"""Connexion OIDC : les vues (fournisseur simulé) et la traduction des erreurs d'Authlib.

Aucun test n'appelle un vrai fournisseur. Ceux de `OidcModuleTests` passent par
Authlib avec des métadonnées fournies directement, ou pointent vers un port
fermé de la machine pour éprouver la panne réseau.
"""

from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user
from django.http import HttpResponseRedirect
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from apps.comptes import oidc
from apps.comptes.models import Lecteur
from apps.comptes.oidc import ErreurConnexion

from .donnees import USERINFO_ETUDIANT


def fournisseur(metadata="https://escolarite.test/oidc/configuration", client_id="bibliotheque"):
    return {"metadata": metadata, "client_id": client_id, "client_secret": "secret", "libelle": "Étudiant — eScolarité"}


DEUX_FOURNISSEURS = {
    "escolarite": fournisseur(),
    "ent": {**fournisseur("https://ent.test/.well-known/openid-configuration"), "libelle": "Personnel — ENT"},
}

METADONNEES = {
    "issuer": "https://escolarite.test/oidc",
    "authorization_endpoint": "https://escolarite.test/oidc/autoriser",
    "token_endpoint": "https://escolarite.test/oidc/jeton",
    "userinfo_endpoint": "https://escolarite.test/oidc/userinfo",
    "end_session_endpoint": "https://escolarite.test/oidc/deconnexion",
}


@override_settings(OIDC_FOURNISSEURS=DEUX_FOURNISSEURS)
class PageConnexionTests(TestCase):
    def test_page_de_connexion_propose_les_fournisseurs_configures(self):
        r = self.client.get(reverse("comptes:connexion"))
        self.assertContains(r, "Étudiant — eScolarité")
        self.assertContains(r, "Personnel — ENT")
        self.assertContains(r, reverse("comptes:oidc_debut", args=["escolarite"]))

    @override_settings(OIDC_FOURNISSEURS={"escolarite": fournisseur(), "ent": fournisseur(client_id="")})
    def test_fournisseur_sans_client_id_non_propose(self):
        r = self.client.get(reverse("comptes:connexion"))
        self.assertContains(r, "Étudiant — eScolarité")
        self.assertNotContains(r, reverse("comptes:oidc_debut", args=["ent"]))

    @override_settings(OIDC_FOURNISSEURS={})
    def test_sans_fournisseur_la_page_le_dit(self):
        self.assertContains(self.client.get(reverse("comptes:connexion")), "Connexion unique non configurée")

    def test_fournisseur_inconnu_404(self):
        self.assertEqual(self.client.get("/comptes/oidc/google/").status_code, 404)

    def test_debut_redirige_vers_le_fournisseur(self):
        with mock.patch.object(oidc, "rediriger_vers", return_value=HttpResponseRedirect("https://escolarite.test/x")) as r:
            reponse = self.client.get(reverse("comptes:oidc_debut", args=["escolarite"]))
        self.assertEqual(reponse["Location"], "https://escolarite.test/x")
        self.assertEqual(r.call_args.args[2], "http://testserver/comptes/oidc/escolarite/retour/")

    def test_fournisseur_injoignable_affiche_un_message(self):
        with mock.patch.object(oidc, "rediriger_vers", side_effect=ErreurConnexion("x", "indisponible")):
            r = self.client.get(reverse("comptes:oidc_debut", args=["escolarite"]), follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Service de connexion indisponible")


@override_settings(OIDC_FOURNISSEURS=DEUX_FOURNISSEURS)
class RetourTests(TestCase):
    url = reverse("comptes:oidc_retour", args=["escolarite"])

    def retour(self, **patch):
        with mock.patch.object(oidc, "terminer", **patch):
            return self.client.get(self.url, {"code": "c", "state": "s"})

    def test_retour_connecte_et_redirige_vers_next(self):
        self.client.get(reverse("comptes:connexion"), {"next": "/comptes/habilitations/"})
        r = self.retour(return_value=USERINFO_ETUDIANT)
        self.assertEqual(r["Location"], "/comptes/habilitations/")
        self.assertEqual(get_user(self.client).username, "escolarite:UDDM26001")
        self.assertEqual(self.client.session["fournisseur_connexion"], "escolarite")

    def test_retour_sans_next_mene_a_l_accueil(self):
        self.assertEqual(self.retour(return_value=USERINFO_ETUDIANT)["Location"], reverse("accueil"))

    def test_next_externe_ignore(self):
        self.client.get(reverse("comptes:connexion"), {"next": "https://exemple.org/piege"})
        self.assertEqual(self.retour(return_value=USERINFO_ETUDIANT)["Location"], reverse("accueil"))

    def test_retour_avec_erreur_du_fournisseur(self):
        r = self.retour(side_effect=ErreurConnexion("x", "annule"))
        self.assertEqual(r["Location"], reverse("comptes:connexion"))
        self.assertEqual(Lecteur.objects.count(), 0)
        self.assertContains(self.client.get(r["Location"]), "La connexion a été annulée")

    def test_retour_sans_etat_valide(self):
        r = self.retour(side_effect=ErreurConnexion("x", "etat_invalide"))
        self.assertContains(self.client.get(r["Location"]), "a expiré ou a déjà servi")
        self.assertFalse(get_user(self.client).is_authenticated)

    def test_retour_fournisseur_injoignable(self):
        r = self.retour(side_effect=ErreurConnexion("x", "indisponible"))
        self.assertContains(self.client.get(r["Location"]), "Service de connexion indisponible")

    def test_retour_identite_refusee_par_le_fournisseur(self):
        r = self.retour(side_effect=ErreurConnexion("x", "compte_refuse"))
        page = self.client.get(r["Location"])
        self.assertContains(page, "refuse votre identité")
        self.assertNotContains(page, "indisponible")

    def test_compte_ferme_refuse(self):
        r = self.retour(return_value={**USERINFO_ETUDIANT, "actif": False})
        self.assertContains(self.client.get(r["Location"]), "Ce compte est fermé")
        self.assertFalse(get_user(self.client).is_authenticated)

    def test_retour_fournisseur_inconnu_404(self):
        self.assertEqual(self.client.get("/comptes/oidc/google/retour/").status_code, 404)


@override_settings(OIDC_FOURNISSEURS=DEUX_FOURNISSEURS)
class DeconnexionTests(TestCase):
    def se_connecter(self):
        with mock.patch.object(oidc, "terminer", return_value=USERINFO_ETUDIANT):
            self.client.get(reverse("comptes:oidc_retour", args=["escolarite"]))

    def test_deconnexion_renvoie_vers_la_fin_de_session_du_fournisseur(self):
        self.se_connecter()
        fin = "https://escolarite.test/oidc/deconnexion?client_id=bibliotheque"
        with mock.patch.object(oidc, "url_fin_de_session", return_value=fin) as appel:
            r = self.client.post(reverse("comptes:deconnexion"))
        self.assertEqual(r["Location"], fin)
        self.assertEqual(appel.call_args.args, ("escolarite", "http://testserver/"))
        self.assertFalse(get_user(self.client).is_authenticated)

    def test_deconnexion_sans_fin_de_session_revient_a_l_accueil(self):
        self.se_connecter()
        with mock.patch.object(oidc, "url_fin_de_session", return_value=None):
            r = self.client.post(reverse("comptes:deconnexion"))
        self.assertEqual(r["Location"], reverse("accueil"))

    def test_deconnexion_sans_fin_de_session_avertit_de_fermer_le_navigateur(self):
        self.se_connecter()
        with mock.patch.object(oidc, "url_fin_de_session", return_value=None):
            r = self.client.post(reverse("comptes:deconnexion"), follow=True)
        self.assertContains(r, "fermez le navigateur")

    def test_deconnexion_d_un_compte_local_ne_sollicite_aucun_fournisseur(self):
        Lecteur.objects.create(fournisseur="local", sub="admin", categorie="TECHNIQUE").set_password("x")
        lecteur = Lecteur.objects.get()
        self.client.force_login(lecteur)
        with mock.patch.object(oidc, "url_fin_de_session") as appel:
            r = self.client.post(reverse("comptes:deconnexion"))
        appel.assert_not_called()
        self.assertEqual(r["Location"], reverse("accueil"))

    def test_deconnexion_en_get_refusee(self):
        self.assertEqual(self.client.get(reverse("comptes:deconnexion")).status_code, 405)


class ConnexionLocaleTests(TestCase):
    url = reverse("comptes:connexion_locale")

    def test_compte_local_se_connecte(self):
        l = Lecteur(fournisseur="local", sub="admin", categorie="TECHNIQUE")
        l.set_password("Biblio-2026!")
        l.save()
        r = self.client.post(self.url, {"username": "local:admin", "password": "Biblio-2026!"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(get_user(self.client), l)
        self.assertEqual(self.client.session["fournisseur_connexion"], "local")

    def test_connexion_locale_refuse_un_compte_sso(self):
        l = Lecteur(fournisseur="escolarite", sub="UDDM26001", categorie="ETUDIANT")
        l.set_password("mot-de-passe-pose-a-la-main")
        l.save()
        r = self.client.post(self.url, {"username": "escolarite:UDDM26001", "password": "mot-de-passe-pose-a-la-main"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(get_user(self.client).is_authenticated)
        self.assertContains(r, "eScolarité ou l&#x27;ENT")


class OidcModuleTests(TestCase):
    """Le seul module qui parle à Authlib : ce qu'il envoie, et ce qu'il fait des erreurs."""

    def setUp(self):
        oidc.oublier_clients()
        self.addCleanup(oidc.oublier_clients)
        self.requete = RequestFactory().get("/")
        self.requete.session = self.client.session

    @override_settings(OIDC_FOURNISSEURS={"escolarite": fournisseur()})
    def test_redirection_porte_pkce_s256_et_les_portees(self):
        with mock.patch("authlib.integrations.django_client.apps.DjangoOAuth2App.load_server_metadata", return_value=METADONNEES):
            r = oidc.rediriger_vers(self.requete, "escolarite", "https://bibliotheque.test/retour/")
        url = urlparse(r["Location"])
        params = parse_qs(url.query)
        self.assertEqual(f"{url.scheme}://{url.netloc}{url.path}", METADONNEES["authorization_endpoint"])
        self.assertEqual(params["code_challenge_method"], ["S256"])
        self.assertTrue(params["code_challenge"][0])
        self.assertEqual(params["scope"], ["openid profile email uddm"])
        self.assertEqual(params["redirect_uri"], ["https://bibliotheque.test/retour/"])
        self.assertEqual(params["client_id"], ["bibliotheque"])

    @override_settings(OIDC_FOURNISSEURS={"escolarite": fournisseur(metadata="http://127.0.0.1:9/oidc/configuration")})
    def test_rediriger_vers_un_fournisseur_injoignable(self):
        with self.assertLogs("bibliotheque.oidc", level="WARNING"), self.assertRaises(ErreurConnexion) as c:
            oidc.rediriger_vers(self.requete, "escolarite", "https://bibliotheque.test/retour/")
        self.assertEqual(c.exception.code, "indisponible")

    @override_settings(OIDC_FOURNISSEURS={"escolarite": fournisseur(metadata="http://127.0.0.1:9/oidc/configuration")})
    def test_terminer_erreur_du_fournisseur(self):
        requete = RequestFactory().get("/", {"error": "access_denied"})
        requete.session = self.client.session
        with self.assertRaises(ErreurConnexion) as c:
            oidc.terminer(requete, "escolarite")
        self.assertEqual(c.exception.code, "annule")

    @override_settings(OIDC_FOURNISSEURS={"escolarite": fournisseur(metadata="http://127.0.0.1:9/oidc/configuration")})
    def test_terminer_sans_etat_en_session(self):
        requete = RequestFactory().get("/", {"code": "c", "state": "inconnu"})
        requete.session = self.client.session
        with self.assertRaises(ErreurConnexion) as c:
            oidc.terminer(requete, "escolarite")
        self.assertEqual(c.exception.code, "etat_invalide")

    @override_settings(OIDC_FOURNISSEURS={"escolarite": fournisseur()})
    def test_url_fin_de_session(self):
        with mock.patch("authlib.integrations.django_client.apps.DjangoOAuth2App.load_server_metadata", return_value=METADONNEES):
            url = oidc.url_fin_de_session("escolarite", "https://bibliotheque.test/")
        params = parse_qs(urlparse(url).query)
        self.assertTrue(url.startswith(METADONNEES["end_session_endpoint"] + "?"))
        self.assertEqual(params["client_id"], ["bibliotheque"])
        self.assertEqual(params["post_logout_redirect_uri"], ["https://bibliotheque.test/"])

    @override_settings(OIDC_FOURNISSEURS={"escolarite": fournisseur(metadata="http://127.0.0.1:9/oidc/configuration")})
    def test_url_fin_de_session_fournisseur_injoignable(self):
        with self.assertLogs("bibliotheque.oidc", level="WARNING"):
            self.assertIsNone(oidc.url_fin_de_session("escolarite", "https://bibliotheque.test/"))


class SessionPostePartageTests(TestCase):
    """Sur un poste de la BU, un lecteur qui ferme la fenêtre sans se déconnecter."""

    def test_session_fermee_avec_le_navigateur(self):
        from django.conf import settings

        self.assertTrue(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE)

    def test_session_courte(self):
        from django.conf import settings

        self.assertLessEqual(settings.SESSION_COOKIE_AGE, 4 * 3600)
