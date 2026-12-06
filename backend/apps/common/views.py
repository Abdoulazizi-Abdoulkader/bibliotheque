from django.conf import settings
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
