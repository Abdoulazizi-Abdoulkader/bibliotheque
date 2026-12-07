import mimetypes
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404
from django.shortcuts import render


def accueil(request):
    return render(request, "accueil.html")


def confidentialite(request):
    return render(request, "confidentialite.html", {
        "historique_mois": settings.DONNEES_HISTORIQUE_MOIS,
        "journal_mois": settings.JOURNAL_CONSERVATION_MOIS,
        "session_heures": settings.SESSION_COOKIE_AGE // 3600,
    })


def accessibilite(request):
    return render(request, "accessibilite.html", {"contact": settings.CONTACT_BIBLIOTHEQUE})


TYPES_COUVERTURE = {"image/jpeg", "image/png", "image/gif", "image/webp"}


def couverture(request, nom):
    """Couverture d'une notice (`MEDIA_ROOT/couvertures/`), publique comme le catalogue.

    Seul ce dossier est servi, et seulement des images : sur o2switch, `MEDIA_ROOT` est hors de la racine web, et rien
    d'autre ne le sert.
    """
    if "/" in nom or "\\" in nom or nom.startswith("."):
        raise Http404
    type_mime, _ = mimetypes.guess_type(nom)
    if type_mime not in TYPES_COUVERTURE:
        raise Http404
    chemin = Path(settings.MEDIA_ROOT) / "couvertures" / nom
    if not chemin.is_file():
        raise Http404
    reponse = FileResponse(chemin.open("rb"), content_type=type_mime)
    reponse["Cache-Control"] = "public, max-age=86400"
    return reponse
