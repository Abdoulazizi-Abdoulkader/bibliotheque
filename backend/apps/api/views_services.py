"""Routes réservées aux autres applications de l'UDDM (pas aux lecteurs) : clé de service, pas de JWT."""

import hashlib
import hmac

from django.conf import settings
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.common.adresses import absolue
from apps.depots import doublons as recherche_doublons

REQUETE_MAX = 500


def service_reconnu(request) -> str | None:
    """Nom du service dont la clé (`X-Cle-Service`) correspond à une empreinte de `SERVICES_CLES`."""
    cle = request.headers.get("X-Cle-Service", "")
    if not cle:
        return None
    empreinte = hashlib.sha256(cle.encode()).hexdigest()
    trouve = None
    for nom, attendue in settings.SERVICES_CLES.items():
        if hmac.compare_digest(empreinte, attendue):
            trouve = nom
    return trouve


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def doublons(request):
    if service_reconnu(request) is None:
        return Response({"detail": "Clé de service invalide.", "code": "cle_invalide"}, status=401)
    q = request.query_params.get("q", "")
    if len(q) > REQUETE_MAX:
        return Response({"detail": f"Requête trop longue ({REQUETE_MAX} caractères au plus).", "code": "requete_trop_longue"}, status=400)
    resultats = recherche_doublons.chercher(q)
    for r in resultats:
        if r["url"]:
            r["url"] = absolue(request, r["url"])
    return Response({"resultats": resultats})
