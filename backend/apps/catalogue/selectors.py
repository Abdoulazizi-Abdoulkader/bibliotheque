"""Qui lit quoi : LA règle de lecture des documents numériques.

`peut_lire` décide pour la notice, la liseuse, le fichier, le téléchargement et (lot 6) l'API.
Aucune vue ne la réécrit.
"""

from django.utils import timezone

from apps.comptes.habilitations import a_habilitation
from apps.comptes.models import Categorie

from .models import RessourceNumerique, Visibilite

PERSONNEL_BU = ("bibliothecaire", "admin_bu")
_LIBELLES_CATEGORIES = dict(Categorie.choices)


def _connecte(lecteur) -> bool:
    return bool(getattr(lecteur, "is_authenticated", False)) and lecteur.is_active


def est_personnel_bu(lecteur) -> bool:
    return a_habilitation(lecteur, *PERSONNEL_BU)


def est_membre_en_regle(lecteur) -> bool:
    """Communauté UDDM en règle : personnel actif, étudiant inscrit à l'année courante."""
    if not _connecte(lecteur):
        return False
    if lecteur.categorie in (Categorie.ENSEIGNANT, Categorie.PAT):
        return True
    return lecteur.categorie == Categorie.ETUDIANT and lecteur.inscrit_annee_courante


def sous_embargo(ressource: RessourceNumerique) -> bool:
    return bool(ressource.embargo_jusqua) and timezone.localdate() < ressource.embargo_jusqua


def peut_lire(lecteur, ressource: RessourceNumerique) -> bool:
    if est_personnel_bu(lecteur):
        return True  # le personnel contrôle ce qu'il publie, retiré compris
    if ressource.retiree or sous_embargo(ressource):
        return False
    if ressource.visibilite == Visibilite.PUBLIC:
        return True
    if not est_membre_en_regle(lecteur):
        return False
    if ressource.visibilite == Visibilite.COMMUNAUTE:
        return True
    return ressource.visibilite == Visibilite.RESTREINT and lecteur.categorie in ressource.categories


def raison_refus(lecteur, ressource: RessourceNumerique) -> str | None:
    """Texte affiché sous un document refusé ; None s'il est lisible."""
    if peut_lire(lecteur, ressource):
        return None
    if ressource.retiree:
        return "Document retiré."
    if sous_embargo(ressource):
        return f"Sous embargo jusqu'au {ressource.embargo_jusqua:%d/%m/%Y}."
    if not _connecte(lecteur):
        return "Connectez-vous pour consulter ce document."
    if not est_membre_en_regle(lecteur):
        return "Réservé aux membres de l'UDDM inscrits cette année."
    libelles = ", ".join(_LIBELLES_CATEGORIES.get(c, c) for c in ressource.categories)
    return f"Réservé aux : {libelles}."


def ressources_listees(notice, lecteur) -> list[dict]:
    """Documents de la notice à afficher (les retirés au personnel seulement), lisibles ou non."""
    ressources = notice.ressources.all()
    if not est_personnel_bu(lecteur):
        ressources = ressources.filter(retiree=False)
    return [
        {"ressource": r, "lisible": peut_lire(lecteur, r), "raison": raison_refus(lecteur, r)}
        for r in ressources
    ]
