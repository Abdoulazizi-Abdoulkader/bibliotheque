"""Fabriques de données pour les tests de la circulation."""

from datetime import timedelta

from django.utils import timezone

from apps.catalogue.tests.fabriques import admin_bu, bibliothecaire, exemplaire, notice, site_buc  # noqa: F401
from apps.comptes.models import Categorie, Fournisseur, Lecteur

_compteur = {"n": 0}


def _suivant():
    _compteur["n"] += 1
    return _compteur["n"]


def etudiant(*, inscrit=True, synchro_il_y_a=1, email="etudiant@etu.uddm.edu.ne", sub=None, **champs) -> Lecteur:
    """Étudiant inscrit, connecté hier (données fraîches), avec une adresse."""
    return Lecteur.objects.create(
        fournisseur=Fournisseur.ESCOLARITE,
        sub=sub or f"UDDM9{_suivant():05d}",
        categorie=Categorie.ETUDIANT,
        nom_complet=champs.pop("nom_complet", "Aïcha Issa"),
        email=email,
        inscrit_annee_courante=inscrit,
        derniere_synchro=timezone.now() - timedelta(days=synchro_il_y_a),
        **champs,
    )


def agent(*, categorie=Categorie.ENSEIGNANT, synchro_il_y_a=1, email="agent@uddm.edu.ne", sub=None, **champs) -> Lecteur:
    return Lecteur.objects.create(
        fournisseur=Fournisseur.ENT,
        sub=sub or f"UDDM8{_suivant():05d}",
        categorie=categorie,
        nom_complet=champs.pop("nom_complet", "Moussa Garba"),
        email=email,
        derniere_synchro=timezone.now() - timedelta(days=synchro_il_y_a),
        **champs,
    )


def ouvrage(nombre=1, **champs):
    """Une notice et `nombre` exemplaires disponibles au site BUC ; renvoie (notice, [exemplaires])."""
    n = notice(**champs)
    return n, [exemplaire(n, code_barres=f"EX{_suivant() + 9000000:07d}") for _ in range(nombre)]


def aujourdhui():
    return timezone.localdate()
