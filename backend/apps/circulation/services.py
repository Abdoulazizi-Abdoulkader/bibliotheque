"""Services de la circulation : seule porte d'écriture des prêts, retours,
réservations, suspensions et règles. Chaque violation lève `ServiceError`."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, models, transaction
from django.utils import timezone

from apps.catalogue.models import Exemplaire, StatutExemplaire, TypeDocument
from apps.catalogue.services import exiger_droit
from apps.common.journal import journaliser
from apps.common.services import ServiceError
from apps.comptes.habilitations import a_habilitation

from apps.catalogue.models import HORS_FONDS

from . import calendrier, notifications, regles
from .models import ACTIVES, CATEGORIES_EMPRUNTEUSES, Fermeture, Pret, RegleCirculation, Reservation, StatutReservation, Suspension

MAX_RESERVATIONS = 3
DELAI_RETRAIT_JOURS = 3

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


# ─── Jours de fermeture ─────────────────────────────────────────────────────
# Les échéances déjà fixées ne bougent pas ; le retard, lui, ne compte plus les jours fermés.

def enregistrer_fermeture(debut, fin, motif: str, *, par) -> Fermeture:
    exiger_admin_bu(par)
    motif = (motif or "").strip()
    if fin < debut:
        raise ServiceError("La fin précède le début.", code="dates_invalides")
    if not motif:
        raise ServiceError("Indiquez le motif de la fermeture.", code="motif_requis")
    if len(motif) > Fermeture._meta.get_field("motif").max_length:
        raise ServiceError("Motif trop long (150 caractères au plus).", code="champ_trop_long")
    fermeture = Fermeture.objects.create(debut=debut, fin=fin, motif=motif)
    journaliser("fermeture", acteur=par, objet=fermeture, details=str(fermeture))
    return fermeture


def supprimer_fermeture(fermeture: Fermeture, *, par) -> None:
    exiger_admin_bu(par)
    journaliser("fermeture_supprimee", acteur=par, objet=fermeture, details=str(fermeture))
    fermeture.delete()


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

def copie_du_lecteur(lecteur) -> dict:
    """Ce que le prêt garde du lecteur pour les statistiques."""
    return {
        "categorie_lecteur": lecteur.categorie,
        "entite_code": lecteur.entite_code,
        "entite_libelle": lecteur.entite_libelle,
        "cycle": lecteur.cycle,
    }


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
                    exemplaire=ex, lecteur=lecteur, echeance=calendrier.prochain_jour_ouvert(timezone.localdate() + timedelta(days=regle.duree_jours)), prete_par=par,
                    **copie_du_lecteur(lecteur),
                )
        except IntegrityError:
            raise ServiceError("Cet exemplaire est déjà prêté.", code="exemplaire_indisponible") from None
        ex.statut = StatutExemplaire.PRETE
        ex.save(update_fields=["statut"])
        # La réservation du lecteur sur cette notice est honorée, quel que soit l'exemplaire prêté ;
        # un autre exemplaire qui lui était mis de côté passe au suivant de la file.
        reservation = reservation or Reservation.objects.select_for_update().filter(
            notice=ex.notice_id, lecteur=lecteur, statut__in=ACTIVES
        ).first()
        a_liberer = None
        if reservation is not None:
            if reservation.exemplaire_id and reservation.exemplaire_id != ex.pk:
                a_liberer = reservation.exemplaire
            reservation.statut = StatutReservation.HONOREE
            reservation.save(update_fields=["statut"])
        if a_liberer is not None:
            mettre_de_cote(_verrouiller_exemplaire(a_liberer))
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
        reservation = mettre_de_cote(ex)
    journaliser("retour", acteur=par, objet=pret, details=f"{ex.code_barres}, retard {retard} j")
    if suspension:
        journaliser("suspension", acteur=par, objet=suspension, details=f"{lecteur.username} jusqu'au {suspension.fin:%d/%m/%Y}")
    return {"pret": pret, "jours_de_retard": retard, "suspension": suspension, "reservation": reservation}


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
        if calendrier.echeance_effective(pret.echeance) < aujourdhui:
            raise ServiceError("Un prêt en retard ne se renouvelle pas : rapportez le document.", code="pret_en_retard")
        regle = regles.regle_pour(lecteur, ex.notice.type_document)
        if regle is None or pret.renouvellements >= regle.renouvellements:
            raise ServiceError("Nombre de renouvellements atteint.", code="renouvellements_epuises")
        if Reservation.objects.filter(notice=ex.notice_id, statut=StatutReservation.EN_ATTENTE).exists():
            raise ServiceError("Un autre lecteur attend ce document : il ne peut pas être renouvelé.", code="reservation_en_attente")
        _refus(lecteur, "renouveler")
        pret.echeance = calendrier.prochain_jour_ouvert(aujourdhui + timedelta(days=regle.duree_jours))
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


# ─── Réservations ───────────────────────────────────────────────────────────

def _exiger_lecteur_ou_personnel(lecteur_id, par, message: str) -> None:
    if getattr(par, "pk", None) != lecteur_id and not a_habilitation(par, "bibliothecaire", "admin_bu"):
        raise ServiceError(message, code="interdit")


def reserver(notice, lecteur, *, par) -> Reservation:
    """Réserve une notice dont aucun exemplaire n'est en rayon (file d'attente FIFO)."""
    _exiger_lecteur_ou_personnel(lecteur.pk, par, "Vous ne pouvez réserver que pour vous-même.")
    with transaction.atomic():
        # Exemplaires puis lecteur : un retour simultané ne peut pas remettre un exemplaire en rayon
        # entre le contrôle « rien en rayon » et la création de la réservation.
        list(Exemplaire.objects.select_for_update().filter(notice=notice).values_list("pk", flat=True))
        lecteur = _verrouiller_lecteur(lecteur)
        exemplaires = notice.exemplaires.exclude(statut__in=HORS_FONDS)
        if not exemplaires.exists():
            raise ServiceError("Ce document n'a aucun exemplaire au fonds.", code="aucun_exemplaire")
        if exemplaires.filter(statut=StatutExemplaire.DISPONIBLE, site__actif=True).exists():
            raise ServiceError("Un exemplaire est en rayon : empruntez-le au guichet.", code="exemplaire_disponible")
        if Reservation.objects.filter(notice=notice, lecteur=lecteur, statut__in=ACTIVES).exists():
            raise ServiceError("Vous avez déjà réservé ce document.", code="deja_reservee")
        if Pret.objects.filter(exemplaire__notice=notice, lecteur=lecteur, date_retour__isnull=True).exists():
            raise ServiceError("Vous avez déjà ce document en prêt.", code="deja_empruntee")
        if Reservation.objects.filter(lecteur=lecteur, statut__in=ACTIVES).count() >= MAX_RESERVATIONS:
            raise ServiceError(f"Vous avez déjà {MAX_RESERVATIONS} réservations en cours.", code="trop_de_reservations")
        _refus(lecteur, "reserver")
        reservation = Reservation.objects.create(notice=notice, lecteur=lecteur)
    journaliser("reservation", acteur=par, objet=reservation, details=f"{notice.pk} pour {lecteur.username}")
    return reservation


def rang_dans_la_file(reservation) -> int:
    """1 pour le premier en attente ; 0 si la réservation n'attend plus."""
    if reservation.statut != StatutReservation.EN_ATTENTE:
        return 0
    avant = Reservation.objects.filter(notice=reservation.notice_id, statut=StatutReservation.EN_ATTENTE).filter(
        models.Q(creee_le__lt=reservation.creee_le) | models.Q(creee_le=reservation.creee_le, pk__lt=reservation.pk)
    )
    return avant.count() + 1


