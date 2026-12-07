"""Durées de conservation des données personnelles de la circulation.

Après `DONNEES_HISTORIQUE_MOIS` (12) : un prêt rendu est détaché de son lecteur (il garde
catégorie, entité et cycle copiés pour les statistiques, et les agents qui l'ont traité) ;
une réservation close, de même (12 mois après sa création) ; les suspensions terminées sont supprimées ; les lignes du journal qui
nomment un lecteur (circulation, connexions) sont supprimées et l'adresse IP des autres
effacée. Le reste du journal est supprimé après `JOURNAL_CONSERVATION_MOIS` (36).

Un prêt en cours, ou lié à une suspension encore en cours, n'est jamais anonymisé.
"""

import calendar
from datetime import date, datetime, time

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.common.models import JournalActivite

from .models import ACTIVES, Pret, Reservation, Suspension

# Actions du journal dont les détails désignent un lecteur.
ACTIONS_NOMINATIVES = (
    "pret", "retour", "renouvellement", "perte", "reservation", "reservation_annulee", "reservation_expiree",
    "mise_de_cote", "suspension", "suspension_levee", "connexion", "connexion_mobile", "connexion_sso_creation", "connexion_sso_maj",
    "deconnexion", "jetons_mobiles", "compte_ferme_par_fournisseur",
    "suggestion_creee", "suggestion_acceptee", "suggestion_refusee", "suggestion_arrivee",
    "depot_soumis", "depot_modifie", "depot_retire",
)

# Actes du personnel sur le fonds et l'organisation : gardés JOURNAL_CONSERVATION_MOIS.
# Toute action journalisée figure dans l'une des deux listes (test_toutes_les_actions_journalisees_sont_classees).
ACTIONS_NON_NOMINATIVES = (
    "notice_creee", "notice_modifiee", "exemplaires_ajoutes", "statut_exemplaire", "ressource_ajoutee",
    "ressource_modifiee", "ressource_retiree", "ressource_retablie", "site_cree", "site_ouvert", "site_ferme", "regle_circulation",
    "regle_circulation_supprimee", "fermeture", "fermeture_supprimee", "recolement_ouvert", "recolement_clos",
    "abonnement_cree", "abonnement_modifie", "numeros_prevus", "numero_ajoute", "numero_recu",
    "depot_a_corriger", "depot_valide", "depot_refuse", "habilitation_octroyee", "habilitation_retiree",
)


def mois_avant(jour: date, mois: int) -> date:
    """Le même quantième `mois` mois plus tôt (ramené au dernier jour du mois si besoin)."""
    total = jour.year * 12 + jour.month - 1 - mois
    annee, m = divmod(total, 12)
    return date(annee, m + 1, min(jour.day, calendar.monthrange(annee, m + 1)[1]))


def _instant(jour: date) -> datetime:
    return timezone.make_aware(datetime.combine(jour, time.min))


def anonymiser(jour: date | None = None) -> dict:
    """Applique les durées de conservation ; relancée le même jour, ne fait rien de plus."""
    jour = jour or timezone.localdate()
    seuil = mois_avant(jour, settings.DONNEES_HISTORIQUE_MOIS)
    seuil_journal = mois_avant(jour, settings.JOURNAL_CONSERVATION_MOIS)
    avant, avant_journal = _instant(seuil), _instant(seuil_journal)
    suspension_en_cours = Q(suspensions__levee_le__isnull=True, suspensions__fin__gte=jour)
    with transaction.atomic():
        prets = (
            Pret.objects.filter(lecteur__isnull=False, date_retour__lt=avant)
            .exclude(pk__in=Pret.objects.filter(suspension_en_cours).values("pk"))
            .update(lecteur=None)
        )
        reservations = (
            Reservation.objects.exclude(statut__in=ACTIVES).filter(lecteur__isnull=False, creee_le__lt=avant).update(lecteur=None)
        )
        suspensions, _ = Suspension.objects.filter(
            Q(levee_le__lt=avant) | Q(levee_le__isnull=True, fin__lt=seuil)
        ).delete()
        journal = JournalActivite.objects
        supprimes, _ = journal.filter(
            Q(action__in=ACTIONS_NOMINATIVES, horodatage__lt=avant) | Q(horodatage__lt=avant_journal)
        ).delete()
        ip = journal.filter(horodatage__lt=avant, ip__isnull=False).update(ip=None)
    depots = _purger_depots(avant)
    return {"prets": prets, "reservations": reservations, "suspensions": suspensions, "journal_supprime": supprimes,
            "ip_effacees": ip, "depots": depots, "suggestions": _anonymiser_suggestions(avant)}


def _anonymiser_suggestions(avant) -> int:
    """Suggestions auxquelles la BU a répondu (acceptée, refusée, arrivée) depuis le délai : le lecteur et son motif
    (texte libre, qui peut le désigner) sont effacés ; titre, auteur et éditeur proposés restent."""
    from apps.acquisitions.models import StatutSuggestion, Suggestion

    return Suggestion.objects.exclude(statut=StatutSuggestion.NOUVELLE).filter(
        traitee_le__lt=avant, lecteur__isnull=False
    ).update(lecteur=None, motif="")


def _purger_depots(avant) -> int:
    """Dépôts refusés ou retirés depuis le délai : ligne et PDF supprimés (un dépôt validé est gardé)."""
    from apps.depots.models import Depot, StatutDepot

    nombre = 0
    for depot in Depot.objects.filter(statut__in=(StatutDepot.REFUSE, StatutDepot.RETIRE), modifie_le__lt=avant):
        depot.fichier.delete(save=False)
        depot.delete()
        nombre += 1
    return nombre
