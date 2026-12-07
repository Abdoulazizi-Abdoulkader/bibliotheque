"""Écrans des périodiques (`/gestion/periodiques/`), personnel de la BU."""

from datetime import timedelta

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date

from apps.catalogue.models import Notice
from apps.common.services import ServiceError
from apps.comptes.habilitations import habilitation_requise

from . import selectors, services
from .forms import AbonnementForm
from .models import Abonnement, Numero

PERSONNEL = ("bibliothecaire", "admin_bu")


@habilitation_requise(*PERSONNEL)
def liste(request):
    form = AbonnementForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        notice = Notice.objects.filter(pk=d["notice"]).first()
        if notice is None:
            form.add_error("notice", "Aucune notice sous ce numéro.")
        else:
            try:
                ab = services.creer_abonnement(
                    notice, periodicite=d["periodicite"], debut=d["debut"], site=d["site"], fournisseur=d["fournisseur"], par=request.user
                )
            except ServiceError as e:
                form.add_error(None, e.message)
            else:
                messages.success(request, f"Abonnement créé ; {ab.numeros.count()} numéro(s) attendu(s) sur douze mois.")
                return redirect("periodiques:abonnement", ab.pk)
    return render(request, "periodiques/liste.html", {
        "form": form, "abonnements": Abonnement.objects.select_related("notice", "site"),
        "retards": selectors.en_retard().count(),
    })


@habilitation_requise(*PERSONNEL)
def abonnement(request, pk):
    ab = get_object_or_404(Abonnement.objects.select_related("notice", "site"), pk=pk)
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "recevoir":
                numero = get_object_or_404(Numero, pk=request.POST.get("numero") or 0, abonnement=ab)
                n = services.recevoir(
                    numero, par=request.user, le=parse_date(request.POST.get("le") or "") or None,
                    creer_exemplaire=bool(request.POST.get("creer_exemplaire")),
                )
                suite = f", exemplaire {n.exemplaire.code_barres} à étiqueter" if n.exemplaire else ""
                messages.success(request, f"Numéro « {n.libelle} » reçu{suite}.")
            elif action == "hors_serie":
                n = services.ajouter_hors_serie(ab, request.POST.get("libelle", ""), par=request.user)
                messages.success(request, f"Hors-série « {n.libelle} » ajouté.")
            elif action == "prevoir":
                nombre = services.prevoir(ab, timezone.localdate() + timedelta(days=365), par=request.user)
                messages.success(request, f"{nombre} numéro(s) ajouté(s) à la prévision.")
            elif action == "actif":
                services.changer_actif(ab, not ab.actif, par=request.user)
                messages.success(request, "Abonnement repris." if ab.actif else "Abonnement suspendu : ses numéros ne sont plus réclamés.")
            else:
                raise ServiceError("Action inconnue.", code="action_inconnue")
        except ServiceError as e:
            messages.error(request, e.message)
        return redirect("periodiques:abonnement", ab.pk)
    jour = timezone.localdate()
    numeros = list(ab.numeros.select_related("exemplaire").order_by("recu_le", "date_prevue", "pk"))
    a_recevoir = [n for n in numeros if n.recu_le is None]
    a_recevoir.sort(key=lambda n: (n.date_prevue is None, n.date_prevue or jour))
    recus = sorted((n for n in numeros if n.recu_le), key=lambda n: n.recu_le, reverse=True)
    return render(request, "periodiques/abonnement.html", {
        "ab": ab, "a_recevoir": a_recevoir, "recus": recus, "jour": jour,
        "seuil_retard": jour - selectors.DELAI_RECLAMATION,
    })


@habilitation_requise(*PERSONNEL)
def retards(request):
    return render(request, "periodiques/retards.html", {"numeros": selectors.en_retard()[:500], "jour": timezone.localdate()})
