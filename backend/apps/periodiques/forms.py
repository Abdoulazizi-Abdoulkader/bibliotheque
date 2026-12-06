from django import forms

from apps.common.forms import FormulaireUDDM

from apps.catalogue.models import Site

from .models import Periodicite


class AbonnementForm(FormulaireUDDM):
    notice = forms.IntegerField(min_value=1, label="Numéro de la notice (type « Revue »)")
    periodicite = forms.ChoiceField(choices=Periodicite.choices, label="Périodicité")
    debut = forms.DateField(label="Premier numéro attendu le", widget=forms.DateInput(attrs={"type": "date"}))
    site = forms.ModelChoiceField(queryset=Site.objects.filter(actif=True), label="Site de réception")
    fournisseur = forms.CharField(max_length=200, required=False)
