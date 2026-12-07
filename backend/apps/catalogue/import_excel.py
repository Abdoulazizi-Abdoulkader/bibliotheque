"""Import de notices depuis un classeur Excel : lecture et contrôle, puis écriture tout ou rien.

Première feuille, en-têtes en ligne 1 (ordre libre, casse et accents indifférents).
`lire_classeur` ne lève jamais : tout problème devient une erreur listée, avec
son numéro de ligne Excel. `importer` réserve d'abord tous les codes-barres d'un coup (verrou bref
sur le compteur), puis écrit tout dans une seule transaction ; un import qui échoue perd ces codes
(trou dans la série, sans conséquence).
"""

from dataclasses import asdict, dataclass, field

from django.db import transaction
from django.utils import timezone

from apps.common.services import ServiceError
from apps.common.texte import normaliser

from . import services
from .isbn import isbn_valide, normaliser_isbn
from .models import Auteur, Notice, Site, Sujet, TypeDocument
from .services import prochains_codes

MAX_LIGNES = 2000
COLONNES = (
    "titre", "sous_titre", "auteurs", "editeur", "annee", "isbn", "langue",
    "type", "cote", "sujets", "resume", "exemplaires", "site",
)
_PAR_ENTETE = {normaliser(c): c for c in COLONNES}
_TYPES = {normaliser(v): v for v in TypeDocument.values} | {normaliser(l): v for v, l in TypeDocument.choices}
SITE_DEFAUT = "BUC"


@dataclass
class Ligne:
    numero: int
    donnees: dict
    auteurs: list[str]
    sujets: list[str]
    exemplaires: int
    site_code: str
    notice_existante_id: int | None = None


@dataclass
class Analyse:
    lignes: list[Ligne] = field(default_factory=list)
    erreurs: list[str] = field(default_factory=list)
    avertissements: list[str] = field(default_factory=list)

    def en_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def depuis_dict(cls, d: dict) -> "Analyse":
        return cls([Ligne(**l) for l in d["lignes"]], list(d["erreurs"]), list(d["avertissements"]))


def _texte(valeur) -> str:
    if valeur is None:
        return ""
    if isinstance(valeur, float) and valeur.is_integer():
        valeur = int(valeur)
    return str(valeur).strip()


def _entier(valeur) -> int | None:
    texte = _texte(valeur)
    return int(texte) if texte.lstrip("-").isdigit() else None


def _liste(valeur) -> list[str]:
    return [morceau.strip() for morceau in _texte(valeur).split(";") if morceau.strip()]


_LONGUEURS = (("titre", "titre"), ("sous_titre", "sous-titre"), ("editeur", "éditeur"), ("langue", "langue"), ("cote", "cote"))


def _trop_longs(titre, val, auteurs, sujets) -> list[str]:
    erreurs = []
    valeurs = {"titre": titre} | {c: _texte(val(c)) for c, _ in _LONGUEURS if c != "titre"}
    for champ, libelle in _LONGUEURS:
        maximum = services.longueur_max(Notice, champ)
        if len(valeurs[champ]) > maximum:
            erreurs.append(f"{libelle} trop long ({len(valeurs[champ])} > {maximum})")
    for liste, modele, champ, libelle in ((auteurs, Auteur, "nom", "auteur"), (sujets, Sujet, "libelle", "sujet")):
        maximum = services.longueur_max(modele, champ)
        for element in liste:
            if len(element) > maximum:
                erreurs.append(f"{libelle} trop long ({len(element)} > {maximum})")
    return erreurs


