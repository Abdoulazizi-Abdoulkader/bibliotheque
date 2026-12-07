"""Espace de gestion du catalogue (`/gestion/`) : personnel de la bibliothèque seulement."""

import uuid
from datetime import timedelta

from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse, HttpResponseBadRequest, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.common.services import ServiceError
from apps.comptes.habilitations import habilitation_requise

from . import isbn_distant, recolement, services, unimarc
from .forms import AccesRessourceForm, AjoutExemplairesForm, NoticeForm, RessourceForm, SaisieRapideForm, SiteForm, StatutForm
from .isbn import isbn_valide, normaliser_isbn
from .models import ImportEnAttente, Notice, Recolement, RessourceNumerique, Site, TypeDocument

PERSONNEL = ("bibliothecaire", "admin_bu")
MANQUANTS_A_L_ECRAN = 200


@habilitation_requise(*PERSONNEL)
def accueil(request):
    from apps.depots.models import Depot, StatutDepot

    return render(request, "gestion/accueil.html", {
        "notices": Notice.objects.order_by("-cree_le")[:15],
        "depots_a_traiter": Depot.objects.filter(statut=StatutDepot.SOUMIS).count(),
    })


@habilitation_requise(*PERSONNEL)
def notice_nouvelle(request):
    if request.method == "POST" and request.POST.get("action") == "prefill":
        form, prefill = _preremplir(request.POST.get("isbn", ""))
        return render(request, "gestion/notice_form.html", {"form": form, "titre_page": "Nouvelle notice", "prefill": prefill})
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


def _preremplir(saisi: str):
    """Formulaire vierge rempli depuis la BnF ou Open Library ; aucune écriture."""
    isbn = normaliser_isbn(saisi)
    if not isbn_valide(isbn):
        return SaisieRapideForm(initial={"isbn": saisi.strip()[:20]}), {"etat": "invalide"}
    isbn = isbn_distant.vers_isbn13(isbn)
    existante = Notice.objects.filter(isbn__in={isbn, normaliser_isbn(saisi)}).first()
    if existante:
        return SaisieRapideForm(initial={"isbn": isbn}), {"etat": "existe", "notice": existante}
    trouve = isbn_distant.chercher(isbn)
    if not trouve:
        return SaisieRapideForm(initial={"isbn": isbn}), {"etat": "rien"}
    initial = {"isbn": isbn, "auteurs": "\n".join(trouve["auteurs"]), "sujets": "\n".join(trouve["sujets"])}
    for champ in ("titre", "sous_titre", "editeur", "annee", "langue", "resume"):
        if trouve.get(champ):
            initial[champ] = trouve[champ]
    return SaisieRapideForm(initial=initial), {"etat": "trouve", "source": trouve["source"]}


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
            "ressources": notice.ressources.annotate(vues=Sum("consultations__nombre")),
            "ressource_form": RessourceForm(),
        },
    )


@habilitation_requise(*PERSONNEL)
@require_POST
def ressource_ajouter(request, pk):
    notice = get_object_or_404(Notice, pk=pk)
    form = RessourceForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, "Formulaire incomplet : " + " ".join(e for erreurs in form.errors.values() for e in erreurs))
        return redirect("gestion:notice", notice.pk)
    d = form.cleaned_data
    try:
        services.ajouter_ressource(
            notice, libelle=d["libelle"], visibilite=d["visibilite"], mode=d["mode"], categories=d["categories"],
            fichier=d["fichier"], url=d["url"], par=request.user,
        )
        messages.success(request, "Document ajouté.")
    except ServiceError as e:
        messages.error(request, e.message)
    return redirect("gestion:notice", notice.pk)


@habilitation_requise(*PERSONNEL)
def ressource(request, pk):
    r = get_object_or_404(RessourceNumerique.objects.select_related("notice"), pk=pk)
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "retirer":
                services.retirer_ressource(r, par=request.user)
                messages.success(request, "Document retiré : seul le personnel peut encore l'ouvrir.")
            elif action == "retablir":
                services.retablir_ressource(r, par=request.user)
                messages.success(request, "Document rétabli.")
            elif action == "modifier":
                form = AccesRessourceForm(request.POST)
                if not form.is_valid():
                    return render(request, "gestion/ressource.html", {"ressource": r, "form": form})
                d = form.cleaned_data
                services.modifier_ressource(
                    r, libelle=d["libelle"], visibilite=d["visibilite"], mode=d["mode"], categories=d["categories"], par=request.user
                )
                messages.success(request, "Accès mis à jour.")
            else:
                messages.error(request, "Demande invalide.")
        except ServiceError as e:
            messages.error(request, e.message)
            return redirect("gestion:ressource", r.pk)
        return redirect("gestion:notice", r.notice_id)
    form = AccesRessourceForm(initial={"libelle": r.libelle, "visibilite": r.visibilite, "mode": r.mode, "categories": r.categories})
    return render(request, "gestion/ressource.html", {"ressource": r, "form": form})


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


