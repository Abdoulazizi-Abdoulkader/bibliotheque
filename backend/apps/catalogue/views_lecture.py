"""Lecture des documents numériques : fichier PDF (pour la liseuse), téléchargement, liseuse.

Toutes passent par `selectors.peut_lire`. Absent, retiré, refusé : même 404, sans détail,
pour ne rien révéler de l'existence d'un document.
"""

import re

from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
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
    reponse["Accept-Ranges"] = "bytes"
    reponse["X-Content-Type-Options"] = "nosniff"
    reponse["Cache-Control"] = "private, no-store"
    return reponse


def fichier(request, pk):
    """Le PDF lui-même, affiché par la liseuse. Jamais le nom d'origine, jamais en pièce jointe."""
    return servir_fichier(_ressource_lisible(request, pk, NatureRessource.PDF), plage=request.headers.get("Range"))


PLAGE = re.compile(r"bytes=(\d{0,18})-(\d{0,18})")  # bornées : int() refuse au-delà de 4 300 chiffres
HORS_FICHIER = "hors"
BLOC = 64 * 1024


def _lire_plage(entete: str | None, taille: int):
    """(début, fin) inclus pour une plage unique valide ; HORS_FICHIER si elle ne tombe pas
    dans le fichier (416) ; None sinon (en-tête absent, mal formé, ou plusieurs plages : fichier entier)."""
    m = PLAGE.fullmatch((entete or "").strip())
    if m is None or m.groups() == ("", ""):
        return None
    debut, fin = m.groups()
    if debut == "":  # suffixe : les `fin` derniers octets
        n = int(fin)
        return (max(0, taille - n), taille - 1) if n and taille else HORS_FICHIER
    debut = int(debut)
    if fin and int(fin) < debut:
        return None
    if debut >= taille:
        return HORS_FICHIER
    return debut, min(int(fin), taille - 1) if fin else taille - 1


def _morceaux(f, debut: int, longueur: int):
    try:
        f.seek(debut)
        while longueur > 0:
            bloc = f.read(min(BLOC, longueur))
            if not bloc:
                break
            longueur -= len(bloc)
            yield bloc
    finally:
        f.close()


def servir_fichier(ressource, *, telechargement: bool = False, plage: str | None = None):
    """Réponse du fichier protégé (partagée avec l'API). Le contrôle d'accès est à l'appelant.

    `plage` : l'en-tête `Range`. Une plage unique valide → 206 (la liseuse ouvre un gros PDF
    sans tout télécharger) ; hors du fichier → 416 ; sinon le fichier entier.
    """
    if plage:
        f = _ouvrir(ressource)
        taille = f.size
        bornes = _lire_plage(plage, taille)
        if bornes == HORS_FICHIER:
            f.close()
            reponse = HttpResponse(status=416)
            reponse["Content-Range"] = f"bytes */{taille}"
            return _proteger(reponse)
        if bornes is not None:
            debut, fin = bornes
            reponse = StreamingHttpResponse(
                _morceaux(f, debut, fin - debut + 1), status=206, content_type=TYPES_CONTENU[ressource.nature]
            )
            reponse["Content-Range"] = f"bytes {debut}-{fin}/{taille}"
            reponse["Content-Length"] = str(fin - debut + 1)
            reponse["Content-Disposition"] = (
                f'attachment; filename="{nom_de_telechargement(ressource)}"' if telechargement else "inline"
            )
            return _proteger(reponse)
        f.close()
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
    reponse = servir_fichier(ressource, telechargement=True, plage=request.headers.get("Range"))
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
        # La couche de texte (lue par les lecteurs d'écran) n'est pas sélectionnable en lecture seule.
        "lecture_seule": ressource.mode == ModeAcces.LECTURE_SEULE,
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
