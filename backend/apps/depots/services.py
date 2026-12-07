"""Écritures des dépôts. Violation d'une règle → `ServiceError(message, code=…)`."""

from datetime import date

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.catalogue.models import ModeAcces, Notice
from apps.catalogue.services import ajouter_ressource, controler_longueur, creer_notice, exiger_droit, longueur_max
from apps.catalogue.stockage import valider_fichier
from apps.common.journal import journaliser
from apps.common.services import ServiceError
from apps.comptes.models import Categorie

from .models import EMBARGOS_MOIS, MODIFIABLES, ORDRE_DIFFUSION, Depot, Diffusion, Licence, StatutDepot, TypeDepot

RESUME_MIN = 50
MOTS_CLES_MAX = 10
CO_AUTEURS_MAX = 3
SOUTENANCE_MIN = date(1990, 1, 1)


def _liste(valeurs, maximum_longueur: int, quoi: str) -> list[str]:
    propres = list(dict.fromkeys(v.strip() for v in (valeurs or []) if v and v.strip()))
    for v in propres:
        controler_longueur(v, maximum_longueur, quoi)
    return propres


def _valider(d: dict) -> dict:
    """Contrôle et nettoie les champs saisis par l'étudiant ; renvoie les valeurs à enregistrer."""
    if d.get("type_document") not in TypeDepot.values:
        raise ServiceError("Type de travail inconnu (mémoire ou thèse).", code="type_inconnu")
    titre = (d.get("titre") or "").strip()
    if not titre:
        raise ServiceError("Le titre est obligatoire.", code="titre_requis")
    controler_longueur(titre, longueur_max(Depot, "titre"), "Le titre")
    sous_titre = (d.get("sous_titre") or "").strip()
    controler_longueur(sous_titre, longueur_max(Depot, "sous_titre"), "Le sous-titre")
    resume = (d.get("resume") or "").strip()
    if len(resume) < RESUME_MIN:
        raise ServiceError(f"Le résumé doit compter au moins {RESUME_MIN} caractères.", code="resume_trop_court")
    mots_cles = _liste(d.get("mots_cles"), 100, "Un mot-clé")
    if not 1 <= len(mots_cles) <= MOTS_CLES_MAX:
        raise ServiceError(f"Donnez de 1 à {MOTS_CLES_MAX} mots-clés.", code="mots_cles_invalides")
    co_auteurs = _liste(d.get("co_auteurs"), 200, "Un co-auteur")
    if len(co_auteurs) > CO_AUTEURS_MAX:
        raise ServiceError(f"{CO_AUTEURS_MAX} co-auteurs au plus.", code="co_auteurs_invalides")
    soutenance = d.get("date_soutenance")
    if not isinstance(soutenance, date) or not SOUTENANCE_MIN <= soutenance <= timezone.localdate():
        raise ServiceError("Date de soutenance invalide (ni future, ni antérieure à 1990).", code="date_soutenance_invalide")
    directeur = (d.get("directeur") or "").strip()
    if not directeur:
        raise ServiceError("Indiquez le directeur ou la directrice du travail.", code="directeur_requis")
    controler_longueur(directeur, longueur_max(Depot, "directeur"), "Le nom du directeur")
    langue = (d.get("langue") or "Français").strip()
    controler_longueur(langue, longueur_max(Depot, "langue"), "La langue")
    if d.get("diffusion", Diffusion.COMMUNAUTE) not in Diffusion.values:
        raise ServiceError("Mode de diffusion inconnu.", code="diffusion_inconnue")
    if d.get("licence", Licence.TOUS_DROITS) not in Licence.values:
        raise ServiceError("Licence inconnue.", code="licence_inconnue")
    embargo = d.get("embargo_mois") or 0
    if embargo not in EMBARGOS_MOIS:
        raise ServiceError("Durée d'embargo inconnue.", code="embargo_inconnu")
    motif = (d.get("motif_embargo") or "").strip() if embargo else ""
    if embargo and not motif:
        raise ServiceError("Un embargo doit être justifié (brevet, publication en cours, confidentialité…).", code="motif_embargo_requis")
    controler_longueur(motif, longueur_max(Depot, "motif_embargo"), "Le motif de l'embargo")
    return {
        "type_document": d["type_document"], "titre": titre, "sous_titre": sous_titre, "resume": resume,
        "mots_cles": mots_cles, "co_auteurs": co_auteurs, "date_soutenance": soutenance, "directeur": directeur,
        "langue": langue, "diffusion": d.get("diffusion", Diffusion.COMMUNAUTE), "licence": d.get("licence", Licence.TOUS_DROITS),
        "embargo_mois": embargo, "motif_embargo": motif,
    }


