"""Droits du personnel de la bibliothèque.

**Un rôle ne confère jamais un pouvoir.** Ni une fonction transmise par l'ENT
(recteur, doyen…), ni `is_superuser` ne donnent `bibliothecaire` ou
`admin_bu` : seul un octroi local (`Habilitation`) compte. Le compte
d'amorçage reçoit `admin_bu` explicitement (`manage.py amorcer_admin`).
"""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db import transaction

from apps.common.journal import journaliser
from apps.common.services import ServiceError

from .models import Habilitation, Module


def a_habilitation(lecteur, *modules: str) -> bool:
    """Vrai si le lecteur, actif, détient au moins un des modules."""
    if not getattr(lecteur, "is_authenticated", False) or not lecteur.is_active:
        return False
    return Habilitation.objects.filter(lecteur=lecteur, module__in=modules).exists()


def _verifier(module: str, par) -> None:
    if module not in Module.values:
        raise ServiceError("Droit inconnu.", code="module_inconnu")
    if not a_habilitation(par, Module.ADMIN_BU):
        raise ServiceError("Seule l'administration de la bibliothèque attribue les droits.", code="interdit")


def octroyer(lecteur, module: str, *, par) -> Habilitation:
    _verifier(module, par)
    habilitation, cree = Habilitation.objects.get_or_create(
        lecteur=lecteur, module=module, defaults={"accorde_par": par}
    )
    if cree:
        journaliser("habilitation_octroyee", acteur=par, objet=lecteur, details=module)
    return habilitation


def retirer(lecteur, module: str, *, par) -> None:
    _verifier(module, par)
    with transaction.atomic():
        if module == Module.ADMIN_BU:
            # Verrouille les administrateurs pour que deux retraits simultanés
            # ne laissent pas la bibliothèque sans aucun administrateur.
            admins = list(
                Habilitation.objects.select_for_update()
                .filter(module=Module.ADMIN_BU, lecteur__is_active=True)
                .values_list("lecteur_id", flat=True)
            )
            if admins == [lecteur.pk]:
                raise ServiceError(
                    "Impossible de retirer le dernier administrateur de la bibliothèque.", code="dernier_admin"
                )
        supprimees, _ = Habilitation.objects.filter(lecteur=lecteur, module=module).delete()
    if supprimees:
        journaliser("habilitation_retiree", acteur=par, objet=lecteur, details=module)


def habilitation_requise(*modules: str):
    """Vue réservée : anonyme → page de connexion ; sans droit → 403."""

    def decorateur(vue):
        @wraps(vue)
        def enveloppe(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not a_habilitation(request.user, *modules):
                raise PermissionDenied
            return vue(request, *args, **kwargs)

        return enveloppe

    return decorateur
