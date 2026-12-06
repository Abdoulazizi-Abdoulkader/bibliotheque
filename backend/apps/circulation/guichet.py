"""Lecture des codes scannés au guichet.

La douchette se comporte comme un clavier : elle « tape » le code puis Entrée.
Deux codes circulent : la carte du lecteur (matricule `UDDM…`) et l'étiquette
de l'exemplaire (`EX` + 7 chiffres). Un code scanné dans le mauvais champ est
reconnu et signalé, sans rien écrire.
"""

import re

from django.contrib.auth import get_user_model
from django.db.models import Q

from apps.catalogue.models import Exemplaire
from apps.common.services import ServiceError
from apps.comptes.models import Fournisseur

CODE_EXEMPLAIRE = re.compile(r"^EX\d{7}$")
MAX_RESULTATS = 10


def normaliser_code(texte: str) -> str:
    return re.sub(r"\s+", "", texte or "").upper()


def identifier_lecteur(texte: str) -> list:
    """Lecteurs dont le matricule (`sub`) est exactement le code ; sinon recherche par nom."""
    code = normaliser_code(texte)
    if CODE_EXEMPLAIRE.match(code):
        raise ServiceError("C'est un code d'exemplaire : scannez la carte du lecteur.", code="code_exemplaire")
    Lecteur = get_user_model()
    lecteurs = list(
        Lecteur.objects.filter(fournisseur__in=[Fournisseur.ESCOLARITE, Fournisseur.ENT], sub__iexact=code).order_by("fournisseur")
    )
    if lecteurs or not code:
        return lecteurs
    termes = (texte or "").split()
    if len(" ".join(termes)) < 3:
        return []
    filtre = Q()
    for terme in termes:
        filtre &= Q(nom_complet__icontains=terme)
    return list(Lecteur.objects.filter(filtre).exclude(fournisseur=Fournisseur.LOCAL).order_by("nom_complet")[:MAX_RESULTATS])


def identifier_exemplaire(texte: str) -> Exemplaire:
    code = normaliser_code(texte)
    if code.startswith("UDDM"):
        raise ServiceError("C'est une carte de lecteur : scannez l'étiquette de l'exemplaire.", code="code_lecteur")
    exemplaire = Exemplaire.objects.select_related("notice", "site").filter(code_barres=code).first() if code else None
    if exemplaire is None:
        raise ServiceError(f"Exemplaire « {code} » inconnu." if code else "Scannez l'étiquette de l'exemplaire.", code="exemplaire_inconnu")
    return exemplaire