def _controler_pdf(fichier) -> int:
    nature, taille = valider_fichier(fichier)
    if nature != "PDF":
        raise ServiceError("Déposez votre travail au format PDF.", code="pdf_requis")
    return taille


def _ranger(depot: Depot, fichier) -> None:
    from apps.catalogue.stockage import nom_de_stockage

    depot.fichier.name = depot.fichier.storage.save(nom_de_stockage("PDF").replace("ressources/", "depots/", 1), fichier)


def deposer(lecteur, donnees: dict, fichier, *, attestations: bool) -> Depot:
    if getattr(lecteur, "categorie", None) != Categorie.ETUDIANT:
        raise ServiceError("Le dépôt est réservé aux étudiants, auteurs de leur travail.", code="depot_reserve_aux_etudiants")
    if not attestations:
        raise ServiceError("Cochez les deux attestations pour déposer.", code="consentement_requis")
    valeurs = _valider(donnees)
    if not fichier:
        raise ServiceError("Joignez le PDF de votre travail.", code="fichier_requis")
    taille = _controler_pdf(fichier)
    depot = Depot(
        deposant=lecteur, **valeurs, taille=taille,
        entite_code=lecteur.entite_code, entite_libelle=lecteur.entite_libelle,
        section_libelle=lecteur.section_libelle, cycle=lecteur.cycle,
        consentement_version=settings.CONSENTEMENT_VERSION, consenti_le=timezone.now(),
    )
    _ranger(depot, fichier)
    try:
        with transaction.atomic():
            depot.save()
    except Exception:
        depot.fichier.delete(save=False)
        raise
    journaliser("depot_soumis", acteur=lecteur, objet=depot, details=depot.titre[:200])
    return depot


def _verrouiller_pour_le_deposant(depot: Depot, par) -> Depot:
    """À appeler dans une transaction : relit le dépôt sous verrou et vérifie qu'il est encore modifiable par `par`."""
    depot = Depot.objects.select_for_update().get(pk=depot.pk)
    if depot.deposant_id != getattr(par, "pk", None) or not depot.modifiable:
        raise ServiceError("Ce dépôt ne peut plus être modifié par vous.", code="depot_non_modifiable")
    return depot


def modifier_depot(depot: Depot, donnees: dict, fichier=None, *, par, attestations: bool) -> Depot:
    """Correction par le déposant tant que la BU n'a pas tranché ; un dépôt « à corriger » repasse en « soumis ».

    Les choix de diffusion peuvent changer : les attestations sont redonnées et réenregistrées.
    """
    if not attestations:
        raise ServiceError("Cochez les deux attestations pour enregistrer.", code="consentement_requis")
    valeurs = _valider(donnees)
    taille = _controler_pdf(fichier) if fichier else None
    with transaction.atomic():
        depot = _verrouiller_pour_le_deposant(depot, par)
        ancien = depot.fichier.name
        for champ, valeur in valeurs.items():
            setattr(depot, champ, valeur)
        if fichier:
            _ranger(depot, fichier)
            depot.taille = taille
        depot.statut = StatutDepot.SOUMIS
        depot.consentement_version, depot.consenti_le = settings.CONSENTEMENT_VERSION, timezone.now()
        depot.save()
    if fichier and ancien:
        depot.fichier.storage.delete(ancien)
    journaliser("depot_modifie", acteur=par, objet=depot, details=depot.titre[:200])
    return depot


def retirer_depot(depot: Depot, *, par) -> Depot:
    with transaction.atomic():
        depot = _verrouiller_pour_le_deposant(depot, par)
        depot.statut = StatutDepot.RETIRE
        depot.save(update_fields=["statut", "modifie_le"])
    journaliser("depot_retire", acteur=par, objet=depot, details=depot.titre[:200])
    return depot


# ─── Décisions de la BU ─────────────────────────────────────────────────────

EDITEUR = "Université Dan Dicko Dankoulodo de Maradi"
CHAMPS_CORRIGEABLES = ("titre", "sous_titre", "resume", "mots_cles", "diffusion")


def _mois_apres(jour: date, mois: int) -> date:
    from apps.circulation.conservation import mois_avant

    return mois_avant(jour, -mois)


def _verrouiller_a_traiter(depot: Depot, statuts) -> Depot:
    depot = Depot.objects.select_for_update().select_related("deposant").get(pk=depot.pk)
    if depot.statut not in statuts:
        raise ServiceError("Ce dépôt a déjà été traité.", code="depot_deja_traite")
    return depot


