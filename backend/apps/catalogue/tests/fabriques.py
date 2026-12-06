"""Fabriques de données pour les tests du catalogue."""

from apps.comptes.models import Categorie, Fournisseur, Habilitation, Lecteur
from apps.catalogue.models import Exemplaire, Notice, Site

_compteur = {"n": 0}


def _suivant():
    _compteur["n"] += 1
    return _compteur["n"]


def site_buc() -> Site:
    return Site.objects.get(code="BUC")


def notice(**champs) -> Notice:
    valeurs = {"titre": f"Ouvrage {_suivant()}"}
    valeurs.update(champs)
    n = Notice.objects.create(**valeurs)
    n.recalculer_texte_recherche()
    return n


def exemplaire(notice, **champs) -> Exemplaire:
    valeurs = {"code_barres": f"TEST{_suivant():06d}", "site": site_buc()}
    valeurs.update(champs)
    return Exemplaire.objects.create(notice=notice, **valeurs)


def lecteur(categorie=Categorie.PAT, fournisseur=Fournisseur.ENT) -> Lecteur:
    return Lecteur.objects.create(fournisseur=fournisseur, sub=f"M{_suivant()}", categorie=categorie, nom_complet="Agent Test")


def bibliothecaire() -> Lecteur:
    l = lecteur()
    Habilitation.objects.create(lecteur=l, module="bibliothecaire")
    return l


def admin_bu() -> Lecteur:
    l = lecteur(categorie=Categorie.TECHNIQUE, fournisseur=Fournisseur.LOCAL)
    Habilitation.objects.create(lecteur=l, module="admin_bu")
    return l


def etudiant() -> Lecteur:
    return lecteur(categorie=Categorie.ETUDIANT, fournisseur=Fournisseur.ESCOLARITE)
