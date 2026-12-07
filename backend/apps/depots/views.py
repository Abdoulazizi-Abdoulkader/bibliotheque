"""Pages de l'étudiant : ses dépôts, nouveau dépôt, suivi et correction."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render

from apps.catalogue.views_lecture import _proteger
from apps.common.services import ServiceError
from apps.comptes.models import Categorie

from . import services
from .forms import DepotForm
from .models import Depot
from .selectors import peut_voir_depot


def _depot_visible(request, pk) -> Depot:
    depot = Depot.objects.select_related("deposant").filter(pk=pk).first()
    if depot is None or not peut_voir_depot(request.user, depot):
        raise Http404()
    return depot


@login_required
def mes_depots(request):
    return render(request, "depots/mes_depots.html", {
        "depots": Depot.objects.filter(deposant=request.user),
        "peut_deposer": request.user.categorie == Categorie.ETUDIANT,
    })


@login_required
def nouveau(request):
    if request.user.categorie != Categorie.ETUDIANT:
        raise PermissionDenied
    form = DepotForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            depot = services.deposer(request.user, form.donnees(), form.cleaned_data["fichier"], attestations=True)
        except ServiceError as e:
            form.add_error(None, e.message)
        else:
            messages.success(request, "Votre dépôt est enregistré. La bibliothèque vous préviendra par e-mail de sa décision.")
            return redirect("depots:depot", depot.pk)
    return render(request, "depots/formulaire.html", {"form": form, "depot": None})


@login_required
def depot(request, pk):
    depot = _depot_visible(request, pk)
    form = None
    if depot.deposant_id == request.user.pk and depot.modifiable:
        form = DepotForm(request.POST or None, request.FILES or None, initial=DepotForm.depuis(depot))
        if request.method == "POST":
            try:
                if request.POST.get("action") == "retirer":
                    services.retirer_depot(depot, par=request.user)
                    messages.success(request, "Dépôt retiré.")
                    return redirect("depots:mes_depots")
                if form.is_valid():
                    services.modifier_depot(depot, form.donnees(), form.cleaned_data["fichier"], par=request.user, attestations=True)
                    messages.success(request, "Dépôt mis à jour et renvoyé à la bibliothèque.")
                    return redirect("depots:depot", depot.pk)
            except ServiceError as e:
                form.add_error(None, e.message)
    return render(request, "depots/depot.html", {"depot": depot, "form": form})


@login_required
def fichier(request, pk):
    depot = _depot_visible(request, pk)
    try:
        f = depot.fichier.open("rb")
    except (FileNotFoundError, ValueError):
        raise Http404() from None
    reponse = FileResponse(f, content_type="application/pdf")
    reponse["Content-Disposition"] = "inline"
    return _proteger(reponse)