def mettre_de_cote(ex) -> Reservation | None:
    """Exemplaire verrouillé, revenu en rayon : au premier de la file, sinon disponible.

    À appeler dans la transaction de l'appelant. L'e-mail part après la validation.
    """
    from apps.catalogue.recolement import noter_mouvements

    noter_mouvements([ex])  # revenu au comptoir pendant un récolement : présent, jamais manquant
    reservation = (
        Reservation.objects.select_for_update()
        .filter(notice=ex.notice_id, statut=StatutReservation.EN_ATTENTE)
        .order_by("creee_le", "pk")
        .first()
    )
    if reservation is None:
        ex.statut = StatutExemplaire.DISPONIBLE
        ex.save(update_fields=["statut"])
        return None
    reservation.statut = StatutReservation.MISE_DE_COTE
    reservation.exemplaire = ex
    reservation.mise_de_cote_le = timezone.now()
    reservation.expire_le = calendrier.ajouter_jours_ouverts(timezone.localdate(), DELAI_RETRAIT_JOURS)
    reservation.save(update_fields=["statut", "exemplaire", "mise_de_cote_le", "expire_le"])
    ex.statut = StatutExemplaire.RESERVE
    ex.save(update_fields=["statut"])
    transaction.on_commit(lambda: notifications.envoyer(reservation.lecteur, "reservation_prete", {"reservation": reservation}))
    journaliser("mise_de_cote", objet=reservation, details=f"{ex.code_barres} pour {reservation.lecteur.username}")
    return reservation


