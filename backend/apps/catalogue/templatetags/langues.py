"""Langue d'un titre de notice dans une page en français (RGAA 8.7) : `lang` et, pour l'arabe, `dir="rtl"`."""

from django import template
from django.utils.html import format_html

register = template.Library()

CODES = {"arabe": "ar", "anglais": "en", "haoussa": "ha", "allemand": "de", "espagnol": "es"}
DROITE_A_GAUCHE = {"ar"}


@register.filter
def code_langue(langue) -> str:
    """« Arabe » → « ar » ; français ou langue inconnue → « » (la page est déjà en français)."""
    return CODES.get(str(langue or "").strip().lower(), "")


@register.filter
def sens_ecriture(langue) -> str:
    return "rtl" if code_langue(langue) in DROITE_A_GAUCHE else ""


@register.simple_tag
def attributs_langue(langue) -> str:
    """À placer dans la balise du titre : `<h1{% attributs_langue notice.langue %}>`."""
    code = code_langue(langue)
    if not code:
        return ""
    if sens_ecriture(langue):
        return format_html(' lang="{}" dir="rtl"', code)
    return format_html(' lang="{}"', code)
