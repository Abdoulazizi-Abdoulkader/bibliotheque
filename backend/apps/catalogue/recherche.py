"""Recherche dans le catalogue et disponibilité des exemplaires.

La recherche porte sur `Notice.texte_recherche` (minuscules, sans accents),
tenu à jour par les services : chaque terme de la requête doit y figurer.
"""

from django.db.models import Count, Q

from apps.common.texte import normaliser

from .models import HORS_FONDS, Exemplaire, Notice, RessourceNumerique, Site, StatutExemplaire


def rechercher(
    q: str = "",
    *,
    type_document: str = "",
    annee_min: int | None = None,
    annee_max: int | None = None,
    site: str = "",
    disponible: bool = False,
    numerique: bool = False,
):
    notices = Notice.objects.all()
    if numerique:
        notices = notices.filter(pk__in=RessourceNumerique.objects.filter(retiree=False).values("notice"))
    termes = normaliser(q).split()
    for terme in termes:
        notices = notices.filter(texte_recherche__contains=terme)
    if type_document:
        notices = notices.filter(type_document=type_document)
    if annee_min is not None:
        notices = notices.filter(annee__gte=annee_min)
    if annee_max is not None:
        notices = notices.filter(annee__lte=annee_max)
    # Site et disponibilité portent sur les MÊMES exemplaires : « disponible à la FAC »,
    # pas « au fonds de la FAC et disponible ailleurs ».
    if site or disponible:
        exemplaires = Exemplaire.objects.exclude(statut__in=HORS_FONDS)
        if site:
            exemplaires = exemplaires.filter(site__code=site)
        if disponible:
            exemplaires = exemplaires.filter(statut=StatutExemplaire.DISPONIBLE)
        notices = notices.filter(pk__in=exemplaires.values("notice"))
    ordre = ("titre", "pk") if termes else ("-cree_le", "-pk")
    return notices.order_by(*ordre).prefetch_related("auteurs_lies__auteur")


def disponibilite(notice) -> list[dict]:
    """Par site : exemplaires du fonds (hors perdus et retirés) et exemplaires disponibles."""
    lignes = (
        notice.exemplaires.exclude(statut__in=HORS_FONDS)
        .values("site")
        .annotate(total=Count("pk"), disponibles=Count("pk", filter=Q(statut=StatutExemplaire.DISPONIBLE)))
    )
    sites = Site.objects.in_bulk([l["site"] for l in lignes])
    resultat = [{"site": sites[l["site"]], "total": l["total"], "disponibles": l["disponibles"]} for l in lignes]
    return sorted(resultat, key=lambda d: normaliser(d["site"].libelle))
