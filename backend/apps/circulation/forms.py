from django import forms

from apps.catalogue.models import TypeDocument
from apps.comptes.models import Categorie

from .models import CATEGORIES_EMPRUNTEUSES


class RegleForm(forms.Form):
    categorie = forms.ChoiceField(label="Catégorie", choices=[(c.value, c.label) for c in CATEGORIES_EMPRUNTEUSES])
    type_document = forms.ChoiceField(label="Type de document", choices=[("", "Tous documents (règle générale)")] + list(TypeDocument.choices), required=False)
    max_prets = forms.IntegerField(label="Prêts simultanés")
    duree_jours = forms.IntegerField(label="Durée (jours)")
    renouvellements = forms.IntegerField(label="Renouvellements")
