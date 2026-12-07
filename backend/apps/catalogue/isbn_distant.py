"""Pré-remplissage d'une notice par ISBN : la BnF d'abord, Open Library ensuite.

Seul l'ISBN quitte le serveur : ni cookie, ni identité du lecteur. `chercher` ne lève jamais ; une source en
panne, lente ou qui répond de travers vaut « rien trouvé ». Résultat gardé 24 h en cache, « rien » compris.
"""

import logging
import re
import xml.etree.ElementTree as ET

import requests
from django.conf import settings
from django.core.cache import cache

from .isbn import isbn_valide, normaliser_isbn

journal = logging.getLogger(__name__)

URL_BNF = "https://catalogue.bnf.fr/api/SRU"
URL_OPEN_LIBRARY = "https://openlibrary.org/api/books"
MXC = "{info:lc/xmlns/marcxchange-v2}"
LANGUES = {"fre": "Français", "eng": "Anglais", "ara": "Arabe"}
CACHE_DUREE = 24 * 3600
RIEN = "rien"  # le cache ne distingue pas None d'une clé absente
PANNE = object()  # source injoignable ou réponse illisible : « rien » n'est alors pas gardé en cache
SUJETS_MAX = 10
ANNEE = re.compile(r"(1[5-9]\d\d|20\d\d)")


def vers_isbn13(isbn: str) -> str:
    isbn = normaliser_isbn(isbn)
    if len(isbn) != 10:
        return isbn
    corps = "978" + isbn[:9]
    somme = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(corps))
    return corps + str((10 - somme % 10) % 10)


def chercher(isbn: str) -> dict | None:
    try:
        isbn = normaliser_isbn(isbn)
        if not isbn_valide(isbn):
            return None
        isbn = vers_isbn13(isbn)
        cle = f"isbn:{isbn}"
        garde = cache.get(cle)
        if garde is not None:
            return None if garde == RIEN else garde
        resultat, panne = None, False
        with requests.Session() as session:
            session.trust_env = False  # pas d'identifiants .netrc ni de mandataire implicite
            for source in (_bnf, _open_library):
                reponse = source(session, isbn)
                if reponse is PANNE:
                    panne = True
                elif reponse:
                    resultat = reponse
                    break
        if resultat or not panne:
            cache.set(cle, resultat or RIEN, CACHE_DUREE)
        return resultat
    except Exception:  # noqa: BLE001 — une source étrangère ne doit jamais casser le formulaire
        journal.warning("Recherche ISBN impossible", exc_info=True)
        return None


def _delai() -> float:
    return getattr(settings, "ISBN_SOURCES_DELAI", 8)


def _bnf(session, isbn: str) -> dict | None:
    try:
        r = session.get(
            URL_BNF,
            params={
                "version": "1.2", "operation": "searchRetrieve", "query": f'bib.isbn adj "{isbn}"',
                "recordSchema": "unimarcxchange", "maximumRecords": "1",
            },
            timeout=_delai(),
        )
        r.raise_for_status()
        racine = ET.fromstring(r.content)
    except (requests.RequestException, ET.ParseError, ValueError):
        return PANNE
    notice = racine.find(f".//{MXC}record")
    if notice is None:
        return None

    def sous_champs(tag, code):
        return [
            (s.text or "").strip()
            for d in notice.findall(f"{MXC}datafield[@tag='{tag}']")
            for s in d.findall(f"{MXC}subfield[@code='{code}']")
            if (s.text or "").strip()
        ]

    def premier(*paires):
        for tag, code in paires:
            valeurs = sous_champs(tag, code)
            if valeurs:
                return valeurs[0]
        return ""

    titre = premier(("200", "a"))
    if not titre:
        return None
    auteurs = []
    for d in notice.findall(f"{MXC}datafield"):
        if d.get("tag") in ("700", "701"):
            nom = (d.findtext(f"{MXC}subfield[@code='a']") or "").strip()
            prenom = (d.findtext(f"{MXC}subfield[@code='b']") or "").strip()
            if nom:
                auteurs.append(f"{nom}, {prenom}" if prenom else nom)
    langue = premier(("101", "a"))
    return {
        "titre": titre,
        "sous_titre": premier(("200", "e")),
        "auteurs": auteurs,
        "editeur": premier(("210", "c"), ("214", "c")),
        "annee": _annee(premier(("210", "d"), ("214", "d"))),
        "langue": LANGUES.get(langue, langue),
        "sujets": sous_champs("606", "a")[:SUJETS_MAX],
        "resume": premier(("330", "a")),
        "source": "BnF",
    }


def _open_library(session, isbn: str) -> dict | None:
    try:
        r = session.get(
            URL_OPEN_LIBRARY,
            params={"bibkeys": f"ISBN:{isbn}", "format": "json", "jscmd": "data"},
            timeout=_delai(),
        )
        r.raise_for_status()
        donnees = r.json()
    except (requests.RequestException, ValueError):
        return PANNE
    livre = donnees.get(f"ISBN:{isbn}") if isinstance(donnees, dict) else None
    if not isinstance(livre, dict) or not str(livre.get("title") or "").strip():
        return None

    def noms(cle):
        valeurs = livre.get(cle)
        if not isinstance(valeurs, list):
            return []
        return [str(v["name"]).strip() for v in valeurs if isinstance(v, dict) and str(v.get("name") or "").strip()]

    editeurs = noms("publishers")
    return {
        "titre": str(livre["title"]).strip(),
        "sous_titre": str(livre.get("subtitle") or "").strip(),
        "auteurs": [_nom_prenom(n) for n in noms("authors")],
        "editeur": editeurs[0] if editeurs else "",
        "annee": _annee(str(livre.get("publish_date") or "")),
        "langue": "",
        "sujets": noms("subjects")[:SUJETS_MAX],
        "resume": "",
        "source": "Open Library",
    }


def _nom_prenom(nom: str) -> str:
    """« Roald Dahl » → « Dahl, Roald » ; un nom d'un seul mot reste tel quel."""
    mots = nom.split()
    if len(mots) < 2 or "," in nom:
        return nom
    return f"{mots[-1]}, {' '.join(mots[:-1])}"


def _annee(texte: str) -> int | None:
    m = ANNEE.search(texte or "")
    return int(m.group(1)) if m else None
