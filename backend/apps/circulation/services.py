"""Services de la circulation : seule porte d'écriture des prêts, retours,
réservations, suspensions et règles. Chaque violation lève `ServiceError`."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.catalogue.models import Exemplaire, StatutExemplaire, TypeDocument
from apps.catalogue.services import exiger_droit
from apps.common.journal import journaliser
from apps.common.services import ServiceError
from apps.comptes.habilitations import a_habilitation

from . import regles
from .models import CATEGORIES_EMPRUNTEUSES, Pret, RegleCirculation, Reservation, StatutReservation, Suspension

BORNES = {"max_prets": (1, 50), "duree_jours": (1, 365), "renouvellements": (0, 10)}
LIBELLES_BORNES = {"max_prets": "Le nombre de prêts", "duree_jours": "La durée", "renouvellements": "Le nombre de renouvellements"}


def exiger_admin_bu(par) -> None:
    if not a_habilitation(par, "admin_bu"):
        raise ServiceError("Réservé à l'administration de la bibliothèque.", code="interdit")


# ─── Règles ─────────────────────────────────────────────────────────────────

def enregistrer_regle(categorie: str, type_document: str, *, max_prets: int, duree_jours: int, renouvellements: int, par) -> RegleCirculation:
    """Crée ou modifie la règle (catégorie, type) ; `type_document` vide = règle générale."""
    exiger_admin_bu(par)
    if categorie not in CATEGORIES_EMPRUNTEUSES:
        raise ServiceError("Catégorie de lecteur inconnue.", code="categorie_inconnue")
    if type_document and type_document not in TypeDocument.values:
        raise ServiceError("Type de document inconnu.", code="type_inconnu")
    valeurs = {"max_prets": max_prets, "duree_jours": duree_jours, "renouvellements": renouvellements}
    for champ, valeur in valeurs.items():
        bas, haut = BORNES[champ]
        if not isinstance(valeur, int) or not bas <= valeur <= haut:
            raise ServiceError(f"{LIBELLES_BORNES[champ]} doit être compris entre {bas} et {haut}.", code="valeur_hors_bornes")
    with transaction.atomic():
        regle, _ = RegleCirculation.objects.update_or_create(categorie=categorie, type_document=type_document, defaults=valeurs)
    journaliser("regle_circulation", acteur=par, objet=regle, details=f"{regle} : {max_prets} / {duree_jours} j / {renouvellements}")
    return regle


def supprimer_regle(regle: RegleCirculation, *, par) -> None:
    exiger_admin_bu(par)
    if not regle.type_document:
        raise ServiceError("Une règle générale ne se supprime pas : modifiez-la.", code="regle_generale")
    journaliser("regle_circulation_supprimee", acteur=par, objet=regle, details=str(regle))
    regle.delete()


# ─── Verrous ────────────────────────────────────────────────────────────────
# Toujours l'exemplaire, puis le lecteur : deux guichets qui scannent le même
# exemplaire, ou le même lecteur, s'attendent au lieu de se croiser.

def _verrouiller_exemplaire(exemplaire) -> Exemplaire:
    return Exemplaire.objects.select_for_update().select_related("site", "notice").get(pk=exemplaire.pk)


def _verrouiller_lecteur(lecteur):
    return get_user_model().objects.select_for_update().get(pk=lecteur.pk)


def _pret_en_cours(exemplaire) -> Pret | None:
    return Pret.objects.select_for_update().filter(exemplaire=exemplaire, date_retour__isnull=True).first()


def _refus(lecteur, pour: str) -> None:
    motif = regles.motif_refus(lecteur, pour=pour)
    if motif:
        raise ServiceError(motif, code="lecteur_refuse")


# ─── Prêt ───────────────────────────────────────────────────────────────────

def preter(exemplaire, lecteur, *, par) -> Pret:
    """Prête l'exemplaire : disponible, ou mis de côté pour ce lecteur."""
    exiger_droit(par)
    with transaction.atomic():
        ex = _verrouiller_exemplaire(exemplaire)
        lecteur = _verrouiller_lecteur(lecteur)
        reservation = None
        if ex.statut == StatutExemplaire.RESERVE:
            reservation = Reservation.objects.select_for_update().filter(exemplaire=ex, statut=StatutReservation.MISE_DE_COTE).first()
            if reservation is None or reservation.lecteur_id != lecteur.pk:
                raise ServiceError("Cet exemplaire est mis de côté pour un autre lecteur.", code="exemplaire_reserve_pour_un_autre")
        elif ex.statut != StatutExemplaire.DISPONIBLE:
            raise ServiceError(f"Cet exemplaire n'est pas disponible ({ex.get_statut_display().lower()}).", code="exemplaire_indisponible")
        if not ex.site.actif:
            raise ServiceError(f"Le site « {ex.site} » est fermé.", code="site_ferme")
        _refus(lecteur, "emprunter")
        generale = regles.regle_generale(lecteur)
        en_cours = Pret.objects.filter(lecteur=lecteur, date_retour__isnull=True).count()
        if en_cours >= generale.max_prets:
            raise ServiceError(f"{en_cours} prêts en cours sur {generale.max_prets} : rendez-en un d'abord.", code="quota_atteint")
        regle = regles.regle_pour(lecteur, ex.notice.type_document)
        try:
            with transaction.atomic():
                pret = Pret.objects.create(
                    exemplaire=ex, lecteur=lecteur, echeance=timezone.localdate() + timedelta(days=regle.duree_jours), prete_par=par
                )
        except IntegrityError:
            raise ServiceError("Cet exemplaire est déjà prêté.", code="exemplaire_indisponible") from None
        ex.statut = StatutExemplaire.PRETE
        ex.save(update_fields=["statut"])
        if reservation is not None:
            reservation.statut = StatutReservation.HONOREE
            reservation.save(update_fields=["statut"])
    journaliser("pret", acteur=par, objet=pret, details=f"{ex.code_barres} → {lecteur.username}, échéance {pret.echeance:%d/%m/%Y}")
    return pret


