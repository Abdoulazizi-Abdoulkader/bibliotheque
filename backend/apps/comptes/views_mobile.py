"""Départ du courtier mobile ; le retour passe par `views.oidc_retour`."""

from django.http import HttpResponseBadRequest

from apps.common.services import ServiceError

from . import courtier, oidc
from .views import MESSAGES_ERREUR, retour_oidc_url


def mobile_debut(request, fournisseur):
    app = request.GET.get("app", "")
    try:
        courtier.demarrer(
            request, fournisseur, app, request.GET.get("code_challenge", ""), request.GET.get("code_challenge_method", "")
        )
    except ServiceError as e:
        # Jamais de redirection vers un schéma non vérifié.
        return HttpResponseBadRequest(e.message, content_type="text/plain; charset=utf-8")
    try:
        return oidc.rediriger_vers(request, fournisseur, retour_oidc_url(request, fournisseur))
    except oidc.ErreurConnexion as e:
        courtier.oublier(request)
        return courtier.rediriger_vers_app(app, erreur=e.code, message=MESSAGES_ERREUR[e.code])
