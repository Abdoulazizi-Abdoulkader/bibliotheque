"""Jours d'ouverture de la bibliothèque.

Fermé : les jours de la semaine de `CIRCULATION_JOURS_FERMES` (0 = lundi … 6 = dimanche ;
dimanche par défaut) et les périodes `Fermeture` saisies par l'administration. Une échéance
tombe toujours un jour ouvert ; le retard et le délai de retrait se comptent en jours ouverts.
"""

from datetime import date, timedelta

from django.conf import settings

from apps.common.services import ServiceError

from .models import Fermeture

HORIZON_JOURS = 400  # au-delà, le calendrier est jugé entièrement fermé


def _fermetures(debut: date, fin: date) -> list[tuple[date, date]]:
    return list(Fermeture.objects.filter(debut__lte=fin, fin__gte=debut).values_list("debut", "fin"))


def _ouvert(jour: date, fermetures) -> bool:
    if jour.weekday() in settings.CIRCULATION_JOURS_FERMES:
        return False
    return not any(d <= jour <= f for d, f in fermetures)


def est_ouvert(jour: date) -> bool:
    return _ouvert(jour, _fermetures(jour, jour))


def _calendrier_ferme():
    return ServiceError(
        "Aucun jour d'ouverture dans l'année qui vient : vérifiez les jours de fermeture.", code="calendrier_ferme"
    )


def prochain_jour_ouvert(jour: date) -> date:
    """Le jour lui-même s'il est ouvert, sinon le premier jour ouvert qui suit."""
    fermetures = _fermetures(jour, jour + timedelta(days=HORIZON_JOURS))
    for i in range(HORIZON_JOURS + 1):
        candidat = jour + timedelta(days=i)
        if _ouvert(candidat, fermetures):
            return candidat
    raise _calendrier_ferme()


def echeance_effective(echeance: date) -> date:
    """Le jour où rendre sans retard : l'échéance, ou le premier jour ouvert qui la suit si la BU
    est fermée ce jour-là (fermeture saisie après le prêt, prêt antérieur au calendrier)."""
    return prochain_jour_ouvert(echeance)


def jours_ouverts_entre(debut: date, fin: date) -> int:
    """Nombre de jours ouverts dans ]debut, fin]."""
    if fin <= debut:
        return 0
    fermetures = _fermetures(debut + timedelta(days=1), fin)
    return sum(1 for i in range(1, (fin - debut).days + 1) if _ouvert(debut + timedelta(days=i), fermetures))


def ajouter_jours_ouverts(jour: date, n: int) -> date:
    """Le n-ième jour ouvert après `jour`."""
    fermetures = _fermetures(jour, jour + timedelta(days=HORIZON_JOURS))
    compte = 0
    for i in range(1, HORIZON_JOURS + 1):
        candidat = jour + timedelta(days=i)
        if _ouvert(candidat, fermetures):
            compte += 1
            if compte == n:
                return candidat
    raise _calendrier_ferme()
