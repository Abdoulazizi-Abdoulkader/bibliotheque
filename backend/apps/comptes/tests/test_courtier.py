"""Courtier de connexion des apps mobiles (fournisseur simulé)."""

import base64
import hashlib
from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.http import HttpResponseRedirect
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.comptes.models import CodeEchange, Lecteur
from apps.comptes.oidc import ErreurConnexion

from .donnees import USERINFO_AGENT, USERINFO_ETUDIANT
from .test_oidc import DEUX_FOURNISSEURS

VERIFICATEUR = "v" * 64
DEFI = base64.urlsafe_b64encode(hashlib.sha256(VERIFICATEUR.encode()).digest()).rstrip(b"=").decode()
RETOUR_ETUDIANT = "uddmescolarite://uddm/bibliotheque/connexion"


def depart(client, fournisseur="escolarite", **params):
    valeurs = {"app": "etudiant", "code_challenge": DEFI, "code_challenge_method": "S256", **params}
    valeurs = {k: v for k, v in valeurs.items() if v is not None}
    return client.get(reverse("mobile_debut", args=[fournisseur]), valeurs)


@override_settings(OIDC_FOURNISSEURS=DEUX_FOURNISSEURS)
class CourtierTests(TestCase):
    def setUp(self):
        patch = mock.patch("apps.comptes.oidc.rediriger_vers", return_value=HttpResponseRedirect("https://escolarite.test/oidc/autoriser"))
        self.rediriger = patch.start()
        self.addCleanup(patch.stop)

    def retour(self, fournisseur="escolarite", userinfo=USERINFO_ETUDIANT, erreur=None):
        effet = {"side_effect": erreur} if erreur else {"return_value": userinfo}
        with mock.patch("apps.comptes.oidc.terminer", **effet):
            return self.client.get(reverse("comptes:oidc_retour", args=[fournisseur]), {"code": "x", "state": "y"})

    def params(self, reponse):
        self.assertEqual(reponse.status_code, 302)
        url = reponse["Location"]
        self.assertTrue(url.startswith(RETOUR_ETUDIANT + "?") or url.startswith("sysuddm://uddm/bibliotheque/connexion?"), url)
        return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}

    def test_depart_redirige_vers_le_fournisseur_et_retient_l_app(self):
        r = depart(self.client)
        self.assertEqual(r["Location"], "https://escolarite.test/oidc/autoriser")
        retour = self.rediriger.call_args.args[2]
        self.assertTrue(retour.endswith(reverse("comptes:oidc_retour", args=["escolarite"])))
        self.assertEqual(self.client.session["courtier_mobile"], {"app": "etudiant", "defi": DEFI, "fournisseur": "escolarite"})

    def test_app_inconnue_ou_mal_appariee_refusee(self):
        cas = [
            ("escolarite", {"app": "inconnue"}),
            ("ent", {"app": "etudiant"}),
            ("escolarite", {"code_challenge": None}),
            ("escolarite", {"code_challenge": "court"}),
            ("escolarite", {"code_challenge": "!" * 43}),
            ("escolarite", {"code_challenge": DEFI + "\n"}),
            ("escolarite", {"code_challenge_method": "plain"}),
            ("local", {}),
        ]
        for fournisseur, params in cas:
            with self.subTest(fournisseur=fournisseur, **{k: str(v) for k, v in params.items()}):
                r = depart(self.client, fournisseur, **params)
                self.assertEqual(r.status_code, 400)
                self.assertFalse(r.has_header("Location"))
        self.rediriger.assert_not_called()

    def test_retour_renvoie_un_code_vers_l_app(self):
        depart(self.client)
        p = self.params(self.retour())
        self.assertGreaterEqual(len(p["code"]), 40)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertNotIn("courtier_mobile", self.client.session)
        code = CodeEchange.objects.get()
        self.assertEqual((code.lecteur.sub, code.app, code.fournisseur, code.defi), ("UDDM26001", "etudiant", "escolarite", DEFI))

    def test_app_agent_par_l_ent(self):
        depart(self.client, "ent", app="agent")
        p = self.params(self.retour("ent", USERINFO_AGENT))
        self.assertIn("code", p)
        self.assertEqual(CodeEchange.objects.get().lecteur.fournisseur, "ent")

    def test_code_stocke_en_empreinte_seulement(self):
        depart(self.client)
        code = self.params(self.retour())["code"]
        ligne = CodeEchange.objects.values().get()
        self.assertNotIn(code, [str(v) for v in ligne.values()])
        self.assertEqual(ligne["empreinte"], hashlib.sha256(code.encode()).hexdigest())

    def test_erreur_fournisseur_renvoyee_a_l_app(self):
        depart(self.client)
        p = self.params(self.retour(erreur=ErreurConnexion("Annulé.", "annule")))
        self.assertEqual(p["erreur"], "annule")
        self.assertEqual(p["message"], "La connexion a été annulée.")
        self.assertFalse(CodeEchange.objects.exists())

    def test_erreur_au_depart_renvoyee_a_l_app(self):
        self.rediriger.side_effect = ErreurConnexion("Injoignable.", "indisponible")
        self.assertEqual(self.params(depart(self.client))["erreur"], "indisponible")

    def test_compte_ferme_renvoye_a_l_app(self):
        depart(self.client)
        p = self.params(self.retour(userinfo={**USERINFO_ETUDIANT, "actif": False}))
        self.assertEqual(p["erreur"], "compte_ferme")
        self.assertFalse(CodeEchange.objects.exists())

    def test_retour_web_inchange(self):
        r = self.retour()
        self.assertEqual(r.status_code, 302)
        self.assertFalse(r["Location"].startswith("uddm"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), Lecteur.objects.get().pk)
        self.assertFalse(CodeEchange.objects.exists())


class RetourVersAppTests(TestCase):
    def test_chemin_du_retour_est_la_route_du_paquet(self):
        """go_router retire l'hôte du schéma : le chemin du lien doit être la route du paquet, sans redirection."""
        from django.conf import settings

        for app, declaree in settings.APPS_MOBILES.items():
            with self.subTest(app):
                lien = urlparse(declaree["retour"])
                self.assertEqual(lien.path, "/bibliotheque/connexion")
                self.assertEqual(lien.netloc, "uddm")