MAX_ETIQUETTES = 500


def _refus(message: str):
    from django.http import HttpResponseBadRequest

    return HttpResponseBadRequest(message, content_type="text/plain; charset=utf-8")


@habilitation_requise(*PERSONNEL)
def etiquettes(request):
    """PDF des étiquettes : `?notice=<pk>` (hors retirés) ou `?exemplaires=1,2,3` (ordre conservé), `&depart=1..24`."""
    from django.http import HttpResponse

    from .etiquettes import ETIQUETTES_PAR_PAGE, planche_pdf
    from .models import Exemplaire, StatutExemplaire

    try:
        depart = int(request.GET.get("depart", 1))
    except ValueError:
        return _refus("Position de départ invalide.")
    if not 1 <= depart <= ETIQUETTES_PAR_PAGE:
        return _refus(f"La première étiquette libre doit être entre 1 et {ETIQUETTES_PAR_PAGE}.")

    if "notice" in request.GET:
        try:
            notice = Notice.objects.get(pk=int(request.GET["notice"]))
        except (ValueError, Notice.DoesNotExist):
            return _refus("Notice introuvable.")
        exemplaires = list(notice.exemplaires.exclude(statut=StatutExemplaire.RETIRE).select_related("notice"))
    else:
        brut = [morceau for morceau in request.GET.get("exemplaires", "").split(",") if morceau.strip()]
        if not brut:
            return _refus("Aucun exemplaire demandé.")
        if len(brut) > MAX_ETIQUETTES:
            return _refus(f"{MAX_ETIQUETTES} étiquettes au plus par planche.")
        try:
            ids = [int(morceau) for morceau in brut]
        except ValueError:
            return _refus("Identifiants d'exemplaires invalides.")
        trouves = Exemplaire.objects.select_related("notice").in_bulk(ids)
        if len(trouves) != len(set(ids)):
            return _refus("Exemplaire introuvable.")
        exemplaires = [trouves[i] for i in ids]

    if not exemplaires:
        return _refus("Aucun exemplaire à étiqueter.")
    if len(exemplaires) > MAX_ETIQUETTES:
        return _refus(f"{MAX_ETIQUETTES} étiquettes au plus par planche.")
    reponse = HttpResponse(planche_pdf(exemplaires, depart), content_type="application/pdf")
    reponse["Content-Disposition"] = 'inline; filename="etiquettes.pdf"'
    return reponse


DUREE_APERCU = timedelta(hours=24)


def _consommer_apercu(jeton, auteur):
    """Retire l'aperçu sous verrou et rend ses données ; None s'il a déjà servi (ou n'est pas à lui)."""
    try:
        uuid.UUID(str(jeton))
    except ValueError:
        return None
    with transaction.atomic():
        attente = ImportEnAttente.objects.select_for_update().filter(jeton=jeton, auteur=auteur).first()
        if attente is None:
            return None
        donnees = attente.donnees
        attente.delete()
    return donnees


@habilitation_requise(*PERSONNEL)
def import_catalogue(request):
    from django.urls import reverse

    from .import_excel import Analyse, importer, lire_classeur

    if request.method == "POST" and request.POST.get("confirmer"):
        brut = _consommer_apercu(request.POST.get("jeton", ""), request.user)
        if brut is None:
            messages.error(request, "Ce fichier a déjà été importé, ou son aperçu a expiré : renvoyez-le si besoin.")
            return redirect("gestion:import")
        try:
            bilan = importer(Analyse.depuis_dict(brut), par=request.user)
        except ServiceError as e:
            messages.error(request, f"Import annulé, rien n'a été écrit. {e.message}")
            return redirect("gestion:import")
        texte = f"Import terminé : {bilan['notices']} notice(s) créée(s), {bilan['exemplaires']} exemplaire(s)"
        if bilan["exemplaires"]:
            texte += f" ({bilan['premier_code']} à {bilan['dernier_code']})"
        messages.success(request, texte + ".")
        ids = bilan["ids_exemplaires"]
        lien = None
        if ids and len(ids) <= MAX_ETIQUETTES:
            lien = f"{reverse('gestion:etiquettes')}?exemplaires={','.join(map(str, ids))}"
        return render(request, "gestion/import.html", {"bilan": bilan, "lien_etiquettes": lien})

    if request.method == "POST" and request.FILES.get("fichier"):
        ImportEnAttente.objects.filter(cree_le__lt=timezone.now() - DUREE_APERCU).delete()
        analyse = lire_classeur(request.FILES["fichier"])
        if analyse.erreurs:
            return render(request, "gestion/import.html", {"analyse": analyse})
        attente = ImportEnAttente.objects.create(auteur=request.user, donnees=analyse.en_dict())
        return render(
            request,
            "gestion/import_apercu.html",
            {
                "analyse": analyse,
                "jeton": str(attente.jeton),
                "apercu": analyse.lignes[:20],
                "nombre_exemplaires": sum(l.exemplaires for l in analyse.lignes),
                "nouvelles": sum(1 for l in analyse.lignes if not l.notice_existante_id),
            },
        )
    return render(request, "gestion/import.html", {})


