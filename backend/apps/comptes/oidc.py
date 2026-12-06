"""Client OpenID Connect des deux fournisseurs d'identité. **Seul module qui parle à Authlib.**

- `escolarite` : les étudiants (lot 18 de l'eScolarité).
- `ent` : le personnel (app `sso` de SysUDDM).

Les deux exigent PKCE S256 et servent l'identité par `userinfo`. L'ENT peut en
plus renvoyer un `id_token` RS256 qu'Authlib valide (émetteur, audience, nonce,
dates, signature par `jwks_uri`) : un jeton refusé est traité comme une panne.

Toute erreur sort d'ici en `ErreurConnexion(message, code)`, avec un code parmi
`annule` (l'utilisateur ou le fournisseur a refusé), `etat_invalide` (retour
expiré, rejoué ou forgé), `compte_refuse` (le fournisseur refuse l'identité :
401 sur `userinfo`, compte fermé entre-temps) et `indisponible` (réseau, HTTP,
réponse mal formée, id_token invalide) : les vues n'ont jamais à connaître les
exceptions d'Authlib, de joserfc ni de requests. Tests : `test_oidc_reseau.py`.
"""

import logging
from urllib.parse import urlencode

import requests
from authlib.integrations.base_client.errors import MismatchingStateError, OAuthError
from authlib.integrations.django_client import OAuth
from django.conf import settings
from joserfc.errors import JoseError

logger = logging.getLogger("bibliotheque.oidc")

PORTEES = "openid profile email uddm"
DELAI_SECONDES = 10


class ErreurConnexion(Exception):
    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.message = message
        self.code = code


_clients: dict = {}


def oublier_clients() -> None:
    """Vide le cache des clients (métadonnées comprises). Pour les tests."""
    _clients.clear()


def _config(fournisseur: str) -> dict | None:
    config = settings.OIDC_FOURNISSEURS.get(fournisseur)
    if not config or not config.get("client_id") or not config.get("metadata"):
        return None
    return config


def fournisseurs_actifs() -> list[tuple[str, str]]:
    """Fournisseurs configurés (code, libellé du bouton), dans l'ordre des réglages."""
    return [(code, c["libelle"]) for code, c in settings.OIDC_FOURNISSEURS.items() if _config(code)]


def est_actif(fournisseur: str) -> bool:
    return _config(fournisseur) is not None


def _client(fournisseur: str):
    config = _config(fournisseur)
    if config is None:
        raise ErreurConnexion("Ce service de connexion n'est pas configuré.", "indisponible")
    cle = (fournisseur, config["metadata"], config["client_id"], config["client_secret"])
    if cle not in _clients:
        oauth = OAuth()
        _clients[cle] = oauth.register(
            name=fournisseur,
            client_id=config["client_id"],
            client_secret=config["client_secret"],
            server_metadata_url=config["metadata"],
            client_kwargs={
                "scope": PORTEES,
                "code_challenge_method": "S256",
                "default_timeout": DELAI_SECONDES,
            },
        )
    return _clients[cle]


# Réponses mal formées (métadonnées incomplètes, JSON inattendu) : Authlib lève
# alors des exceptions génériques, qu'aucune autre cause ne produit ici.
_REPONSES_MAL_FORMEES = (RuntimeError, ValueError, TypeError, KeyError)


def rediriger_vers(request, fournisseur: str, retour: str):
    """Réponse de redirection vers la page d'autorisation du fournisseur."""
    try:
        return _client(fournisseur).authorize_redirect(request, retour)
    except requests.RequestException as e:
        logger.warning("Fournisseur %s injoignable : %s", fournisseur, e)
        raise ErreurConnexion("Fournisseur injoignable.", "indisponible") from e
    except _REPONSES_MAL_FORMEES as e:
        logger.warning("Métadonnées de %s inexploitables : %r", fournisseur, e)
        raise ErreurConnexion("Fournisseur mal configuré.", "indisponible") from e


def terminer(request, fournisseur: str) -> dict:
    """Échange le code reçu au retour et renvoie la réponse `userinfo`."""
    client = _client(fournisseur)
    etape = "jeton"
    try:
        jeton = client.authorize_access_token(request)
        etape = "userinfo"
        infos = client.userinfo(token=jeton)
        if not isinstance(infos, dict):
            raise TypeError(f"userinfo n'est pas un objet JSON : {type(infos).__name__}")
        return dict(infos)
    except MismatchingStateError as e:
        raise ErreurConnexion("État de connexion invalide.", "etat_invalide") from e
    except OAuthError as e:
        if request.GET.get("error"):
            raise ErreurConnexion("Connexion refusée par le fournisseur.", "annule") from e
        if getattr(e, "error", None) in ("invalid_client", "unauthorized_client"):
            # Client mal déclaré ou secret faux : la bibliothèque est mal réglée, pas le lecteur.
            logger.warning("Client refusé par %s : %s", fournisseur, e)
            raise ErreurConnexion("Fournisseur mal configuré.", "indisponible") from e
        logger.warning("Échange refusé par %s : %s", fournisseur, e)
        raise ErreurConnexion("Échange du code refusé.", "etat_invalide") from e
    except requests.HTTPError as e:
        # 401/403 sur userinfo seulement : le compte est refusé. Au point « jeton », c'est le client.
        if etape == "userinfo" and e.response is not None and e.response.status_code in (401, 403):
            logger.warning("Identité refusée par %s : %s", fournisseur, e)
            raise ErreurConnexion("Identité refusée par le fournisseur.", "compte_refuse") from e
        logger.warning("Fournisseur %s en erreur : %s", fournisseur, e)
        raise ErreurConnexion("Fournisseur en erreur.", "indisponible") from e
    except requests.RequestException as e:
        logger.warning("Fournisseur %s injoignable : %s", fournisseur, e)
        raise ErreurConnexion("Fournisseur injoignable.", "indisponible") from e
    except JoseError as e:
        logger.warning("id_token de %s refusé : %r", fournisseur, e)
        raise ErreurConnexion("Jeton d'identité invalide.", "indisponible") from e
    except _REPONSES_MAL_FORMEES as e:
        logger.warning("Réponse de %s inexploitable : %r", fournisseur, e)
        raise ErreurConnexion("Réponse du fournisseur inexploitable.", "indisponible") from e


def url_fin_de_session(fournisseur: str, retour: str) -> str | None:
    """Adresse qui ferme aussi la session chez le fournisseur, ou None.

    Sans elle, sur un poste partagé de la BU, le lecteur suivant qui clique
    « Étudiant » serait reconnecté d'office sur le compte du précédent.
    """
    try:
        client = _client(fournisseur)
        point = client.load_server_metadata().get("end_session_endpoint")
    except (ErreurConnexion, requests.RequestException, *_REPONSES_MAL_FORMEES) as e:
        logger.warning("Fin de session %s impossible : %s", fournisseur, e)
        return None
    if not point:
        return None
    parametres = urlencode({"client_id": client.client_id, "post_logout_redirect_uri": retour})
    return f"{point}{'&' if '?' in point else '?'}{parametres}"
