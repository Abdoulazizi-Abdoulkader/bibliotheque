"""Espace de gestion du catalogue (`/gestion/`) : personnel de la bibliothèque seulement."""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from apps.common.services import ServiceError
from apps.comptes.habilitations import habilitation_requise

from . import services
from .forms import AjoutExemplairesForm, NoticeForm, SaisieRapideForm, SiteForm, StatutForm
from .models import Notice, Site

PERSONNEL = ("bibliothecaire", "admin_bu")


@habilitation_requise(*PERSONNEL)
def accueil(request):
    return render(request, "gestion/accueil.html", {"notices": Notice.objects.order_by("-cree_le")[:15]})


@habilitation_requise(*PERSONNEL)
def notice_nouvelle(request):
    form = SaisieRapideForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                notice = services.creer_notice(
                    form.donnees_notice(), auteurs=form.auteurs_saisis(), sujets=form.sujets_saisis(), par=request.user
                )
                nombre = form.cleaned_data["nombre_exemplaires"]
                exemplaires = []
                if nombre:
                    exemplaires = services.ajouter_exemplaires(
                        notice, nombre, site=form.cleaned_data["site"], cote=form.cleaned_data["cote_exemplaires"], par=request.user
                    )
        except ServiceError as e:
            form.add_error(None, e.message)
        else:
            if exemplaires:
                messages.success(
                    request,
                    f"Notice enregistrée, {len(exemplaires)} exemplaire(s) : {exemplaires[0].code_barres} à {exemplaires[-1].code_barres}.",
                )
            else:
                messages.success(request, "Notice enregistrée, sans exemplaire.")
            return redirect("gestion:notice", notice.pk)
    return render(request, "gestion/notice_form.html", {"form": form, "titre_page": "Nouvelle notice"})


@habilitation_requise(*PERSONNEL)
def notice_modifier(request, pk):
    notice = get_object_or_404(Notice, pk=pk)
    initial = {
        **{champ: getattr(notice, champ) for champ in NoticeForm.base_fields if champ not in ("auteurs", "sujets", "couverture")},
        "auteurs": "\n".join(a.nom for a in notice.auteurs_ordonnes()),
        "sujets": "\n".join(s.libelle for s in notice.sujets.all()),
    }
    form = NoticeForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            services.modifier_notice(
                notice, form.donnees_notice(), auteurs=form.auteurs_saisis(), sujets=form.sujets_saisis(), par=request.user
            )
        except ServiceError as e:
            form.add_error(None, e.message)
        else:
            messages.success(request, "Notice modifiée.")
            return redirect("gestion:notice", notice.pk)
    return render(request, "gestion/notice_form.html", {"form": form, "notice": notice, "titre_page": "Modifier la notice"})


@habilitation_requise(*PERSONNEL)
def notice(request, pk):
    notice = get_object_or_404(Notice, pk=pk)
    if request.method == "POST":
        action = request.POST.get("action")
        form = AjoutExemplairesForm(request.POST) if action == "ajouter" else StatutForm(request.POST, notice=notice)
        if action in ("ajouter", "statut") and form.is_valid():
            d = form.cleaned_data
            try:
                if action == "ajouter":
                    ajoutes = services.ajouter_exemplaires(notice, d["nombre"], site=d["site"], cote=d["cote"], par=request.user)
                    messages.success(request, f"{len(ajoutes)} exemplaire(s) ajouté(s) : {ajoutes[0].code_barres} à {ajoutes[-1].code_barres}.")
                else:
                    services.changer_statut(d["exemplaire"], d["statut"], motif=d["motif"], par=request.user)
                    messages.success(request, "Statut mis à jour.")
            except ServiceError as e:
                messages.error(request, e.message)
        else:
            messages.error(request, "Demande invalide.")
        return redirect("gestion:notice", notice.pk)
    return render(
        request,
        "gestion/notice.html",
        {
            "notice": notice,
            "auteurs": notice.auteurs_ordonnes(),
            "exemplaires": notice.exemplaires.select_related("site"),
            "ajout_form": AjoutExemplairesForm(initial={"site": Site.objects.filter(code="BUC").first()}),
            "statuts": StatutForm(notice=notice).fields["statut"].choices,
        },
    )


@habilitation_requise("admin_bu")
def sites(request):
    if request.method == "POST":
        try:
            if request.POST.get("action") == "creer":
                form = SiteForm(request.POST)
                if not form.is_valid():
                    raise ServiceError("Le code et le libellé sont obligatoires.", code="site_incomplet")
                services.creer_site(form.cleaned_data["code"], form.cleaned_data["libelle"], par=request.user)
                messages.success(request, "Site créé.")
            elif request.POST.get("action") == "basculer":
                site = get_object_or_404(Site, pk=request.POST.get("site"))
                services.basculer_site(site, par=request.user)
                messages.success(request, f"Site « {site} » {'ouvert' if site.actif else 'fermé'}.")
        except ServiceError as e:
            messages.error(request, e.message)
        return redirect("gestion:sites")
    return render(request, "gestion/sites.html", {"sites": Site.objects.all(), "form": SiteForm()})
