"""Journal d'activité. Règle : **rien n'y lève**.

Une action réussie (un prêt, une connexion) ne doit jamais échouer parce que
sa trace n'a pas pu s'écrire. L'écriture se fait dans un point de sauvegarde,
pour qu'un échec n'invalide pas la transaction de l'appelant.
"""

import logging

from django.db import transaction

from .models import JournalActivite

logger = logging.getLogger("bibliotheque.journal")


def journaliser(action: str, *, acteur=None, objet=None, details: str = "", request=None) -> None:
    try:
        with transaction.atomic():
            JournalActivite.objects.create(
                action=action[:50],
                acteur=acteur if getattr(acteur, "pk", None) else None,
                objet_type=objet._meta.label if objet is not None else "",
                objet_id=str(objet.pk) if objet is not None else "",
                details=details[:500],
                ip=(request.META.get("REMOTE_ADDR") or None) if request is not None else None,
            )
    except Exception:  # noqa: BLE001 — le journal ne casse jamais l'action
        logger.exception("Écriture du journal impossible (action=%s)", action)
