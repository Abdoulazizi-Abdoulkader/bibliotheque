"""E-mails aux lecteurs. Règle : **rien n'y lève**.

Un retour, une mise de côté ou une relance ne doit jamais échouer parce qu'un
e-mail n'a pas pu partir. Sans adresse, rien n'est envoyé.

Gabarit `<dossier>/emails/<modele>.txt` (`circulation` par défaut, `depots` pour les dépôts) : la première ligne est l'objet, le reste le corps.
"""

import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.template.loader import render_to_string

logger = logging.getLogger("bibliotheque.notifications")


def envoyer(lecteur, modele: str, contexte: dict, *, dossier: str = "circulation") -> bool:
    """Envoie l'e-mail `modele` au lecteur ; renvoie True s'il est parti."""
    adresse = (getattr(lecteur, "email", "") or "").strip()
    if not adresse:
        logger.info("Pas d'adresse pour %s : e-mail « %s » non envoyé", getattr(lecteur, "username", "?"), modele)
        return False
    try:
        texte = render_to_string(f"{dossier}/emails/{modele}.txt", {"lecteur": lecteur, **contexte})
        objet, _, corps = texte.strip().partition("\n")
        EmailMessage(objet.strip(), corps.strip() + "\n", settings.DEFAULT_FROM_EMAIL, [adresse]).send()
    except Exception:  # noqa: BLE001 — un e-mail ne casse jamais l'action
        logger.warning("E-mail « %s » à %s non envoyé", modele, lecteur.username, exc_info=True)
        return False
    return True
