"""Périodiques : abonnement, prévision des numéros, bulletinage (réception)."""

import calendar
from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.catalogue.models import TypeDocument
from apps.catalogue.services import ajouter_exemplaires, controler_longueur, exiger_droit
from apps.common.journal import journaliser
from apps.common.services import ServiceError

from .models import MOIS_PAR_PERIODICITE, Abonnement, Numero, Periodicite

PREVISION_MOIS = 12
DELAI_PASSE = timedelta(days=30)
NUMEROS_MAX = 600  # garde-fou d'une prévision (un hebdomadaire sur plus de dix ans)


def ajouter_mois(jour: date, mois: int) -> date:
    """Même quantième `mois` mois plus tard, ramené au dernier jour du mois s'il n'existe pas."""
    total = jour.year * 12 + jour.month - 1 + mois
    annee, m = divmod(total, 12)
    return date(annee, m + 1, min(jour.day, calendar.monthrange(annee, m + 1)[1]))


def _date(abonnement: Abonnement, rang: int) -> date:
    """Date du numéro de rang `rang`, toujours calculée depuis `debut` : pas de dérive 31 → 28 → 28."""
    if abonnement.periodicite == Periodicite.HEBDOMADAIRE:
        return abonnement.debut + timedelta(days=7 * rang)
    return ajouter_mois(abonnement.debut, MOIS_PAR_PERIODICITE[abonnement.periodicite] * rang)


def _premier_rang_depuis(abonnement: Abonnement, jour: date) -> int:
    """Premier rang dont la date prévue tombe le `jour` ou après."""
    if jour <= abonnement.debut:
        return 0
    if abonnement.periodicite == Periodicite.HEBDOMADAIRE:
        rang = (jour - abonnement.debut).days // 7
    else:
        mois = (jour.year - abonnement.debut.year) * 12 + jour.month - abonnement.debut.month
        rang = max(0, mois // MOIS_PAR_PERIODICITE[abonnement.periodicite] - 1)
    while _date(abonnement, rang) < jour:
        rang += 1
    return rang


@transaction.atomic
def creer_abonnement(notice, *, periodicite, debut, site, fournisseur="", par) -> Abonnement:
    exiger_droit(par)
    if notice.type_document != TypeDocument.REVUE:
        raise ServiceError("Un abonnement ne porte que sur une notice de type « Revue ».", code="notice_pas_une_revue")
    if periodicite not in Periodicite.values:
        raise ServiceError("Périodicité inconnue.", code="periodicite_inconnue")
    fournisseur = (fournisseur or "").strip()
    controler_longueur(fournisseur, Abonnement._meta.get_field("fournisseur").max_length, "Le fournisseur")
    ab = Abonnement.objects.create(notice=notice, periodicite=periodicite, debut=debut, site=site, fournisseur=fournisseur, cree_par=par)
    journaliser("abonnement_cree", acteur=par, objet=ab, details=f"{notice.titre[:150]} ({periodicite})")
    # Un abonnement repris de longue date : on ne prévoit pas des années de numéros passés (ils inonderaient les
    # réclamations), seulement à partir d'un mois avant aujourd'hui.
    aujourdhui = timezone.localdate()
    prevoir(ab, ajouter_mois(max(debut, aujourdhui), PREVISION_MOIS) - timedelta(days=1), par=par,
            depuis=aujourdhui - DELAI_PASSE)
    return ab


@transaction.atomic
def prevoir(abonnement: Abonnement, jusqua: date, *, par=None, depuis: date | None = None) -> int:
    """Crée les numéros attendus jusqu'à `jusqua` qui manquent encore, à partir de `depuis` (défaut : `debut`) ou
    du dernier numéro prévu ; relancée, ne crée rien de plus."""
    ab = Abonnement.objects.select_for_update().get(pk=abonnement.pk)
    existants = set(ab.numeros.filter(hors_serie=False).values_list("date_prevue", flat=True))
    libelles = set(ab.numeros.values_list("libelle", flat=True))
    depart = _premier_rang_depuis(ab, depuis) if depuis else 0
    if existants:
        depart = max(depart, _premier_rang_depuis(ab, max(existants)))
    nouveaux = []
    for rang in range(depart, depart + NUMEROS_MAX):
        jour = _date(ab, rang)
        if jour > jusqua:
            break
        libelle = f"{jour:%d/%m/%Y}"
        if jour not in existants and libelle not in libelles:
            nouveaux.append(Numero(abonnement=ab, libelle=libelle, date_prevue=jour))
    Numero.objects.bulk_create(nouveaux)
    if nouveaux:
        journaliser("numeros_prevus", acteur=par, objet=ab, details=f"{len(nouveaux)} numéro(s) jusqu'au {jusqua:%d/%m/%Y}")
    return len(nouveaux)


def ajouter_hors_serie(abonnement: Abonnement, libelle: str, *, par) -> Numero:
    exiger_droit(par)
    libelle = " ".join((libelle or "").split())
    if not libelle:
        raise ServiceError("Donnez un libellé au hors-série.", code="libelle_requis")
    controler_longueur(libelle, Numero._meta.get_field("libelle").max_length, "Le libellé")
    try:
        with transaction.atomic():
            numero = Numero.objects.create(abonnement=abonnement, libelle=libelle, hors_serie=True)
    except IntegrityError:
        raise ServiceError(f"Le numéro « {libelle} » existe déjà.", code="numero_existe") from None
    journaliser("numero_ajoute", acteur=par, objet=abonnement, details=libelle)
    return numero


@transaction.atomic
def recevoir(numero: Numero, *, par, le: date | None = None, creer_exemplaire: bool) -> Numero:
    exiger_droit(par)
    numero = Numero.objects.select_for_update().select_related("abonnement__notice", "abonnement__site").get(pk=numero.pk)
    if numero.recu_le is not None:
        raise ServiceError(f"Le numéro « {numero.libelle} » est déjà reçu.", code="deja_recu")
    numero.recu_le = le or timezone.localdate()
    if creer_exemplaire:
        ab = numero.abonnement
        # La cote de l'exemplaire est le libellé du numéro (50 caractères au plus pour une cote).
        numero.exemplaire = ajouter_exemplaires(ab.notice, 1, site=ab.site, cote=numero.libelle[:50], par=par)[0]
    numero.save(update_fields=["recu_le", "exemplaire"])
    journaliser("numero_recu", acteur=par, objet=numero.abonnement, details=numero.libelle)
    return numero


def changer_actif(abonnement: Abonnement, actif: bool, *, par) -> Abonnement:
    exiger_droit(par)
    abonnement.actif = actif
    abonnement.save(update_fields=["actif"])
    journaliser("abonnement_modifie", acteur=par, objet=abonnement, details="actif" if actif else "suspendu")
    return abonnement
