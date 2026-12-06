"""Création et mise à jour des lecteurs à partir de ce que disent les fournisseurs."""

from django.db import transaction
from django.utils import timezone

from apps.common.journal import journaliser
from apps.common.services import ServiceError

from .models import Categorie, Fournisseur, Lecteur


def _texte(valeur) -> str:
    return str(valeur).strip() if valeur is not None else ""


def _champs_escolarite(infos: dict) -> dict:
    uddm = infos.get("uddm") or {}
    entite = uddm.get("entite") or {}
    section = uddm.get("section") or {}
    return {
        "categorie": Categorie.ETUDIANT,
        "entite_code": _texte(entite.get("code")),
        "entite_libelle": _texte(entite.get("nom")),
        "section_code": _texte(section.get("code")),
        "section_libelle": _texte(section.get("nom")),
        "cycle": _texte(uddm.get("cycle")),
        "annee_academique": _texte(uddm.get("annee")),
        "inscrit_annee_courante": uddm.get("inscrit_annee_courante") is True,
    }


def _champs_ent(infos: dict) -> dict:
    entite = infos.get("entite") or {}
    return {
        "categorie": Categorie.ENSEIGNANT if infos.get("est_enseignant") is True else Categorie.PAT,
        "entite_code": _texte(entite.get("code")),
        "entite_libelle": _texte(entite.get("libelle")),
        "section_code": "",
        "section_libelle": "",
        "cycle": "",
        "annee_academique": "",
        "inscrit_annee_courante": False,
    }


_CORRESPONDANCES = {
    Fournisseur.ESCOLARITE: _champs_escolarite,
    Fournisseur.ENT: _champs_ent,
}


def synchroniser_lecteur(fournisseur: str, infos: dict) -> Lecteur:
    """Crée ou met à jour le lecteur décrit par la réponse `userinfo`.

    Un compte fermé chez le fournisseur (`actif` faux) est refusé, et le
    lecteur correspondant, s'il existe, est désactivé.
    """
    correspondance = _CORRESPONDANCES.get(fournisseur)
    if correspondance is None:
        raise ServiceError("Fournisseur d'identité inconnu.", code="fournisseur_inconnu")
    sub = _texte(infos.get("sub"))
    if not sub:
        raise ServiceError("Le service de connexion n'a pas transmis d'identifiant.", code="identite_incomplete")

    if infos.get("actif") is False:
        with transaction.atomic():
            ferme = Lecteur.objects.select_for_update().filter(fournisseur=fournisseur, sub=sub).first()
            if ferme is not None and ferme.is_active:
                ferme.is_active = False
                ferme.save(update_fields=["is_active"])
                journaliser("compte_ferme_par_fournisseur", acteur=ferme, objet=ferme)
        raise ServiceError("Ce compte est fermé. Adressez-vous à votre scolarité ou au service du personnel.", code="compte_ferme")

    champs = {
        **correspondance(infos),
        "nom_complet": _texte(infos.get("name")),
        "email": _texte(infos.get("email")),
        "is_active": True,
        "derniere_synchro": timezone.now(),
    }
    with transaction.atomic():
        lecteur = Lecteur.objects.select_for_update().filter(fournisseur=fournisseur, sub=sub).first()
        creation = lecteur is None
        if creation:
            lecteur = Lecteur(fournisseur=fournisseur, sub=sub)
            lecteur.set_unusable_password()
        for nom, valeur in champs.items():
            setattr(lecteur, nom, valeur)
        lecteur.save()
    journaliser("connexion_sso_creation" if creation else "connexion_sso_maj", acteur=lecteur, objet=lecteur)
    return lecteur
