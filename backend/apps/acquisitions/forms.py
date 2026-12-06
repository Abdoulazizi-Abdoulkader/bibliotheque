from django import forms

from apps.common.forms import FormulaireUDDM


class SuggestionForm(FormulaireUDDM):
    """Saisie seulement : les règles (longueurs, ISBN, limite) sont dans `services.suggerer`."""

    titre = forms.CharField(max_length=300, required=False)
    auteur = forms.CharField(max_length=200, required=False, help_text="« Nom, Prénom », si vous le connaissez.")
    editeur = forms.CharField(max_length=200, required=False, label="Éditeur")
    isbn = forms.CharField(max_length=20, required=False, label="ISBN", help_text="Facultatif.")
    motif = forms.CharField(
        max_length=500, required=False, widget=forms.Textarea(attrs={"rows": 3}),
        label="Pourquoi cet ouvrage ?", help_text="Cours, mémoire, recherche… La bibliothèque en tient compte.",
    )
