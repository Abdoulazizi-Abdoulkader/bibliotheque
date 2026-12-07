"""Pages publiques du catalogue : ouvertes à tous, connectés ou non."""

from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render

from .models import Notice, Site, TypeDocument
from .recherche import disponibilite, rechercher
from .selectors import ressources_listees

PAR_PAGE = 20


def _entier(valeur):
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return None


def recherche(request):
    g = request.GET
    type_document = g.get("type", "") if g.get("type", "") in TypeDocument.values else ""
    site = g.get("site", "") if Site.objects.filter(code=g.get("site", "")).exists() else ""
    filtres = {
        "type_document": type_document,
        "annee_min": _entier(g.get("annee_min")),
        "annee_max": _entier(g.get("annee_max")),
        "site": site,
        "disponible": g.get("disponible") == "1",
        "numerique": g.get("numerique") == "1",
    }
    q = g.get("q", "").strip()
    page = Paginator(rechercher(q, **filtres), PAR_PAGE).get_page(g.get("page"))
    parametres = g.copy()
    parametres.pop("page", None)
    return render(
        request,
        "catalogue/recherche.html",
        {
            "q": q,
            "filtres": filtres,
            "page": page,
            "parametres": parametres.urlencode(),
            "types": TypeDocument.choices,
            "sites": Site.objects.filter(actif=True),
        },
    )


def notice(request, pk):
    n = get_object_or_404(Notice.objects.prefetch_related("sujets"), pk=pk)
    numeros = []
    if n.type_document == TypeDocument.REVUE:
        from apps.periodiques.selectors import numeros_recus

        numeros = numeros_recus(n)[:60]
    return render(
        request,
        "catalogue/notice.html",
        {
            "notice": n,
            "auteurs": n.auteurs_ordonnes(),
            "disponibilite": disponibilite(n),
            "documents": ressources_listees(n, request.user),
            "numeros": numeros,
        },
    )
