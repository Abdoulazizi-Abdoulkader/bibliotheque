"""L'échange OIDC complet, à travers Authlib, avec un réseau simulé.

`requests.Session.request` est remplacé par un faux fournisseur (métadonnées,
jeton, userinfo, JWKS) ; tout le reste — PKCE, état, validation de l'id_token
RS256 — est le vrai code d'Authlib. Rien n'y doit produire autre chose qu'un
dictionnaire ou une `ErreurConnexion`.
"""

import json
import time
from unittest import mock
from urllib.parse import parse_qs, urlparse

import jwt
import requests
from cryptography.hazmat.primitives.asymmetric import rsa
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.test import RequestFactory, SimpleTestCase, override_settings
from joserfc.jwk import RSAKey

from apps.comptes import oidc
from apps.comptes.oidc import ErreurConnexion

ENT = "https://ent.test"
METADONNEES = {
    "issuer": ENT,
    "authorization_endpoint": f"{ENT}/sso/autoriser",
    "token_endpoint": f"{ENT}/sso/jeton",
    "userinfo_endpoint": f"{ENT}/sso/userinfo",
    "jwks_uri": f"{ENT}/sso/jwks",
    "end_session_endpoint": f"{ENT}/sso/deconnexion",
    "id_token_signing_alg_values_supported": ["RS256"],
}
FOURNISSEURS = {
    "ent": {
        "libelle": "Personnel — ENT",
        "metadata": f"{ENT}/.well-known/openid-configuration",
        "client_id": "bibliotheque",
        "client_secret": "secret",
    }
}
CLE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
AUTRE_CLE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
JWK = {**RSAKey.import_key(CLE.public_key()).as_dict(), "kid": "k1", "alg": "RS256", "use": "sig"}
USERINFO = {"sub": "UDDM26001", "actif": True, "name": "Moussa Garba", "est_enseignant": True}


def reponse(url, corps, statut=200):
    r = requests.Response()
    r.url, r.status_code = url, statut
    r._content = corps if isinstance(corps, bytes) else json.dumps(corps).encode()
    return r


@override_settings(OIDC_FOURNISSEURS=FOURNISSEURS)
class EchangeReelTests(SimpleTestCase):
    def setUp(self):
        oidc.oublier_clients()
        self.addCleanup(oidc.oublier_clients)
        self.metadonnees = dict(METADONNEES)
        self.id_token = None  # fonction (nonce) -> str, ou None pour un jeton opaque seul
        self.userinfo = reponse(f"{ENT}/sso/userinfo", USERINFO)
        self.reponse_jeton = None  # réponse imposée au point « jeton », sinon un jeton valide
        patch = mock.patch("requests.Session.request", side_effect=self.fournisseur)
        patch.start()
        self.addCleanup(patch.stop)

    def fournisseur(self, methode, url, *args, **kwargs):
        if url.endswith("openid-configuration"):
            return reponse(url, self.metadonnees)
        if url.endswith("/jwks"):
            return reponse(url, {"keys": [JWK]})
        if url.endswith("/jeton"):
            if self.reponse_jeton is not None:
                return self.reponse_jeton
            corps = {"access_token": "a" * 32, "token_type": "Bearer", "expires_in": 300}
            if self.id_token:
                corps["id_token"] = self.id_token(self.nonce)
            return reponse(url, corps)
        if url.endswith("/userinfo"):
            return self.userinfo
        raise AssertionError(f"Adresse inattendue : {url}")

    def connexion(self):
        """Aller chez le fournisseur puis revenir avec un code : renvoie le résultat de `terminer`."""
        rf = RequestFactory()
        aller = rf.get("/")
        aller.session = SessionStore()
        params = parse_qs(urlparse(oidc.rediriger_vers(aller, "ent", "https://bib.test/retour/")["Location"]).query)
        self.nonce = params["nonce"][0]
        retour = rf.get("/", {"code": "code", "state": params["state"][0]})
        retour.session = aller.session
        return oidc.terminer(retour, "ent")

    def jeton(self, cle=CLE, **revendications):
        def fabriquer(nonce):
            maintenant = int(time.time())
            contenu = {"iss": ENT, "sub": "UDDM26001", "aud": "bibliotheque", "azp": "bibliotheque",
                       "iat": maintenant, "exp": maintenant + 300, "auth_time": maintenant, "nonce": nonce}
            contenu.update(revendications)
            return jwt.encode(contenu, cle, algorithm="RS256", headers={"kid": "k1"})
        return fabriquer

    def assertRefus(self, code="indisponible"):
        with self.assertLogs("bibliotheque.oidc", level="WARNING"), self.assertRaises(ErreurConnexion) as c:
            self.connexion()
        self.assertEqual(c.exception.code, code)

    def test_jeton_opaque_seul(self):
        self.assertEqual(self.connexion(), USERINFO)

    def test_id_token_valide(self):
        self.id_token = self.jeton()
        self.assertEqual(self.connexion(), USERINFO)

    def test_id_token_emetteur_faux(self):
        self.id_token = self.jeton(iss="https://autre.test")
        self.assertRefus()

    def test_id_token_horloge_du_fournisseur_en_avance(self):
        dans_dix_minutes = int(time.time()) + 600
        self.id_token = self.jeton(iat=dans_dix_minutes, auth_time=dans_dix_minutes, exp=dans_dix_minutes + 300)
        self.assertRefus()

    def test_id_token_expire(self):
        self.id_token = self.jeton(exp=int(time.time()) - 600)
        self.assertRefus()

    def test_id_token_signature_fausse(self):
        self.id_token = self.jeton(cle=AUTRE_CLE)
        self.assertRefus()

    def test_id_token_sans_jwks_uri(self):
        del self.metadonnees["jwks_uri"]
        self.id_token = self.jeton()
        self.assertRefus()

    def test_userinfo_qui_n_est_pas_un_objet(self):
        self.userinfo = reponse(f"{ENT}/sso/userinfo", ["pas", "un", "objet"])
        self.assertRefus()

    def test_userinfo_401_compte_refuse(self):
        self.userinfo = reponse(f"{ENT}/sso/userinfo", {"error": "invalid_token"}, statut=401)
        self.assertRefus(code="compte_refuse")

    def test_jeton_401_client_mal_declare_n_est_pas_un_compte_refuse(self):
        # Secret client faux ou client non déclaré : c'est la bibliothèque qui est mal réglée, pas le lecteur.
        for corps in ({"error": "invalid_client"}, "Unauthorized"):
            with self.subTest(corps=corps):
                self.reponse_jeton = reponse(f"{ENT}/sso/jeton", corps, statut=401)
                self.assertRefus(code="indisponible")

    def test_metadonnees_incompletes(self):
        del self.metadonnees["authorization_endpoint"]
        with self.assertLogs("bibliotheque.oidc", level="WARNING"), self.assertRaises(ErreurConnexion) as c:
            aller = RequestFactory().get("/")
            aller.session = SessionStore()
            oidc.rediriger_vers(aller, "ent", "https://bib.test/retour/")
        self.assertEqual(c.exception.code, "indisponible")