def rendre(exemplaire, *, par) -> dict:
    """Clôt le prêt en cours ; suspend en cas de retard ; met de côté pour une réservation."""
    exiger_droit(par)
    aujourdhui = timezone.localdate()
    with transaction.atomic():
        ex = _verrouiller_exemplaire(exemplaire)
        pret = _pret_en_cours(ex)
        if pret is None:
            raise ServiceError("Aucun prêt en cours pour cet exemplaire.", code="pas_de_pret_en_cours")
        lecteur = _verrouiller_lecteur(pret.lecteur)
        pret.date_retour = timezone.now()
        pret.rendu_par = par
        pret.save(update_fields=["date_retour", "rendu_par"])
        retard = pret.jours_de_retard(aujourdhui)
        suspension = None
        if retard:
            fin_en_cours = regles.suspendu_jusqua(lecteur, aujourdhui)
            debut = max(aujourdhui, fin_en_cours + timedelta(days=1)) if fin_en_cours else aujourdhui
            suspension = Suspension.objects.create(
                lecteur=lecteur, debut=debut, fin=debut + timedelta(days=retard - 1),
                motif=f"Retour de {ex.code_barres} avec {retard} jour(s) de retard", pret=pret,
            )
        reservation = _apres_retour(ex)
    journaliser("retour", acteur=par, objet=pret, details=f"{ex.code_barres}, retard {retard} j")
    if suspension:
        journaliser("suspension", acteur=par, objet=suspension, details=f"{lecteur.username} jusqu'au {suspension.fin:%d/%m/%Y}")
    return {"pret": pret, "jours_de_retard": retard, "suspension": suspension, "reservation": reservation}


def _apres_retour(ex) -> Reservation | None:
    ex.statut = StatutExemplaire.DISPONIBLE
    ex.save(update_fields=["statut"])
    return None


def renouveler(pret, *, par) -> Pret:
    """Le lecteur lui-même ou le personnel : nouvelle échéance = aujourd'hui + durée."""
    personnel = a_habilitation(par, "bibliothecaire", "admin_bu")
    if not personnel and getattr(par, "pk", None) != pret.lecteur_id:
        raise ServiceError("Vous ne pouvez renouveler que vos propres prêts.", code="interdit")
    aujourdhui = timezone.localdate()
    with transaction.atomic():
        ex = _verrouiller_exemplaire(pret.exemplaire)
        pret = Pret.objects.select_for_update().get(pk=pret.pk)
        if not pret.en_cours:
            raise ServiceError("Ce prêt est déjà clos.", code="pas_de_pret_en_cours")
        lecteur = _verrouiller_lecteur(pret.lecteur)
        if pret.echeance < aujourdhui:
            raise ServiceError("Un prêt en retard ne se renouvelle pas : rapportez le document.", code="pret_en_retard")
        regle = regles.regle_pour(lecteur, ex.notice.type_document)
        if regle is None or pret.renouvellements >= regle.renouvellements:
            raise ServiceError("Nombre de renouvellements atteint.", code="renouvellements_epuises")
        if Reservation.objects.filter(notice=ex.notice_id, statut=StatutReservation.EN_ATTENTE).exists():
            raise ServiceError("Un autre lecteur attend ce document : il ne peut pas être renouvelé.", code="reservation_en_attente")
        _refus(lecteur, "renouveler")
        pret.echeance = aujourdhui + timedelta(days=regle.duree_jours)
        pret.renouvellements += 1
        pret.save(update_fields=["echeance", "renouvellements"])
    journaliser("renouvellement", acteur=par, objet=pret, details=f"{ex.code_barres}, échéance {pret.echeance:%d/%m/%Y}")
    return pret


def declarer_perdu(pret, *, par, motif: str) -> Pret:
    """Clôt le prêt et retire l'exemplaire du fonds (`PERDU`). Ni suspension ni amende en v1."""
    exiger_droit(par)
    motif = (motif or "").strip()
    if not motif:
        raise ServiceError("Indiquez le motif.", code="motif_requis")
    with transaction.atomic():
        ex = _verrouiller_exemplaire(pret.exemplaire)
        pret = Pret.objects.select_for_update().get(pk=pret.pk)
        if not pret.en_cours:
            raise ServiceError("Ce prêt est déjà clos.", code="pas_de_pret_en_cours")
        pret.date_retour = timezone.now()
        pret.rendu_par = par
        pret.perdu = True
        pret.save(update_fields=["date_retour", "rendu_par", "perdu"])
        ex.statut = StatutExemplaire.PERDU
        ex.save(update_fields=["statut"])
    journaliser("perte", acteur=par, objet=pret, details=f"{ex.code_barres} : {motif}"[:500])
    return pret


def lever_suspension(suspension, *, par, motif: str) -> Suspension:
    exiger_admin_bu(par)
    motif = (motif or "").strip()
    if not motif:
        raise ServiceError("Indiquez le motif de la levée.", code="motif_requis")
    with transaction.atomic():
        suspension = Suspension.objects.select_for_update().get(pk=suspension.pk)
        if suspension.levee_le:
            raise ServiceError("Cette suspension est déjà levée.", code="deja_levee")
        suspension.levee_le = timezone.now()
        suspension.levee_par = par
        suspension.motif_levee = motif[:200]
        suspension.save(update_fields=["levee_le", "levee_par", "motif_levee"])
    journaliser("suspension_levee", acteur=par, objet=suspension, details=motif)
    return suspension
