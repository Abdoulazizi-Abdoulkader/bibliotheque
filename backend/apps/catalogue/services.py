"""Écritures du catalogue. Seul point d'entrée pour créer ou modifier notices et exemplaires.

Chaque service exige l'habilitation `bibliothecaire` ou `admin_bu`, journalise,
et tient `Notice.texte_recherche` à jour.
"""

import logging

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.common.journal import journaliser
from apps.common.services import ServiceError
from apps.common.texte import normaliser
from apps.comptes.habilitations import a_habilitation
from apps.comptes.models import Categorie

from .isbn import isbn_valide, normaliser_isbn
from .models import (
    Auteur,
    Compteur,
    ConsultationJournaliere,
    Exemplaire,
    ModeAcces,
    NatureRessource,
    Notice,
    NoticeAuteur,
    RessourceNumerique,
    Site,
    StatutExemplaire,
    Sujet,
    Visibilite,
)
from .signaux import exemplaires_en_rayon
from .stockage import nom_de_stockage, valider_fichier

logger_consultations = logging.getLogger("bibliotheque.consultations")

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
    exemplaires_en_rayon.send(sender=Exemplaire, exemplaires=exemplaires)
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
    if statut == StatutExemplaire.DISPONIBLE and ancien != statut:
        exemplaires_en_rayon.send(sender=Exemplaire, exemplaires=[exemplaire])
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
    with transaction.atomic():
        site.actif = not site.actif
        site.save(update_fields=["actif"])
        if site.actif:
            exemplaires_en_rayon.send(sender=Exemplaire, exemplaires=list(site.exemplaires.filter(statut=StatutExemplaire.DISPONIBLE)))
    journaliser("site_ouvert" if site.actif else "site_ferme", acteur=par, objet=site, details=site.code)
    return site


# --- Documents numériques -------------------------------------------------------------------


def _valider_acces(*, libelle: str, visibilite: str, mode: str, categories) -> tuple[str, list[str]]:
    libelle = (libelle or "").strip() or "Texte intégral"
    controler_longueur(libelle, longueur_max(RessourceNumerique, "libelle"), "Le libellé")
    if visibilite not in Visibilite.values:
        raise ServiceError("Visibilité inconnue.", code="visibilite_inconnue")
    if mode not in ModeAcces.values:
        raise ServiceError("Mode d'accès inconnu.", code="mode_inconnu")
    if visibilite != Visibilite.RESTREINT:
        return libelle, []
    categories = list(dict.fromkeys(categories or ()))
    if not categories:
        raise ServiceError("Cochez au moins une catégorie de lecteurs.", code="categories_requises")
    if any(c not in Categorie.values for c in categories):
        raise ServiceError("Catégorie de lecteurs inconnue.", code="categorie_inconnue")
    return libelle, categories


ORDRE_VISIBILITE = (Visibilite.RESTREINT, Visibilite.COMMUNAUTE, Visibilite.PUBLIC)


def controler_consentement_du_depot(notice: Notice, visibilite: str, mode: str) -> None:
    """Un mémoire ou une thèse déposé ne se diffuse jamais au-delà de ce que son auteur a accepté.

    Le dépôt validé fixe le plafond : « notice seule » interdit tout document en ligne ; sinon la
    visibilité ne dépasse pas la diffusion choisie, et « tous droits réservés » impose la lecture seule.
    """
    from apps.depots.models import Diffusion, Licence, StatutDepot

    depot = notice.depots.filter(statut=StatutDepot.VALIDE).first()
    if depot is None:
        return
    refus = ServiceError(
        "Ce travail a été déposé par son auteur avec une diffusion plus restreinte : elle ne peut pas être élargie.",
        code="diffusion_elargie",
    )
    if depot.diffusion == Diffusion.SIGNALEMENT:
        raise refus
    if ORDRE_VISIBILITE.index(visibilite) > ORDRE_VISIBILITE.index(depot.diffusion):
        raise refus
    if depot.licence == Licence.TOUS_DROITS and mode != ModeAcces.LECTURE_SEULE:
        raise refus


