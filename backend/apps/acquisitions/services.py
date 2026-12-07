"""Suggestions d'achat : toutes les écritures. Le lecteur propose (5 ouvertes au plus), le personnel décide."""

from django.db import transaction
from django.utils import timezone

from apps.catalogue.isbn import isbn_valide, normaliser_isbn
from apps.catalogue.isbn_distant import vers_isbn13
from apps.catalogue.models import Notice
from apps.catalogue.services import controler_longueur, exiger_droit
from apps.circulation import notifications
from apps.common.journal import journaliser
from apps.common.services import ServiceError
from apps.comptes.models import Lecteur

from .models import MAX_OUVERTES, OUVERTES, StatutSuggestion as S, Suggestion

LIBELLES = {"titre": "Le titre", "auteur": "L'auteur", "editeur": "L'éditeur", "motif": "Le motif", "reponse": "La réponse"}


def _texte(valeur: str, champ: str) -> str:
    valeur = (valeur or "").strip()
    controler_longueur(valeur, Suggestion._meta.get_field(champ).max_length, LIBELLES[champ])
    return valeur


@transaction.atomic
def suggerer(lecteur, *, titre, auteur="", editeur="", isbn="", motif="") -> Suggestion:
    if not getattr(lecteur, "is_authenticated", False) or not lecteur.is_active:
        raise ServiceError("Connectez-vous pour proposer un achat.", code="interdit")
    valeurs = {"titre": _texte(titre, "titre"), "auteur": _texte(auteur, "auteur"), "editeur": _texte(editeur, "editeur"),
               "motif": _texte(motif, "motif")}
    if not valeurs["titre"]:
        raise ServiceError("Le titre est obligatoire.", code="titre_requis")
    isbn = normaliser_isbn(isbn)
    if isbn and not isbn_valide(isbn):
        raise ServiceError("ISBN invalide : vérifiez les chiffres saisis.", code="isbn_invalide")
    if isbn:
        existante = Notice.objects.filter(isbn__in={isbn, vers_isbn13(isbn)}).first()
        if existante:
            raise ServiceError(f"« {existante.titre} » est déjà au catalogue de la bibliothèque.", code="deja_au_catalogue")
    Lecteur.objects.select_for_update().get(pk=lecteur.pk)  # deux envois simultanés ne dépassent pas la limite
    if Suggestion.objects.filter(lecteur=lecteur, statut__in=OUVERTES).count() >= MAX_OUVERTES:
        raise ServiceError(
            f"Vous avez déjà {MAX_OUVERTES} suggestions en attente : attendez la réponse de la bibliothèque.", code="trop_de_suggestions"
        )
    s = Suggestion.objects.create(lecteur=lecteur, isbn=isbn, **valeurs)
    journaliser("suggestion_creee", acteur=lecteur, objet=s, details=s.titre[:200])
    return s


def _decider(s: Suggestion, statut: str, *, depuis, par, reponse: str, action: str, modele: str, notice=None) -> Suggestion:
    exiger_droit(par)
    reponse = _texte(reponse, "reponse")
    with transaction.atomic():
        s = Suggestion.objects.select_for_update().select_related("lecteur").get(pk=s.pk)
        if s.statut not in depuis:
            raise ServiceError("Cette suggestion a déjà été traitée.", code="suggestion_deja_traitee")
        s.statut, s.traitee_le, s.traitee_par = statut, timezone.now(), par
        if reponse:
            s.reponse = reponse
        if notice is not None:
            s.notice = notice
        s.save(update_fields=["statut", "traitee_le", "traitee_par", "reponse", "notice"])
        lecteur = s.lecteur
        journaliser(action, acteur=par, objet=s, details=f"{s.titre[:150]} — {lecteur.username if lecteur else 'lecteur anonymisé'}")
        if lecteur is not None:
            transaction.on_commit(lambda: notifications.envoyer(lecteur, modele, {"suggestion": s}, dossier="acquisitions"))
    return s


def accepter(s: Suggestion, *, par, reponse: str = "") -> Suggestion:
    return _decider(s, S.ACCEPTEE, depuis=(S.NOUVELLE,), par=par, reponse=reponse, action="suggestion_acceptee", modele="acceptee")


def refuser(s: Suggestion, motif: str, *, par) -> Suggestion:
    exiger_droit(par)
    if not (motif or "").strip():
        raise ServiceError("Le motif du refus est obligatoire : le lecteur le recevra.", code="motif_requis")
    return _decider(s, S.REFUSEE, depuis=OUVERTES, par=par, reponse=motif, action="suggestion_refusee", modele="refusee")


def marquer_arrivee(s: Suggestion, notice: Notice, *, par) -> Suggestion:
    return _decider(s, S.ARRIVEE, depuis=(S.ACCEPTEE,), par=par, reponse="", action="suggestion_arrivee", modele="arrivee", notice=notice)
