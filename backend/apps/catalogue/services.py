"""Écritures du catalogue. Seul point d'entrée pour créer ou modifier notices et exemplaires.

Chaque service exige l'habilitation `bibliothecaire` ou `admin_bu`, journalise,
et tient `Notice.texte_recherche` à jour.
"""

from django.db import transaction
from django.utils import timezone

from apps.common.journal import journaliser
from apps.common.services import ServiceError
from apps.common.texte import normaliser
from apps.comptes.habilitations import a_habilitation

from .isbn import isbn_valide, normaliser_isbn
from .models import Auteur, Compteur, Exemplaire, Notice, NoticeAuteur, Site, StatutExemplaire, Sujet

ANNEE_MIN = 1450
NOMBRE_MAX_EXEMPLAIRES = 200
PREFIXE_CODE = "EX"
STATUTS_GESTION = (
    StatutExemplaire.DISPONIBLE,
    StatutExemplaire.EN_REPARATION,
    StatutExemplaire.PERDU,
    StatutExemplaire.RETIRE,
)
STATUTS_CIRCULATION = (StatutExemplaire.PRETE, StatutExemplaire.RESERVE)
CHAMPS_NOTICE = ("titre", "sous_titre", "editeur", "annee", "isbn", "langue", "type_document", "cote", "resume", "couverture")


def exiger_droit(par) -> None:
    if not a_habilitation(par, "bibliothecaire", "admin_bu"):
        raise ServiceError("Réservé au personnel de la bibliothèque.", code="interdit")


LIBELLES = {"titre": "Le titre", "sous_titre": "Le sous-titre", "editeur": "L'éditeur", "langue": "La langue", "cote": "La cote"}


def longueur_max(modele, champ: str) -> int:
    return modele._meta.get_field(champ).max_length


def controler_longueur(texte: str, maximum: int, quoi: str) -> None:
    """Refuse avant la base : MariaDB en mode strict lèverait une DataError (une 500)."""
    if len(texte) > maximum:
        raise ServiceError(f"{quoi} dépasse {maximum} caractères ({len(texte)}).", code="champ_trop_long")


def _valider(donnees: dict) -> dict:
    propres = {k: v for k, v in donnees.items() if k in CHAMPS_NOTICE}
    for champ in ("titre", "sous_titre", "editeur", "langue", "cote", "resume"):
        if champ in propres and isinstance(propres[champ], str):
            propres[champ] = propres[champ].strip()
            if champ in LIBELLES:
                controler_longueur(propres[champ], longueur_max(Notice, champ), LIBELLES[champ])
    if not propres.get("titre"):
        raise ServiceError("Le titre est obligatoire.", code="titre_requis")
    isbn = normaliser_isbn(propres.get("isbn") or "")
    if isbn and not isbn_valide(isbn):
        raise ServiceError(f"ISBN invalide : « {propres.get('isbn')} ».", code="isbn_invalide")
    propres["isbn"] = isbn
    annee = propres.get("annee")
    if annee not in (None, ""):
        if not (ANNEE_MIN <= int(annee) <= timezone.now().year + 1):
            raise ServiceError(f"Année invalide : {annee}.", code="annee_invalide")
    else:
        propres["annee"] = None
    return propres


def _uniques(entrees) -> list[str]:
    vus, resultat = set(), []
    for entree in entrees:
        texte = (entree or "").strip()
        cle = normaliser(texte)
        if cle and cle not in vus:
            vus.add(cle)
            resultat.append(texte)
    return resultat


def controler_auteurs_et_sujets(auteurs, sujets) -> None:
    for nom in auteurs:
        controler_longueur(nom.strip(), longueur_max(Auteur, "nom"), f"L'auteur « {nom.strip()[:30]}… »")
    for libelle in sujets:
        controler_longueur(libelle.strip(), longueur_max(Sujet, "libelle"), f"Le sujet « {libelle.strip()[:30]}… »")


def _lier(notice: Notice, auteurs, sujets) -> None:
    controler_auteurs_et_sujets(auteurs, sujets)
    notice.auteurs_lies.all().delete()
    for rang, nom in enumerate(_uniques(auteurs), start=1):
        auteur = Auteur.objects.filter(nom_normalise=normaliser(nom)).first() or Auteur.objects.create(nom=nom)
        NoticeAuteur.objects.create(notice=notice, auteur=auteur, rang=rang)
    liste = []
    for libelle in _uniques(sujets):
        liste.append(Sujet.objects.filter(libelle_normalise=normaliser(libelle)).first() or Sujet.objects.create(libelle=libelle))
    notice.sujets.set(liste)
    notice.recalculer_texte_recherche()


@transaction.atomic
def creer_notice(donnees: dict, *, auteurs: list[str], sujets: list[str], par) -> Notice:
    exiger_droit(par)
    notice = Notice.objects.create(**_valider(donnees))
    _lier(notice, auteurs, sujets)
    journaliser("notice_creee", acteur=par, objet=notice, details=notice.titre)
    return notice


