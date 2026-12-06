from django import forms

from .models import Lecteur, Module


class HabilitationForm(forms.Form):
    action = forms.ChoiceField(choices=[("octroyer", "Octroyer"), ("retirer", "Retirer")])
    lecteur = forms.ModelChoiceField(queryset=Lecteur.objects.all())
    module = forms.ChoiceField(choices=Module.choices)
