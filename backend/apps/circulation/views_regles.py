"""Règles de circulation : réservé à l'administration de la bibliothèque."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from apps.common.services import ServiceError
from apps.comptes.habilitations import habilitation_requise

from . import services
from .forms import RegleForm
from .models import RegleCirculation


@habilitation_requise("admin_bu")
def regles(request):
    form = RegleForm(request.POST or None) if request.POST.get("action") != "supprimer" else RegleForm()
    if request.method == "POST":
        try:
            if request.POST.get("action") == "supprimer":
                services.supprimer_regle(get_object_or_404(RegleCirculation, pk=request.POST.get("regle")), par=request.user)
                messages.success(request, "Règle supprimée.")
                return redirect("circulation:regles")
            if form.is_valid():
                services.enregistrer_regle(**form.cleaned_data, par=request.user)
                messages.success(request, "Règle enregistrée.")
                return redirect("circulation:regles")
        except ServiceError as e:
            form.add_error(None, e.message)
    return render(request, "circulation/regles.html", {"regles": RegleCirculation.objects.all(), "form": form})
