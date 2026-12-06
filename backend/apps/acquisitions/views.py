"""Suggestions d'achat : page du lecteur (`/suggestions/`) et file du personnel (`/gestion/suggestions/`)."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from apps.catalogue.models import Notice
from apps.common.services import ServiceError
from apps.comptes.habilitations import habilitation_requise

from . import services
from .forms import SuggestionForm
from .models import StatutSuggestion, Suggestion

PERSONNEL = ("bibliothecaire", "admin_bu")


@login_required
def suggerer(request):
    form = SuggestionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            s = services.suggerer(request.user, **form.cleaned_data)
        except ServiceError as e:
            form.add_error(None, e.message)
        else:
            messages.success(request, f"Suggestion envoyée : « {s.titre} ». Vous recevrez la réponse par e-mail.")
            return redirect("acquisitions:suggerer")
    return render(request, "acquisitions/suggerer.html", {
        "form": form, "suggestions": Suggestion.objects.filter(lecteur=request.user)[:20],
    })


@habilitation_requise(*PERSONNEL)
def liste(request):
    statut = request.GET.get("statut", StatutSuggestion.NOUVELLE)
    if statut not in StatutSuggestion.values:
        statut = StatutSuggestion.NOUVELLE
    return render(request, "acquisitions/gestion_liste.html", {
        "suggestions": Suggestion.objects.filter(statut=statut).select_related("lecteur").order_by("creee_le")[:200],
        "statut": statut, "statuts": StatutSuggestion.choices,
    })


@habilitation_requise(*PERSONNEL)
def suggestion(request, pk):
    s = get_object_or_404(Suggestion.objects.select_related("lecteur", "notice"), pk=pk)
    erreur = None
    if request.method == "POST":
        action, reponse = request.POST.get("action"), request.POST.get("reponse", "")
        try:
            if action == "accepter":
                services.accepter(s, par=request.user, reponse=reponse)
            elif action == "refuser":
                services.refuser(s, reponse, par=request.user)
            elif action == "arrivee":
                brut = request.POST.get("notice", "").strip()
                notice = Notice.objects.filter(pk=int(brut)).first() if brut.isdigit() and len(brut) <= 18 else None
                if notice is None:
                    raise ServiceError("Numéro de notice introuvable.", code="notice_introuvable")
                services.marquer_arrivee(s, notice, par=request.user)
            else:
                raise ServiceError("Action inconnue.", code="action_inconnue")
        except ServiceError as e:
            erreur = e.message
        else:
            messages.success(request, "Décision enregistrée ; le lecteur est prévenu par e-mail.")
            return redirect("acquisitions_gestion:suggestion", s.pk)
    candidate = Notice.objects.filter(isbn=s.isbn).first() if s.isbn else None
    return render(request, "acquisitions/gestion_suggestion.html", {"s": s, "erreur": erreur, "candidate": candidate})
