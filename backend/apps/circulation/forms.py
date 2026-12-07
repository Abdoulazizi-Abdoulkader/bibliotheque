from django import forms

from apps.common.forms import FormulaireUDDM

from apps.catalogue.models import TypeDocument
from apps.comptes.models import Categorie

from .models import CATEGORIES_EMPRUNTEUSES


class RegleForm(FormulaireUDDM):
    categorie = forms.ChoiceField(label="Catégorie", choices=[(c.value, c.label) for c in CATEGORIES_EMPRUNTEUSES])
    type_document = forms.ChoiceField(label="Type de document", choices=[("", "Tous documents (règle générale)")] + list(TypeDocument.choices), required=False)
    max_prets = forms.IntegerField(label="Prêts simultanés")
    duree_jours = forms.IntegerField(label="Durée (jours)")
    renouvellements = forms.IntegerField(label="Renouvellements")


class FermetureForm(FormulaireUDDM):
    debut = forms.DateField(label="Du", widget=forms.DateInput(attrs={"type": "date"}))
    fin = forms.DateField(label="Au (inclus)", widget=forms.DateInput(attrs={"type": "date"}))
    motif = forms.CharField(label="Motif", max_length=150)
