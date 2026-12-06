"""Courtier de connexion des apps mobiles.

L'app hôte ouvre `/auth/mobile/<fournisseur>/?app=…&code_challenge=…&code_challenge_method=S256`
dans le navigateur du téléphone. Le flux OIDC habituel suit, avec **le même retour que le
site web** (rien de plus à déclarer chez les fournisseurs) ; un marqueur de session aiguille
ce retour vers le schéma déclaré de l'app, avec un code à usage unique de 60 s. L'app
l'échange, avec son vérificateur PKCE, contre des jetons (`echanger_code`).

Le défi PKCE protège le code contre une autre app qui revendiquerait le même schéma.
"""

import base64
import hashlib
import re
import secrets
from datetime import timedelta
from urllib.parse import urlencode, urlparse

from django.conf import settings
from django.http import HttpResponseRedirect
from django.utils import timezone

from apps.common.journal import journaliser
from apps.common.services import ServiceError

from . import oidc
from .models import CodeEchange

CLE_SESSION = "courtier_mobile"
DUREE_CODE = timedelta(seconds=60)
DUREE_MARQUEUR = timedelta(minutes=10)
DEFI_VALIDE = re.compile(r"^[A-Za-z0-9_-]{43}$")


def empreinte(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def defi_de(verificateur: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verificateur.encode()).digest()).rstrip(b"=").decode()


def demarrer(request, fournisseur: str, app: str, defi: str, methode: str) -> None:
    """Valide la demande de l'app et la retient en session ; sinon `demande_invalide`."""
    declaree = settings.APPS_MOBILES.get(app or "")
    if (
        declaree is None
        or declaree["fournisseur"] != fournisseur
        or not oidc.est_actif(fournisseur)
        or methode != "S256"
        or not DEFI_VALIDE.match(defi or "")
    ):
        raise ServiceError("Demande de connexion mobile invalide.", code="demande_invalide")
    request.session[CLE_SESSION] = {"app": app, "defi": defi, "fournisseur": fournisseur}
    request.session[CLE_SESSION + "_le"] = timezone.now().timestamp()


def reprendre(request, fournisseur: str) -> dict | None:
    """Marqueur posé par `demarrer` pour ce fournisseur (retiré de la session), ou None."""
    marqueur = request.session.pop(CLE_SESSION, None)
    pose_le = request.session.pop(CLE_SESSION + "_le", 0)
    if not marqueur or marqueur.get("fournisseur") != fournisseur:
        return None
    if timezone.now().timestamp() - pose_le > DUREE_MARQUEUR.total_seconds():
        return None
    return marqueur


def oublier(request) -> None:
    request.session.pop(CLE_SESSION, None)
    request.session.pop(CLE_SESSION + "_le", None)


def url_de_retour(app: str, **params) -> str:
    return f"{settings.APPS_MOBILES[app]['retour']}?{urlencode(params)}"


def rediriger_vers_app(app: str, **params) -> HttpResponseRedirect:
    """Redirection vers le schéma déclaré de l'app — le seul que cette réponse autorise
    (Django refuse par défaut tout schéma autre que http, https et ftp)."""
    schema = urlparse(settings.APPS_MOBILES[app]["retour"]).scheme
    classe = type("RedirectionApp", (HttpResponseRedirect,), {"allowed_schemes": [schema]})
    return classe(url_de_retour(app, **params))


def emettre_code(lecteur, *, app: str, fournisseur: str, defi: str) -> str:
    code = secrets.token_urlsafe(32)
    CodeEchange.objects.create(
        empreinte=empreinte(code), lecteur=lecteur, app=app, fournisseur=fournisseur, defi=defi,
        expire_le=timezone.now() + DUREE_CODE,
    )
    journaliser("connexion_mobile", acteur=lecteur, details=f"{fournisseur} → {app}")
    return code
