"""Jetons des apps mobiles : échange du code du courtier, rafraîchissement, déconnexion."""

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.common.services import ServiceError
from apps.comptes import courtier


@api_view(["POST"])
@permission_classes([AllowAny])
def echange(request):
    lecteur = courtier.echanger_code(request.data.get("code"), request.data.get("code_verifier"))
    jeton = RefreshToken.for_user(lecteur)
    return Response({
        "access": str(jeton.access_token),
        "refresh": str(jeton),
        "lecteur": {"nom": lecteur.nom_complet, "categorie": lecteur.categorie, "matricule": lecteur.sub},
    })


@api_view(["POST"])
def deconnexion(request):
    """Met le jeton de rafraîchissement du lecteur connecté en liste noire."""
    try:
        jeton = RefreshToken(request.data.get("refresh") or "")
    except TokenError:
        raise ServiceError("Jeton de rafraîchissement invalide.", code="jeton_invalide") from None
    if str(jeton.get("user_id")) != str(request.user.pk):
        raise ServiceError("Jeton de rafraîchissement invalide.", code="jeton_invalide")
    jeton.blacklist()
    return Response(status=status.HTTP_204_NO_CONTENT)
