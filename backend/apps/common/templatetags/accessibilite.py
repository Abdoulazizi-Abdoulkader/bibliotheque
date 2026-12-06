from django import template

register = template.Library()


@register.filter
def a_des_champs_obligatoires(formulaire) -> bool:
    """Vrai si le formulaire a au moins un champ visible obligatoire (pour la phrase de l'astérisque)."""
    return any(champ.field.required and not champ.is_hidden for champ in formulaire or [])
