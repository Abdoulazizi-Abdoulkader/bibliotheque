"""« Mon compte » : prêts, réservations, suspension du lecteur connecté ; réserver depuis la notice."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.acquisitions.models import Suggestion
from apps.catalogue.models import Notice
from apps.common.services import ServiceError

from . import selectors, services
from .models import ACTIVES, Pret, Reservation

HISTORIQUE = 50


@login_required
def compte(request):
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "renouveler":
                # Le prêt d'un autre lecteur : même 404 qu'un identifiant absent.
                pret = get_object_or_404(Pret, pk=request.POST.get("pret"), lecteur=request.user, date_retour__isnull=True)
                pret = services.renouveler(pret, par=request.user)
                messages.success(request, f"Renouvelé : « {pret.exemplaire.notice.titre} », à rendre le {pret.echeance:%d/%m/%Y}.")
            elif action == "annuler":
                reservation = get_object_or_404(Reservation, pk=request.POST.get("reservation"), lecteur=request.user, statut__in=ACTIVES)
                services.annuler_reservation(reservation, par=request.user)
                messages.success(request, f"Réservation annulée : « {reservation.notice.titre} ».")
            else:
                raise Http404
        except ServiceError as e:
            messages.error(request, e.message)
        return redirect("circulation:compte")
    contexte = selectors.fiche(request.user)
    contexte["historique"] = (
        Pret.objects.filter(lecteur=request.user, date_retour__isnull=False).select_related("exemplaire__notice").order_by("-date_retour")[:HISTORIQUE]
    )
    contexte["suggestions"] = Suggestion.objects.filter(lecteur=request.user)[:20]
    return render(request, "circulation/compte.html", contexte)


@login_required
@require_POST
def reserver(request, pk):
    notice = get_object_or_404(Notice, pk=pk)
    try:
        services.reserver(notice, request.user, par=request.user)
    except ServiceError as e:
        messages.error(request, e.message)
    else:
        messages.success(request, "Réservation enregistrée : vous recevrez un e-mail quand un exemplaire sera mis de côté pour vous.")
    return redirect("catalogue:notice", notice.pk)
