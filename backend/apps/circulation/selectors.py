"""Lectures de la circulation pour les écrans (fiche lecteur, compte, notice)."""

from django.utils import timezone

from apps.catalogue.models import HORS_FONDS, StatutExemplaire

from . import regles
from .models import ACTIVES, Pret, Reservation
from .services import rang_dans_la_file


def prets_en_cours(lecteur) -> list[Pret]:
    jour = timezone.localdate()
    prets = list(
        Pret.objects.filter(lecteur=lecteur, date_retour__isnull=True)
        .select_related("exemplaire__notice", "exemplaire__site")
        .order_by("echeance", "pk")
    )
    for p in prets:
        p.retard = p.jours_de_retard(jour)
        regle = regles.regle_pour(lecteur, p.exemplaire.notice.type_document)
        p.renouvelable = not p.retard and regle is not None and p.renouvellements < regle.renouvellements
    return prets


def reservations_actives(lecteur) -> list[Reservation]:
    reservations = list(
        Reservation.objects.filter(lecteur=lecteur, statut__in=ACTIVES).select_related("notice", "exemplaire__site")
    )
    for r in reservations:
        r.rang = rang_dans_la_file(r)
    return reservations


def fiche(lecteur) -> dict:
    """Tout ce que le guichet et « mon compte » montrent d'un lecteur."""
    generale = regles.regle_generale(lecteur)
    prets = prets_en_cours(lecteur)
    return {
        "lecteur": lecteur,
        "prets": prets,
        "max_prets": generale.max_prets if generale else 0,
        "reservations": reservations_actives(lecteur),
        "suspendu_jusqua": regles.suspendu_jusqua(lecteur),
        "suspensions": list(lecteur.suspensions.filter(levee_le__isnull=True, fin__gte=timezone.localdate()).order_by("debut")),
        "motif_refus": regles.motif_refus(lecteur, pour="emprunter"),
    }


def etat_reservation(notice, lecteur) -> dict:
    """Pour la page notice : réservation en cours du lecteur, possibilité de réserver, ou raison du refus."""
    etat = {"reservation": None, "peut_reserver": False, "motif": None}
    if not getattr(lecteur, "is_authenticated", False):
        return etat
    reservation = Reservation.objects.filter(notice=notice, lecteur=lecteur, statut__in=ACTIVES).select_related("exemplaire__site").first()
    if reservation:
        reservation.rang = rang_dans_la_file(reservation)
        etat["reservation"] = reservation
        return etat
    fonds = notice.exemplaires.exclude(statut__in=HORS_FONDS)
    if not fonds.exists() or fonds.filter(statut=StatutExemplaire.DISPONIBLE, site__actif=True).exists():
        return etat
    if Pret.objects.filter(exemplaire__notice=notice, lecteur=lecteur, date_retour__isnull=True).exists():
        return etat
    etat["motif"] = regles.motif_refus(lecteur, pour="reserver")
    etat["peut_reserver"] = etat["motif"] is None
    return etat