def lire_classeur(fichier) -> Analyse:
    analyse = Analyse()
    try:
        from openpyxl import load_workbook

        feuille = load_workbook(fichier, read_only=True, data_only=True).worksheets[0]
        rangees = list(feuille.iter_rows(values_only=True))
    except Exception:  # noqa: BLE001 — tout fichier illisible devient une erreur affichée
        analyse.erreurs.append("Fichier illisible : envoyez un classeur Excel (.xlsx).")
        return analyse
    if not rangees:
        analyse.erreurs.append("Le classeur est vide.")
        return analyse

    index = {}
    for position, entete in enumerate(rangees[0]):
        nom = _PAR_ENTETE.get(normaliser(_texte(entete)))
        if nom:
            index[nom] = position
        elif _texte(entete):
            analyse.avertissements.append(f"Colonne « {_texte(entete)} » inconnue : ignorée.")
    if "titre" not in index:
        analyse.erreurs.append("Colonne « titre » introuvable en ligne 1.")
        return analyse

    remplies = [(n, r) for n, r in enumerate(rangees[1:], start=2) if any(_texte(v) for v in r)]
    if len(remplies) > MAX_LIGNES:
        analyse.erreurs.append(f"{len(remplies)} lignes : {MAX_LIGNES} au plus par fichier. Découpez-le.")
        return analyse

    sites = {s.code: s for s in Site.objects.filter(actif=True)}
    isbn_vus: dict[str, int] = {}
    annee_max = timezone.now().year + 1
    for numero, rangee in remplies:
        def val(nom):
            position = index.get(nom)
            return rangee[position] if position is not None and position < len(rangee) else None

        erreurs = []
        titre = _texte(val("titre"))
        if not titre:
            erreurs.append("titre manquant")

        annee = None
        if _texte(val("annee")):
            annee = _entier(val("annee"))
            if annee is None or not (services.ANNEE_MIN <= annee <= annee_max):
                erreurs.append(f"année « {_texte(val('annee'))} » invalide")

        isbn = normaliser_isbn(_texte(val("isbn")))
        existante = None
        if isbn:
            if not isbn_valide(isbn):
                erreurs.append(f"ISBN « {_texte(val('isbn'))} » invalide")
            elif isbn in isbn_vus:
                erreurs.append(f"ISBN déjà présent ligne {isbn_vus[isbn]}")
            else:
                isbn_vus[isbn] = numero
                existante = Notice.objects.filter(isbn=isbn).first()

        type_document = TypeDocument.LIVRE
        if _texte(val("type")):
            type_document = _TYPES.get(normaliser(_texte(val("type"))))
            if type_document is None:
                erreurs.append(f"type « {_texte(val('type'))} » inconnu")

        exemplaires = 1
        if _texte(val("exemplaires")):
            exemplaires = _entier(val("exemplaires"))
            if exemplaires is None or not (0 <= exemplaires <= services.NOMBRE_MAX_EXEMPLAIRES):
                erreurs.append(f"nombre d'exemplaires « {_texte(val('exemplaires'))} » invalide (0 à {services.NOMBRE_MAX_EXEMPLAIRES})")

        site_code = _texte(val("site")).upper() or SITE_DEFAUT
        if site_code not in sites:
            erreurs.append(f"site « {site_code} » inconnu ou fermé")

        auteurs, sujets = _liste(val("auteurs")), _liste(val("sujets"))
        erreurs += _trop_longs(titre, val, auteurs, sujets)

        if erreurs:
            analyse.erreurs.extend(f"Ligne {numero} : {e}." for e in erreurs)
            continue
        if existante:
            analyse.avertissements.append(
                f"Ligne {numero} : ISBN déjà au catalogue, exemplaires ajoutés à « {existante.titre} »."
            )
        analyse.lignes.append(
            Ligne(
                numero=numero,
                donnees={
                    "titre": titre,
                    "sous_titre": _texte(val("sous_titre")),
                    "editeur": _texte(val("editeur")),
                    "annee": annee,
                    "isbn": isbn,
                    "langue": _texte(val("langue")) or "Français",
                    "type_document": type_document,
                    "cote": _texte(val("cote")),
                    "resume": _texte(val("resume")),
                },
                auteurs=auteurs,
                sujets=sujets,
                exemplaires=exemplaires,
                site_code=site_code,
                notice_existante_id=existante.pk if existante else None,
            )
        )
    return analyse


def importer(analyse: Analyse, *, par) -> dict:
    if analyse.erreurs:
        raise ServiceError("Le fichier contient des erreurs : rien n'a été importé.", code="analyse_en_erreur")
    services.exiger_droit(par)
    total = sum(ligne.exemplaires for ligne in analyse.lignes)
    codes = iter(prochains_codes(total) if total else [])
    with transaction.atomic():
        return _ecrire(analyse, codes, par)


def _ecrire(analyse: Analyse, codes, par) -> dict:
    notices, exemplaires = 0, []
    for ligne in analyse.lignes:
        if ligne.notice_existante_id:
            notice = Notice.objects.get(pk=ligne.notice_existante_id)
        else:
            notice = services.creer_notice(ligne.donnees, auteurs=ligne.auteurs, sujets=ligne.sujets, par=par)
            notices += 1
        if ligne.exemplaires:
            site = Site.objects.filter(code=ligne.site_code).first()
            if site is None:
                raise ServiceError(f"Ligne {ligne.numero} : site « {ligne.site_code} » introuvable.", code="site_inconnu")
            try:
                exemplaires += services.ajouter_exemplaires(
                    notice, ligne.exemplaires, site=site, par=par, codes=[next(codes) for _ in range(ligne.exemplaires)]
                )
            except ServiceError as e:
                raise ServiceError(f"Ligne {ligne.numero} : {e.message}", code=e.code) from e
    return {
        "notices": notices,
        "exemplaires": len(exemplaires),
        "premier_code": exemplaires[0].code_barres if exemplaires else None,
        "dernier_code": exemplaires[-1].code_barres if exemplaires else None,
        "ids_exemplaires": [e.pk for e in exemplaires],
    }
