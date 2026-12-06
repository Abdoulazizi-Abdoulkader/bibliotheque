"""Lecture des documents numériques : fichier PDF (pour la liseuse), téléchargement, liseuse.

Toutes passent par `selectors.peut_lire`. Absent, retiré, refusé : même 404, sans détail,
pour ne rien révéler de l'existence d'un document.
"""

from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.urls import reverse

from apps.common.texte import normaliser

from .models import ModeAcces, NatureRessource, RessourceNumerique
from .selectors import peut_lire
from .services import compter_consultation

TYPES_CONTENU = {NatureRessource.PDF: "application/pdf", NatureRessource.EPUB: "application/epub+zip"}


def _ressource_lisible(request, pk, *natures) -> RessourceNumerique:
    ressource = RessourceNumerique.objects.select_related("notice").filter(pk=pk).first()
    if ressource is None or ressource.nature not in natures or not peut_lire(request.user, ressource):
        raise Http404()
    return ressource


def _ouvrir(ressource):
    try:
        return ressource.fichier.open("rb")
    except (FileNotFoundError, ValueError):
        raise Http404() from None


def _proteger(reponse):
    reponse["X-Content-Type-Options"] = "nosniff"
    reponse["Cache-Control"] = "private, no-store"
    return reponse


def fichier(request, pk):
    """Le PDF lui-même, affiché par la liseuse. Jamais le nom d'origine, jamais en pièce jointe."""
    return servir_fichier(_ressource_lisible(request, pk, NatureRessource.PDF))


def servir_fichier(ressource, *, telechargement: bool = False):
    """Réponse du fichier protégé (partagée avec l'API). Le contrôle d'accès est à l'appelant."""
    if telechargement:
        reponse = FileResponse(
            _ouvrir(ressource), as_attachment=True, filename=nom_de_telechargement(ressource),
            content_type=TYPES_CONTENU[ressource.nature],
        )
    else:
        reponse = FileResponse(_ouvrir(ressource), content_type=TYPES_CONTENU[ressource.nature])
        reponse["Content-Disposition"] = "inline"
    return _proteger(reponse)


def nom_de_telechargement(ressource) -> str:
    base = "-".join(normaliser(ressource.notice.titre).split())[:80].strip("-") or "document"
    return f"{base}.{ressource.nature.lower()}"


def telecharger(request, pk):
    ressource = _ressource_lisible(request, pk, NatureRessource.PDF, NatureRessource.EPUB)
    if ressource.mode != ModeAcces.TELECHARGEABLE:
        raise Http404()
    reponse = servir_fichier(ressource, telechargement=True)
    compter_consultation(ressource)
    return reponse


def liseuse(request, pk):
    ressource = _ressource_lisible(request, pk, NatureRessource.PDF, NatureRessource.LIEN)
    compter_consultation(ressource)
    if ressource.nature == NatureRessource.LIEN:
        return redirect(ressource.url)
    donnees = {
        "url": reverse("catalogue:fichier", args=[ressource.pk]),
        "pdfjs": static("vendor/pdfjs/pdf.min.mjs"),
        "worker": static("vendor/pdfjs/pdf.worker.min.mjs"),
    }
    reponse = render(
        request,
        "catalogue/liseuse.html",
        {
            "ressource": ressource,
            "notice": ressource.notice,
            "donnees": donnees,
            "telechargeable": ressource.mode == ModeAcces.TELECHARGEABLE,
        },
    )
    reponse["Cache-Control"] = "private, no-store"
    return reponse
