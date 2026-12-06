from django.contrib import messages
from django.db.models import Q
from django.shortcuts import redirect, render

from apps.common.services import ServiceError

from .forms import HabilitationForm
from .habilitations import habilitation_requise, octroyer, retirer
from .models import Habilitation, Lecteur, Module


def connexion(request):
    return render(request, "comptes/connexion.html")


@habilitation_requise(Module.ADMIN_BU)
def habilitations(request):
    if request.method == "POST":
        form = HabilitationForm(request.POST)
        if form.is_valid():
            action = octroyer if form.cleaned_data["action"] == "octroyer" else retirer
            try:
                action(form.cleaned_data["lecteur"], form.cleaned_data["module"], par=request.user)
                messages.success(request, "Droits mis à jour.")
            except ServiceError as e:
                messages.error(request, e.message)
        else:
            messages.error(request, "Demande invalide.")
        return redirect("comptes:habilitations")

    q = request.GET.get("q", "").strip()
    resultats = []
    if q:
        resultats = Lecteur.objects.filter(Q(nom_complet__icontains=q) | Q(sub__icontains=q)).order_by("nom_complet")[:30]
    return render(
        request,
        "comptes/habilitations.html",
        {
            "q": q,
            "resultats": resultats,
            "habilitations": Habilitation.objects.select_related("lecteur").order_by("module", "lecteur__nom_complet"),
            "modules": Module.choices,
        },
    )
