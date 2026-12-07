"""Adresses absolues de la bibliothèque (lot 8).

En production, `SITE_URL` (`https://bibliotheque.uddm.edu.ne`) fait foi : derrière le proxy d'o2switch, le schéma de la
requête peut arriver en `http`, et une adresse de retour OIDC fausse d'un seul caractère est refusée par le fournisseur.
"""

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def absolue(request, chemin: str) -> str:
    """`SITE_URL + chemin` si `SITE_URL` est réglé (schéma et hôte de la requête ignorés), sinon l'adresse de la requête."""
    base = (getattr(settings, "SITE_URL", "") or "").rstrip("/")
    if base:
        return base + chemin
    if request is None:
        raise ImproperlyConfigured("SITE_URL n'est pas réglé.")
    return request.build_absolute_uri(chemin)