def ajouter_ressource(
    notice: Notice, *, libelle: str, visibilite: str, mode: str, categories=(), fichier=None, url: str = "", par,
    embargo_jusqua=None,
) -> RessourceNumerique:
    """Rattache un fichier (PDF, EPUB) ou un lien `https://` à la notice. Tout est contrôlé avant d'écrire."""
    exiger_droit(par)
    url = (url or "").strip()
    if bool(fichier) == bool(url):
        raise ServiceError("Donnez soit un fichier, soit un lien (un seul des deux).", code="source_requise")
    libelle, categories = _valider_acces(libelle=libelle, visibilite=visibilite, mode=mode, categories=categories)
    controler_consentement_du_depot(notice, visibilite, mode)
    if url:
        if not url.lower().startswith("https://"):
            raise ServiceError("Le lien doit commencer par https://.", code="url_non_securisee")
        controler_longueur(url, longueur_max(RessourceNumerique, "url"), "Le lien")
        nature, taille, mode = NatureRessource.LIEN, 0, ModeAcces.LECTURE_SEULE
    else:
        nature, taille = valider_fichier(fichier)
        if nature == NatureRessource.EPUB and mode == ModeAcces.LECTURE_SEULE:
            raise ServiceError(
                "Un EPUB ne se lit pas en ligne : choisissez « Téléchargeable ».", code="epub_telechargeable_seulement"
            )
    ressource = RessourceNumerique(
        notice=notice, libelle=libelle, nature=nature, url=url, taille=taille,
        visibilite=visibilite, categories=categories, mode=mode, ajoutee_par=par, embargo_jusqua=embargo_jusqua,
    )
    if fichier:
        # Le fichier n'est écrit qu'une fois tout contrôlé ; s'il faut annuler, il est effacé.
        ressource.fichier.name = ressource.fichier.storage.save(nom_de_stockage(nature), fichier)
    try:
        with transaction.atomic():
            ressource.save()
    except Exception:
        if ressource.fichier:
            ressource.fichier.delete(save=False)
        raise
    journaliser("ressource_ajoutee", acteur=par, objet=ressource, details=f"{nature} {visibilite} {mode}")
    return ressource


def modifier_ressource(ressource: RessourceNumerique, *, libelle: str, visibilite: str, mode: str, categories, par) -> RessourceNumerique:
    """Change le libellé et l'accès ; le fichier ne change pas."""
    exiger_droit(par)
    libelle, categories = _valider_acces(libelle=libelle, visibilite=visibilite, mode=mode, categories=categories)
    controler_consentement_du_depot(ressource.notice, visibilite, mode)
    if ressource.nature == NatureRessource.LIEN:
        mode = ModeAcces.LECTURE_SEULE
    elif ressource.nature == NatureRessource.EPUB and mode == ModeAcces.LECTURE_SEULE:
        raise ServiceError(
            "Un EPUB ne se lit pas en ligne : choisissez « Téléchargeable ».", code="epub_telechargeable_seulement"
        )
    ressource.libelle, ressource.visibilite, ressource.mode, ressource.categories = libelle, visibilite, mode, categories
    ressource.save(update_fields=["libelle", "visibilite", "mode", "categories"])
    journaliser("ressource_modifiee", acteur=par, objet=ressource, details=f"{visibilite} {mode} {','.join(categories)}")
    return ressource


def _basculer_retrait(ressource: RessourceNumerique, retiree: bool, par) -> RessourceNumerique:
    exiger_droit(par)
    ressource.retiree = retiree
    ressource.save(update_fields=["retiree"])
    journaliser("ressource_retiree" if retiree else "ressource_retablie", acteur=par, objet=ressource)
    return ressource


def retirer_ressource(ressource: RessourceNumerique, *, par) -> RessourceNumerique:
    """Plus personne ne la lit, sauf le personnel. Le fichier reste sur le disque."""
    return _basculer_retrait(ressource, True, par)


def retablir_ressource(ressource: RessourceNumerique, *, par) -> RessourceNumerique:
    return _basculer_retrait(ressource, False, par)


def compter_consultation(ressource: RessourceNumerique) -> None:
    """Compteur anonyme du jour. Ne lève jamais : compter ne doit pas empêcher de lire."""
    try:
        with transaction.atomic():
            ligne, _ = ConsultationJournaliere.objects.get_or_create(ressource=ressource, jour=timezone.localdate())
            ConsultationJournaliere.objects.filter(pk=ligne.pk).update(nombre=F("nombre") + 1)
    except Exception:  # noqa: BLE001
        logger_consultations.exception("Consultation non comptée (ressource %s)", ressource.pk)
