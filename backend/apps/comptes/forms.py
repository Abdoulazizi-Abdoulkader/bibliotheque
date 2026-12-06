from django import forms

from apps.common.forms import FormulaireUDDM

from .models import Lecteur, Module


class HabilitationForm(FormulaireUDDM):
    action = forms.ChoiceField(choices=[("octroyer", "Octroyer"), ("retirer", "Retirer")])
    lecteur = forms.ModelChoiceField(queryset=Lecteur.objects.all())
    module = forms.ChoiceField(choices=Module.choices)
