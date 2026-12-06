"""Services de la circulation : seule porte d'écriture des prêts, retours,
réservations, suspensions et règles. Chaque violation lève `ServiceError`."""

from django.db import transaction

from apps.catalogue.models import TypeDocument
from apps.catalogue.services import exiger_droit
from apps.common.journal import journaliser
from apps.common.services import ServiceError
from apps.comptes.habilitations import a_habilitation

from .models import CATEGORIES_EMPRUNTEUSES, RegleCirculation

BORNES = {"max_prets": (1, 50), "duree_jours": (1, 365), "renouvellements": (0, 10)}
LIBELLES_BORNES = {"max_prets": "Le nombre de prêts", "duree_jours": "La durée", "renouvellements": "Le nombre de renouvellements"}


def exiger_admin_bu(par) -> None:
    if not a_habilitation(par, "admin_bu"):
        raise ServiceError("Réservé à l'administration de la bibliothèque.", code="interdit")


# ─── Règles ─────────────────────────────────────────────────────────────────

def enregistrer_regle(categorie: str, type_document: str, *, max_prets: int, duree_jours: int, renouvellements: int, par) -> RegleCirculation:
    """Crée ou modifie la règle (catégorie, type) ; `type_document` vide = règle générale."""
    exiger_admin_bu(par)
    if categorie not in CATEGORIES_EMPRUNTEUSES:
        raise ServiceError("Catégorie de lecteur inconnue.", code="categorie_inconnue")
    if type_document and type_document not in TypeDocument.values:
        raise ServiceError("Type de document inconnu.", code="type_inconnu")
    valeurs = {"max_prets": max_prets, "duree_jours": duree_jours, "renouvellements": renouvellements}
    for champ, valeur in valeurs.items():
        bas, haut = BORNES[champ]
        if not isinstance(valeur, int) or not bas <= valeur <= haut:
            raise ServiceError(f"{LIBELLES_BORNES[champ]} doit être compris entre {bas} et {haut}.", code="valeur_hors_bornes")
    with transaction.atomic():
        regle, _ = RegleCirculation.objects.update_or_create(categorie=categorie, type_document=type_document, defaults=valeurs)
    journaliser("regle_circulation", acteur=par, objet=regle, details=f"{regle} : {max_prets} / {duree_jours} j / {renouvellements}")
    return regle


def supprimer_regle(regle: RegleCirculation, *, par) -> None:
    exiger_admin_bu(par)
    if not regle.type_document:
        raise ServiceError("Une règle générale ne se supprime pas : modifiez-la.", code="regle_generale")
    journaliser("regle_circulation_supprimee", acteur=par, objet=regle, details=str(regle))
    regle.delete()
