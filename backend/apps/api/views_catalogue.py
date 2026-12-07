"""Catalogue public et accès aux documents numériques par l'API.

Anonymes admis ; un lecteur qui envoie son jeton est reconnu. `peut_lire` reste la seule
règle de lecture. Le fichier est servi par une adresse signée de courte durée (les
lecteurs PDF des apps chargent une adresse, sans en-tête d'authentification) ; la règle
est revérifiée au téléchargement, et toute issue négative est le même 404.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core import signing
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.catalogue.models import ModeAcces, NatureRessource, Notice, RessourceNumerique, Site, TypeDocument
from apps.catalogue.recherche import disponibilite, rechercher
from apps.catalogue.selectors import peut_lire, ressources_listees
from apps.catalogue.services import compter_consultation
from apps.catalogue.views_lecture import servir_fichier
from apps.circulation.selectors import etat_reservation
from apps.common.adresses import absolue

from . import serializers

SEL_FICHIER = "bibliotheque.api.fichier"
DUREE_ADRESSE = 300  # secondes


def _entier(valeur):
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return None


@api_view(["GET"])
@permission_classes([AllowAny])
def catalogue(request):
    g = request.query_params
    filtres = {
        "type_document": g.get("type", "") if g.get("type", "") in TypeDocument.values else "",
        "annee_min": _entier(g.get("annee_min")),
        "annee_max": _entier(g.get("annee_max")),
        "site": g.get("site", "") if Site.objects.filter(code=g.get("site", "")).exists() else "",
        "disponible": g.get("disponible") == "1",
        "numerique": g.get("numerique") == "1",
    }
    pagination = PageNumberPagination()
    page = pagination.paginate_queryset(serializers.annoter(rechercher(g.get("q", "").strip(), **filtres)), request)
    return pagination.get_paginated_response([serializers.notice_resume(n, request) for n in page])


@api_view(["GET"])
@permission_classes([AllowAny])
def notice(request, pk):
    n = get_object_or_404(serializers.annoter(Notice.objects.prefetch_related("auteurs_lies__auteur", "sujets")), pk=pk)
    lecteur = request.user
    etat = serializers.etat_reservation(etat_reservation(n, lecteur)) if lecteur.is_authenticated else None
    return Response(serializers.notice_detail(
        n, request, disponibilite=disponibilite(n), documents=ressources_listees(n, lecteur), etat=etat,
    ))


def _lisible(lecteur, pk) -> RessourceNumerique:
    ressource = RessourceNumerique.objects.select_related("notice").filter(pk=pk).first()
    if ressource is None or not peut_lire(lecteur, ressource):
        raise Http404
    if ressource.nature == NatureRessource.EPUB and ressource.mode != ModeAcces.TELECHARGEABLE:
        raise Http404
    return ressource


@api_view(["GET"])
@permission_classes([AllowAny])
def acces(request, pk):
    ressource = _lisible(request.user, pk)
    compter_consultation(ressource)
    if ressource.nature == NatureRessource.LIEN:
        return Response({"nature": ressource.nature, "url": ressource.url, "expire_dans": None, "telechargeable": False})
    jeton = signing.TimestampSigner(salt=SEL_FICHIER).sign_object(
        {"r": ressource.pk, "l": request.user.pk if request.user.is_authenticated else None}
    )
    return Response({
        "nature": ressource.nature,
        "url": absolue(request, reverse("api:fichier", args=[jeton])),
        "expire_dans": DUREE_ADRESSE,
        "telechargeable": ressource.mode == ModeAcces.TELECHARGEABLE,
    })


def fichier(request, jeton):
    """Vue Django simple (pas DRF) : l'adresse signée fait foi, aucun jeton d'authentification."""
    try:
        contenu = signing.TimestampSigner(salt=SEL_FICHIER).unsign_object(jeton, max_age=DUREE_ADRESSE)
    except signing.BadSignature:
        raise Http404 from None
    lecteur = AnonymousUser()
    if contenu.get("l") is not None:
        lecteur = get_user_model().objects.filter(pk=contenu["l"], is_active=True).first()
        if lecteur is None:
            raise Http404
    ressource = _lisible(lecteur, contenu.get("r"))
    if ressource.nature == NatureRessource.LIEN:
        raise Http404
    return servir_fichier(ressource, telechargement=ressource.nature == NatureRessource.EPUB, plage=request.headers.get("Range"))
