"""Compte du lecteur connecté : prêts, réservations, renouveler, réserver, annuler.

Les règles restent dans `circulation.services` ; une règle violée → 400 `{"detail", "code"}`.
Le prêt ou la réservation d'un autre lecteur → 404, comme un identifiant absent.
"""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.catalogue.models import Notice
from apps.circulation import selectors, services
from apps.circulation.models import ACTIVES, Pret, Reservation
from apps.circulation.views_compte import HISTORIQUE

from . import serializers


@api_view(["GET"])
def moi(request):
    historique = (
        Pret.objects.filter(lecteur=request.user, date_retour__isnull=False)
        .select_related("exemplaire__notice").order_by("-date_retour")[:HISTORIQUE]
    )
    return Response(serializers.compte(selectors.fiche(request.user), historique))


@api_view(["POST"])
def renouveler(request, pk):
    p = get_object_or_404(Pret.objects.select_related("exemplaire__notice", "exemplaire__site"), pk=pk, lecteur=request.user, date_retour__isnull=True)
    p = services.renouveler(p, par=request.user)
    return Response(serializers.pret(p))


@api_view(["POST"])
def reserver(request, pk):
    r = services.reserver(get_object_or_404(Notice, pk=pk), request.user, par=request.user)
    return Response(serializers.reservation(r), status=status.HTTP_201_CREATED)


@api_view(["POST"])
def annuler(request, pk):
    r = get_object_or_404(Reservation, pk=pk, lecteur=request.user, statut__in=ACTIVES)
    r = services.annuler_reservation(r, par=request.user)
    return Response(serializers.reservation(r))