@transaction.atomic
def modifier_notice(notice: Notice, donnees: dict, *, auteurs: list[str], sujets: list[str], par) -> Notice:
    exiger_droit(par)
    for champ, valeur in _valider(donnees).items():
        setattr(notice, champ, valeur)
    notice.save()
    _lier(notice, auteurs, sujets)
    journaliser("notice_modifiee", acteur=par, objet=notice, details=notice.titre)
    return notice


def prochains_codes(nombre: int) -> list[str]:
    """Codes-barres suivants, sous verrou : deux saisies simultanées ne partagent aucun code."""
    with transaction.atomic():
        Compteur.objects.get_or_create(nom="exemplaire")
        compteur = Compteur.objects.select_for_update().get(nom="exemplaire")
        debut = compteur.valeur + 1
        compteur.valeur += nombre
        compteur.save(update_fields=["valeur"])
    return [f"{PREFIXE_CODE}{n:07d}" for n in range(debut, debut + nombre)]


@transaction.atomic
def ajouter_exemplaires(notice: Notice, nombre: int, *, site, cote: str = "", par, codes: list[str] | None = None) -> list[Exemplaire]:
    """`codes` : codes déjà réservés par `prochains_codes` (import), pour ne pas tenir le verrou du compteur
    pendant toute une transaction longue. Sans eux, les codes sont réservés ici."""
    exiger_droit(par)
    if not (1 <= nombre <= NOMBRE_MAX_EXEMPLAIRES):
        raise ServiceError(f"Nombre d'exemplaires invalide (1 à {NOMBRE_MAX_EXEMPLAIRES}).", code="nombre_invalide")
    if not site.actif:
        raise ServiceError(f"Le site « {site} » est fermé.", code="site_inactif")
    cote = (cote or "").strip()
    controler_longueur(cote, longueur_max(Exemplaire, "cote"), "La cote")
    if codes is not None and len(codes) != nombre:
        raise ValueError("Autant de codes que d'exemplaires.")
    exemplaires = [
        Exemplaire.objects.create(notice=notice, code_barres=code, site=site, cote=cote)
        for code in (codes if codes is not None else prochains_codes(nombre))
    ]
    journaliser(
        "exemplaires_ajoutes",
        acteur=par,
        objet=notice,
        details=f"{nombre} exemplaire(s) : {exemplaires[0].code_barres} à {exemplaires[-1].code_barres} ({site.code})",
    )
    return exemplaires


@transaction.atomic
def changer_statut(exemplaire: Exemplaire, statut: str, *, par, motif: str = "") -> Exemplaire:
    exiger_droit(par)
    if statut in STATUTS_CIRCULATION:
        raise ServiceError("Prêts et réservations se gèrent au guichet.", code="statut_reserve_a_la_circulation")
    if statut not in STATUTS_GESTION:
        raise ServiceError("Statut inconnu.", code="statut_inconnu")
    exemplaire = Exemplaire.objects.select_for_update().get(pk=exemplaire.pk)
    if exemplaire.statut in STATUTS_CIRCULATION:
        raise ServiceError(
            f"L'exemplaire {exemplaire.code_barres} est {exemplaire.get_statut_display().lower()} : réglez d'abord le prêt ou la réservation.",
            code="exemplaire_en_circulation",
        )
    ancien = exemplaire.statut
    exemplaire.statut = statut
    exemplaire.save(update_fields=["statut"])
    journaliser(
        "statut_exemplaire",
        acteur=par,
        objet=exemplaire,
        details=f"{exemplaire.code_barres} : {ancien} → {statut}" + (f" — {motif.strip()}" if motif.strip() else ""),
    )
    return exemplaire


def _exiger_admin(par) -> None:
    if not a_habilitation(par, "admin_bu"):
        raise ServiceError("Réservé à l'administration de la bibliothèque.", code="interdit")


def creer_site(code: str, libelle: str, *, par) -> Site:
    _exiger_admin(par)
    code, libelle = (code or "").strip().upper(), (libelle or "").strip()
    if not code or not libelle:
        raise ServiceError("Le code et le libellé sont obligatoires.", code="site_incomplet")
    if Site.objects.filter(code=code).exists():
        raise ServiceError(f"Un site de code « {code} » existe déjà.", code="code_existant")
    site = Site.objects.create(code=code, libelle=libelle)
    journaliser("site_cree", acteur=par, objet=site, details=f"{code} — {libelle}")
    return site


def basculer_site(site: Site, *, par) -> Site:
    """Ouvre un site fermé, ferme un site ouvert. Fermé, il ne reçoit plus d'exemplaires."""
    _exiger_admin(par)
    site.actif = not site.actif
    site.save(update_fields=["actif"])
    journaliser("site_ouvert" if site.actif else "site_ferme", acteur=par, objet=site, details=site.code)
    return site
