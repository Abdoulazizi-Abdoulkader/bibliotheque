from django import forms

from .isbn import isbn_valide, normaliser_isbn
from .models import Exemplaire, Site, TypeDocument
from .services import NOMBRE_MAX_EXEMPLAIRES, STATUTS_GESTION


def _lignes(texte: str) -> list[str]:
    return [l.strip() for l in (texte or "").splitlines() if l.strip()]


class NoticeForm(forms.Form):
    titre = forms.CharField(max_length=300)
    sous_titre = forms.CharField(max_length=300, required=False, label="Sous-titre")
    auteurs = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 3}), required=False,
        help_text="Un auteur par ligne, sous la forme « Nom, Prénom ».",
    )
    editeur = forms.CharField(max_length=200, required=False, label="Éditeur")
    annee = forms.IntegerField(required=False, label="Année")
    isbn = forms.CharField(max_length=20, required=False, label="ISBN")
    langue = forms.CharField(max_length=30, initial="Français")
    type_document = forms.ChoiceField(choices=TypeDocument.choices, initial=TypeDocument.LIVRE, label="Type de document")
    cote = forms.CharField(max_length=50, required=False)
    sujets = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), required=False, help_text="Un sujet par ligne.")
    resume = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), required=False, label="Résumé")
    couverture = forms.ImageField(required=False)

    def clean_isbn(self):
        isbn = normaliser_isbn(self.cleaned_data.get("isbn", ""))
        if isbn and not isbn_valide(isbn):
            raise forms.ValidationError("ISBN invalide.")
        return isbn

    def donnees_notice(self) -> dict:
        d = {k: v for k, v in self.cleaned_data.items() if k not in ("auteurs", "sujets", "couverture")}
        if self.cleaned_data.get("couverture"):
            d["couverture"] = self.cleaned_data["couverture"]
        return {k: v for k, v in d.items() if k in NoticeForm.base_fields}

    def auteurs_saisis(self) -> list[str]:
        return _lignes(self.cleaned_data.get("auteurs"))

    def sujets_saisis(self) -> list[str]:
        return _lignes(self.cleaned_data.get("sujets"))


class SaisieRapideForm(NoticeForm):
    nombre_exemplaires = forms.IntegerField(min_value=0, max_value=NOMBRE_MAX_EXEMPLAIRES, initial=1, label="Nombre d'exemplaires")
    site = forms.ModelChoiceField(queryset=Site.objects.all(), required=False, label="Site des exemplaires")
    cote_exemplaires = forms.CharField(max_length=50, required=False, label="Cote des exemplaires", help_text="Laisser vide pour reprendre la cote de la notice.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["site"].initial = Site.objects.filter(code="BUC").values_list("pk", flat=True).first()

    def clean(self):
        donnees = super().clean()
        if donnees.get("nombre_exemplaires") and not donnees.get("site"):
            self.add_error("site", "Choisissez le site des exemplaires.")
        return donnees


class AjoutExemplairesForm(forms.Form):
    nombre = forms.IntegerField(min_value=1, max_value=NOMBRE_MAX_EXEMPLAIRES, initial=1)
    site = forms.ModelChoiceField(queryset=Site.objects.filter(actif=True))
    cote = forms.CharField(max_length=50, required=False)


class StatutForm(forms.Form):
    exemplaire = forms.ModelChoiceField(queryset=Exemplaire.objects.none(), widget=forms.HiddenInput)
    statut = forms.ChoiceField(choices=[(s.value, s.label) for s in STATUTS_GESTION])
    motif = forms.CharField(max_length=150, required=False)

    def __init__(self, *args, notice, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["exemplaire"].queryset = notice.exemplaires.all()


class SiteForm(forms.Form):
    code = forms.CharField(max_length=10)
    libelle = forms.CharField(max_length=150, label="Libellé")
