from datetime import date, timedelta

from django.http import HttpResponse
from django.shortcuts import render

from apps.comptes.habilitations import habilitation_requise

from . import calculs, export

PERSONNEL = ("bibliothecaire", "admin_bu")
DUREE_MAX = timedelta(days=5 * 366)  # au-delà, période par défaut : un calcul borné


def _periode(params) -> tuple[date, date]:
    try:
        debut, fin = date.fromisoformat(params.get("debut", "")), date.fromisoformat(params.get("fin", ""))
    except ValueError:
        return calculs.periode_par_defaut()
    if fin < debut or fin - debut > DUREE_MAX:
        return calculs.periode_par_defaut()
    return debut, fin


@habilitation_requise(*PERSONNEL)
def tableau(request):
    debut, fin = _periode(request.GET)
    stats = calculs.calculer(debut, fin)
    if request.GET.get("format") == "xlsx":
        reponse = HttpResponse(
            export.classeur(stats), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        reponse["Content-Disposition"] = f'attachment; filename="statistiques-{debut:%Y-%m-%d}-{fin:%Y-%m-%d}.xlsx"'
        return reponse
    return render(request, "statistiques/tableau.html", {"debut": debut, "fin": fin, "stats": stats})