def remettre_en_rayon(exemplaire) -> Reservation | None:
    """Exemplaire redevenu disponible hors du guichet : au premier de la file, s'il y en a un."""
    with transaction.atomic():
        ex = _verrouiller_exemplaire(exemplaire)
        if ex.statut != StatutExemplaire.DISPONIBLE or not ex.site.actif:
            return None
        return mettre_de_cote(ex)


def servir_la_file(sender, exemplaires, **kwargs) -> None:
    """Récepteur du signal `catalogue.signaux.exemplaires_en_rayon`."""
    for exemplaire in exemplaires:
        remettre_en_rayon(exemplaire)


def annuler_reservation(reservation, *, par) -> Reservation:
    """Le lecteur ou le personnel ; un exemplaire mis de côté passe au suivant."""
    _exiger_lecteur_ou_personnel(reservation.lecteur_id, par, "Vous ne pouvez annuler que vos propres réservations.")
    with transaction.atomic():
        # L'objet reçu peut être périmé (mis de côté depuis) : relire, verrouiller l'exemplaire, puis la réservation.
        exemplaire_id = Reservation.objects.values_list("exemplaire_id", flat=True).get(pk=reservation.pk)
        ex = _verrouiller_exemplaire(Exemplaire(pk=exemplaire_id)) if exemplaire_id else None
        reservation = Reservation.objects.select_for_update().get(pk=reservation.pk)
        if not reservation.active:
            raise ServiceError("Cette réservation n'est plus active.", code="reservation_close")
        etait_de_cote = reservation.statut == StatutReservation.MISE_DE_COTE
        reservation.statut = StatutReservation.ANNULEE
        reservation.save(update_fields=["statut"])
        if etait_de_cote and ex is not None and ex.statut == StatutExemplaire.RESERVE:
            mettre_de_cote(ex)
    journaliser("reservation_annulee", acteur=par, objet=reservation)
    return reservation


def expirer_reservations(jour=None) -> int:
    """Mises de côté dont le délai est passé (`expire_le` < jour) → expirées, exemplaire au suivant. Idempotent."""
    jour = jour or timezone.localdate()
    nombre = 0
    for pk in list(Reservation.objects.filter(statut=StatutReservation.MISE_DE_COTE, expire_le__lt=jour).values_list("pk", flat=True)):
        with transaction.atomic():
            reservation = Reservation.objects.select_for_update().get(pk=pk)
            if reservation.statut != StatutReservation.MISE_DE_COTE or reservation.expire_le >= jour:
                continue
            ex = _verrouiller_exemplaire(reservation.exemplaire) if reservation.exemplaire_id else None
            reservation.statut = StatutReservation.EXPIREE
            reservation.save(update_fields=["statut"])
            if ex is not None and ex.statut == StatutExemplaire.RESERVE:
                mettre_de_cote(ex)
        journaliser("reservation_expiree", objet=reservation)
        nombre += 1
    return nombre


# ─── Relances (cron quotidien) ──────────────────────────────────────────────

JOURS_AVANT_RAPPEL = 2
INTERVALLE_RELANCE_JOURS = 7


def relancer(jour=None) -> dict:
    """Rappel J-2 et relances de retard (J+1, puis tous les 7 jours). Idempotent dans la journée.

    `derniere_relance` n'est posée que si l'e-mail est parti : un envoi raté est retenté le lendemain.
    """
    jour = jour or timezone.localdate()
    bilan = {"rappels": 0, "retards": 0}
    en_cours = Pret.objects.filter(date_retour__isnull=True).select_related("lecteur", "exemplaire__notice")
    rappels = en_cours.filter(echeance=jour + timedelta(days=JOURS_AVANT_RAPPEL)).exclude(derniere_relance=jour)
    for pret in rappels:
        if notifications.envoyer(pret.lecteur, "rappel", {"pret": pret}):
            Pret.objects.filter(pk=pret.pk).update(derniere_relance=jour)
            bilan["rappels"] += 1
    # En retard, et aucune relance depuis l'échéance (le rappel J-2 ne compte pas) ou la dernière date de 7 jours.
    retards = en_cours.filter(echeance__lt=jour).filter(
        models.Q(derniere_relance__isnull=True)
        | models.Q(derniere_relance__lte=models.F("echeance"))
        | models.Q(derniere_relance__lte=jour - timedelta(days=INTERVALLE_RELANCE_JOURS))
    )
    for pret in retards:
        jours = pret.jours_de_retard(jour)
        if not jours:  # échéance suivie de jours de fermeture : pas encore de retard
            continue
        if notifications.envoyer(pret.lecteur, "retard", {"pret": pret, "jours": jours}):
            Pret.objects.filter(pk=pret.pk).update(derniere_relance=jour)
            bilan["retards"] += 1
    return bilan
