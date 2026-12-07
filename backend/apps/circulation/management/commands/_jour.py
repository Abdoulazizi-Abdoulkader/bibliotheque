from datetime import date

from django.core.management.base import CommandError


def lire_jour(texte):
    """`--jour AAAA-MM-JJ` (essais) ; None = aujourd'hui."""
    if not texte:
        return None
    try:
        return date.fromisoformat(texte)
    except ValueError:
        raise CommandError(f"Date invalide : « {texte} » (attendu AAAA-MM-JJ).") from None
