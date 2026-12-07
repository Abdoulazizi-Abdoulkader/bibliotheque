from django import template
from django.utils.html import format_html

from ..selectors import etat_reservation

register = template.Library()


@register.inclusion_tag("circulation/_reserver.html", takes_context=True)
def bloc_reservation(context, notice):
    """Bouton « Réserver » de la page notice, ou la réservation en cours, ou la raison du refus."""
    request = context["request"]
    return {"notice": notice, "user": request.user, "request": request, **etat_reservation(notice, request.user)}


@register.filter
def rang(n):
    """1 → « 1<sup>er</sup> », 2 → « 2<sup>e</sup> » (balises sûres, nombre seul échappé)."""
    return format_html("{}<sup>{}</sup>", int(n), "er" if int(n) == 1 else "e")
