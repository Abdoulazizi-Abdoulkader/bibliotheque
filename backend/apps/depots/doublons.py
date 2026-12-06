"""Sujets déjà traités : mémoires et thèses proches d'un texte (titre, sujet proposé).

Sert SysUDDM (`/api/v1/doublons/`), qui décide ; ici on ne fait que mesurer la ressemblance :
coefficient de Dice sur les mots significatifs (normalisés, sans mots vides).
"""

import re
from functools import reduce
from operator import or_

from django.db.models import Case, IntegerField, Q, When
from django.urls import reverse

from apps.catalogue.models import Notice, TypeDocument
from apps.common.texte import normaliser

from .models import MODIFIABLES, Depot

MOTS_VIDES = frozenset("""
les des une dans sur pour par aux avec sans sous entre leur leurs ses son cette ces qui que quoi dont est sont
etre ont plus moins tres selon vers chez lors afin ainsi comme mais car donc
etude etudes cas analyse analyses contribution approche application applications quelques cadre
""".split())
CANDIDATS_MAX = 500


def mots(texte: str) -> set[str]:
    return {m for m in re.findall(r"\w+", normaliser(texte or "")) if len(m) >= 3 and m not in MOTS_VIDES}


def _dice(a: set, b: set) -> float:
    return 2 * len(a & b) / (len(a) + len(b)) if a and b else 0.0


def chercher(texte: str, *, limite: int = 10, seuil: float = 0.3) -> list[dict]:
    requete = mots(texte)
    if not requete:
        return []
    resultats = []
    notices = (
        Notice.objects.filter(type_document__in=(TypeDocument.MEMOIRE, TypeDocument.THESE))
        .filter(reduce(or_, (Q(texte_recherche__contains=m) for m in requete)))
        # Les plus pertinents d'abord : un mot courant (« niger ») ne doit pas remplir la coupe à lui seul.
        .annotate(pertinence=sum(Case(When(texte_recherche__contains=m, then=1), default=0, output_field=IntegerField()) for m in requete))
        .order_by("-pertinence", "pk")
        .prefetch_related("sujets", "auteurs_lies__auteur", "depots")[:CANDIDATS_MAX]
    )
    for n in notices:
        score = _dice(requete, mots(" ".join([n.titre, n.sous_titre, *(s.libelle for s in n.sujets.all())])))
        if score >= seuil:
            depot = next(iter(n.depots.all()), None)
            resultats.append({
                "titre": n.titre, "annee": n.annee, "type_document": n.type_document,
                "entite": depot.entite_libelle if depot else "", "statut": "CATALOGUE",
                "auteurs": [lien.auteur.nom for lien in n.auteurs_lies.all()],
                "score": round(score, 2), "url": reverse("catalogue:notice", args=[n.pk]),
            })
    for d in Depot.objects.filter(statut__in=MODIFIABLES):
        score = _dice(requete, mots(" ".join([d.titre, d.sous_titre, *d.mots_cles])))
        if score >= seuil:
            # Travail en cours : aucun nom d'auteur ni lien, seulement de quoi repérer le doublon.
            resultats.append({
                "titre": d.titre, "annee": d.date_soutenance.year, "type_document": d.type_document,
                "entite": d.entite_libelle, "statut": "EN_COURS", "auteurs": [], "score": round(score, 2), "url": None,
            })
    resultats.sort(key=lambda r: (-r["score"], r["titre"]))
    return resultats[:limite]
