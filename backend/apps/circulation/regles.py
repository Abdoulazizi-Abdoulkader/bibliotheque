"""Qui peut emprunter, renouveler, réserver — et selon quelle règle."""

from datetime import timedelta

from django.conf import settings
from django.db.models import Max
from django.utils import timezone

from apps.comptes.models import Categorie

from . import calendrier
from .models import Pret, RegleCirculation

OPERATIONS = ("emprunter", "renouveler", "reserver")


def regle_generale(lecteur) -> RegleCirculation | None:
    return RegleCirculation.objects.filter(categorie=lecteur.categorie, type_document="").first()


def regle_pour(lecteur, type_document: str) -> RegleCirculation | None:
    """Règle du type de document pour la catégorie du lecteur, sinon règle générale, sinon None."""
    regles = {r.type_document: r for r in RegleCirculation.objects.filter(categorie=lecteur.categorie, type_document__in=[type_document, ""])}
    return regles.get(type_document) or regles.get("")


def suspendu_jusqua(lecteur, jour=None):
    """Dernier jour de suspension (inclus) en cours ou à venir, ou None."""
    jour = jour or timezone.localdate()
    return lecteur.suspensions.filter(levee_le__isnull=True, fin__gte=jour).aggregate(fin=Max("fin"))["fin"]


def a_un_retard(lecteur, jour=None) -> bool:
    jour = jour or timezone.localdate()
    echeances = Pret.objects.filter(lecteur=lecteur, date_retour__isnull=True, echeance__lt=jour).values_list("echeance", flat=True)
    return any(calendrier.echeance_effective(e) < jour for e in echeances)


def donnees_perimees(lecteur) -> bool:
    """Un étudiant dont l'inscription n'a pas été relue depuis trop longtemps."""
    if lecteur.categorie != Categorie.ETUDIANT:
        return False
    if lecteur.derniere_synchro is None:
        return True
    return timezone.now() - lecteur.derniere_synchro > timedelta(days=settings.CIRCULATION_FRAICHEUR_JOURS)


def motif_refus(lecteur, *, pour: str) -> str | None:
    """Raison pour laquelle le lecteur ne peut pas `pour` (emprunter, renouveler, réserver), ou None."""
    if pour not in OPERATIONS:
        raise ValueError(f"Opération inconnue : {pour}")
    if not lecteur.is_active:
        return "Compte désactivé."
    if regle_generale(lecteur) is None:
        return "Cette catégorie de lecteur n'emprunte pas."
    if lecteur.categorie == Categorie.ETUDIANT and not lecteur.inscrit_annee_courante:
        return "Inscription à l'année courante requise."
    if donnees_perimees(lecteur):
        return "Reconnectez-vous une fois pour mettre à jour votre inscription."
    fin = suspendu_jusqua(lecteur)
    if fin:
        return f"Suspendu jusqu'au {fin:%d/%m/%Y}."
    if a_un_retard(lecteur):
        return "Rendez d'abord les documents en retard."
    return None