@habilitation_requise(*PERSONNEL)
def import_modele(request):
    from io import BytesIO

    from django.http import HttpResponse
    from openpyxl import Workbook

    from .import_excel import COLONNES

    classeur = Workbook()
    feuille = classeur.active
    feuille.title = "Notices"
    feuille.append(list(COLONNES))
    feuille.append([
        "Hydrologie des bassins sahéliens", "", "Issa, Aïcha; Garba, Moussa", "Presses universitaires", 2019,
        "978-2-07-036822-8", "Français", "Livre", "551 ISS", "Hydrologie; Sahel", "", 2, "BUC",
    ])
    tampon = BytesIO()
    classeur.save(tampon)
    reponse = HttpResponse(
        tampon.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    reponse["Content-Disposition"] = 'attachment; filename="modele_import_catalogue.xlsx"'
    return reponse


@habilitation_requise(*PERSONNEL)
def export(request):
    """Export UNIMARC ISO 2709 de tout le catalogue ou d'un type de document."""
    if request.GET.get("format") != "mrc":
        return render(request, "gestion/export.html", {"types": TypeDocument.choices})
    type_document = request.GET.get("type", "")
    notices = Notice.objects.all()
    if type_document:
        if type_document not in TypeDocument.values:
            return HttpResponseBadRequest("Type de document inconnu.")
        notices = notices.filter(type_document=type_document)
    reponse = StreamingHttpResponse(unimarc.exporter(notices), content_type="application/marc")
    reponse["Content-Disposition"] = f'attachment; filename="catalogue-uddm-{timezone.localdate():%Y-%m-%d}.mrc"'
    return reponse


@habilitation_requise(*PERSONNEL)
def recolements(request):
    if request.method == "POST":
        site = get_object_or_404(Site, pk=request.POST.get("site") or 0)
        try:
            r = recolement.ouvrir(site, par=request.user)
        except ServiceError as e:
            messages.error(request, e.message)
            return redirect("gestion:recolements")
        return redirect("gestion:recolement", r.pk)
    campagnes = Recolement.objects.select_related("site").order_by("-ouvert_le")[:50]
    ouverts = {c.site_id for c in Recolement.objects.filter(clos_le__isnull=True)}
    return render(request, "gestion/recolement_liste.html", {
        "campagnes": campagnes, "sites": [s for s in Site.objects.order_by("libelle") if s.pk not in ouverts],
    })


@habilitation_requise(*PERSONNEL)
def recolement_detail(request, pk):
    r = get_object_or_404(Recolement.objects.select_related("site"), pk=pk)
    resultat, erreur = None, None
    if request.method == "POST":
        try:
            if request.POST.get("action") == "cloturer":
                b = recolement.cloturer(r, par=request.user, declarer_perdus=bool(request.POST.get("declarer_perdus")))
                messages.success(request, f"Récolement clos : {b['vus']} vus, {len(b['manquants'])} manquant(s).")
                return redirect("gestion:recolement", r.pk)
            resultat = recolement.pointer(r, request.POST.get("code", ""), par=request.user)
        except ServiceError as e:
            erreur = e.message
        r.refresh_from_db()
    b = recolement.bilan_affiche(r, limite=MANQUANTS_A_L_ECRAN)
    return render(request, "gestion/recolement.html", {
        "r": r, "bilan": b, "manquants": b["manquants"][:MANQUANTS_A_L_ECRAN], "resultat": resultat, "erreur": erreur,
    })


@habilitation_requise(*PERSONNEL)
def recolement_pdf(request, pk):
    r = get_object_or_404(Recolement.objects.select_related("site"), pk=pk)
    reponse = HttpResponse(recolement.bilan_pdf(r), content_type="application/pdf")
    reponse["Content-Disposition"] = f'inline; filename="recolement-{r.site.code}-{r.ouvert_le:%Y-%m-%d}.pdf"'
    return reponse
