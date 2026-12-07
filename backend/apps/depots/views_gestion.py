"""File des dépôts et décisions, pour le personnel de la BU."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from apps.common.services import ServiceError
from apps.comptes.habilitations import habilitation_requise

from . import services
from .forms import ValidationForm, _decouper
from .models import Depot, StatutDepot

PERSONNEL = ("bibliothecaire", "admin_bu")


@habilitation_requise(*PERSONNEL)
def liste(request):
    statut = request.GET.get("statut", StatutDepot.SOUMIS)
    if statut not in StatutDepot.values:
        statut = StatutDepot.SOUMIS
    return render(request, "depots/gestion_liste.html", {
        "depots": Depot.objects.filter(statut=statut).select_related("deposant").order_by("cree_le"),
        "statut": statut, "statuts": StatutDepot.choices,
    })


@habilitation_requise(*PERSONNEL)
def depot(request, pk):
    depot = get_object_or_404(Depot.objects.select_related("deposant"), pk=pk)
    form = ValidationForm(initial=ValidationForm.depuis(depot))
    erreur = None
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "valider":
                form = ValidationForm(request.POST)
                if form.is_valid():
                    c = dict(form.cleaned_data)
                    version = c.pop("version")
                    notice = services.valider(depot, par=request.user, version=version,
                                              corrections={**c, "mots_cles": _decouper(c["mots_cles"])})
                    messages.success(request, "Dépôt validé : la notice est au catalogue.")
                    return redirect("gestion:notice", notice.pk)
            elif action in ("corriger", "refuser"):
                decision = services.demander_correction if action == "corriger" else services.refuser
                decision(depot, request.POST.get("motif", ""), par=request.user)
                messages.success(request, "Décision enregistrée ; l'étudiant est prévenu par e-mail.")
                return redirect("depots_gestion:liste")
        except ServiceError as e:
            erreur = e.message
    return render(request, "depots/gestion_depot.html", {"depot": depot, "form": form, "erreur": erreur})