def _prevenir(depot: Depot, modele: str) -> None:
    from apps.circulation import notifications

    transaction.on_commit(lambda: notifications.envoyer(depot.deposant, modele, {"depot": depot}, dossier="depots"))


def _decider(depot: Depot, statut: str, motif: str, *, par, action: str, modele: str) -> Depot:
    exiger_droit(par)
    motif = (motif or "").strip()
    if not motif:
        raise ServiceError("Indiquez le motif : l'étudiant le lira.", code="motif_requis")
    with transaction.atomic():
        depot = _verrouiller_a_traiter(depot, MODIFIABLES)
        depot.statut, depot.motif_decision, depot.traite_par = statut, motif, par
        depot.save(update_fields=["statut", "motif_decision", "traite_par", "modifie_le"])
        _prevenir(depot, modele)
    journaliser(action, acteur=par, objet=depot, details=depot.titre[:200])
    return depot


def demander_correction(depot: Depot, motif: str, *, par) -> Depot:
    return _decider(depot, StatutDepot.A_CORRIGER, motif, par=par, action="depot_a_corriger", modele="a_corriger")


def refuser(depot: Depot, motif: str, *, par) -> Depot:
    return _decider(depot, StatutDepot.REFUSE, motif, par=par, action="depot_refuse", modele="refuse")


def valider(depot: Depot, *, par, corrections: dict | None = None, version: str | None = None) -> Notice:
    """Fait entrer le dépôt au catalogue (notice, et document en ligne sauf « notice seule »).

    La BU peut corriger les métadonnées et restreindre la diffusion, jamais l'élargir.
    """
    exiger_droit(par)
    corrections = {k: v for k, v in (corrections or {}).items() if k in CHAMPS_CORRIGEABLES + ("cote",)}
    with transaction.atomic():
        depot = _verrouiller_a_traiter(depot, (StatutDepot.SOUMIS,))
        # `version` : l'état du dépôt que l'agent a relu. Si l'étudiant l'a modifié depuis, on ne valide pas à l'aveugle.
        if version is not None and version != depot.modifie_le.isoformat():
            raise ServiceError(
                "Le dépôt a été modifié par l'étudiant pendant votre relecture : relisez-le avant de valider.",
                code="depot_modifie_entre_temps",
            )
        diffusion = corrections.get("diffusion", depot.diffusion)
        if diffusion not in Diffusion.values:
            raise ServiceError("Mode de diffusion inconnu.", code="diffusion_inconnue")
        if ORDRE_DIFFUSION.index(diffusion) > ORDRE_DIFFUSION.index(depot.diffusion):
            raise ServiceError("La diffusion choisie par l'étudiant ne peut pas être élargie.", code="diffusion_elargie")
        actuel = {f: getattr(depot, f) for f in (
            "type_document", "titre", "sous_titre", "resume", "mots_cles", "co_auteurs", "date_soutenance", "directeur",
            "langue", "diffusion", "licence", "embargo_mois", "motif_embargo",
        )}
        valeurs = _valider({**actuel, **{k: v for k, v in corrections.items() if k != "cote"}})
        for champ, valeur in valeurs.items():
            setattr(depot, champ, valeur)
        notice = creer_notice(
            {"type_document": depot.type_document, "titre": depot.titre, "sous_titre": depot.sous_titre,
             "resume": depot.resume, "langue": depot.langue, "annee": depot.date_soutenance.year, "editeur": EDITEUR,
             "cote": corrections.get("cote", "")},
            auteurs=[depot.deposant.nom_complet or depot.deposant.username, *depot.co_auteurs],
            sujets=depot.mots_cles, par=par,
        )
        if depot.diffusion != Diffusion.SIGNALEMENT:
            aujourdhui = timezone.localdate()
            with depot.fichier.open("rb") as f:
                ajouter_ressource(
                    notice, libelle="Texte intégral", visibilite=depot.diffusion,
                    mode=ModeAcces.LECTURE_SEULE if depot.licence == Licence.TOUS_DROITS else ModeAcces.TELECHARGEABLE,
                    fichier=f, par=par,
                    embargo_jusqua=_mois_apres(aujourdhui, depot.embargo_mois) if depot.embargo_mois else None,
                )
        depot.statut, depot.notice, depot.traite_par, depot.motif_decision = StatutDepot.VALIDE, notice, par, ""
        depot.save()
        _prevenir(depot, "valide")
    journaliser("depot_valide", acteur=par, objet=depot, details=depot.titre[:200])
    return notice
