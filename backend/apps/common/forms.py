from django import forms


class FormulaireUDDM(forms.Form):
    """Base des formulaires web : la classe `requis` sur le conteneur d'un champ obligatoire affiche un astérisque
    après l'étiquette (`.requis > label::after`, RGAA 11.10)."""

    required_css_class = "requis"
