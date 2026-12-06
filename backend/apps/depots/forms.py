from django import forms

from apps.common.forms import FormulaireUDDM

from .models import EMBARGOS_MOIS, Diffusion, Licence, TypeDepot

ATTESTATION_AUTEUR = (
    "Je certifie être l'auteur de ce travail et que le fichier déposé est la version définitive, "
    "validée par le jury, sans modification ultérieure."
)
ATTESTATION_DIFFUSION = (
    "J'autorise l'Université Dan Dicko Dankoulodo de Maradi à conserver ce travail et à le diffuser "
    "selon les choix ci-dessus (diffusion, licence, embargo), sans contrepartie."
)


def _decouper(texte: str) -> list[str]:
    """Une valeur par ligne ou séparée par « ; »."""
    return [m.strip() for m in (texte or "").replace("\n", ";").split(";") if m.strip()]


class DepotForm(FormulaireUDDM):
    """Saisie seulement : toutes les règles sont dans `services._valider`."""

    type_document = forms.ChoiceField(label="Type de travail", choices=TypeDepot.choices)
    titre = forms.CharField(max_length=300)
    sous_titre = forms.CharField(label="Sous-titre", max_length=300, required=False)
    resume = forms.CharField(label="Résumé", widget=forms.Textarea(attrs={"rows": 8}))
    mots_cles = forms.CharField(label="Mots-clés", help_text="De 1 à 10, séparés par « ; ».")
    langue = forms.CharField(max_length=30, initial="Français")
    date_soutenance = forms.DateField(label="Date de soutenance", widget=forms.DateInput(attrs={"type": "date"}))
    directeur = forms.CharField(label="Directeur ou directrice", max_length=200)
    co_auteurs = forms.CharField(label="Co-auteurs", required=False, help_text="3 au plus, séparés par « ; ».")
    fichier = forms.FileField(label="Fichier PDF", required=False)
    diffusion = forms.ChoiceField(
        choices=Diffusion.choices, initial=Diffusion.COMMUNAUTE, label="Diffusion du texte",
        help_text="Communauté UDDM : personnel et étudiants inscrits. La notice (titre, résumé) reste toujours visible.",
    )
    licence = forms.ChoiceField(choices=Licence.choices, initial=Licence.TOUS_DROITS,
                                help_text="Avec une licence Creative Commons, le texte peut être téléchargé.")
    embargo_mois = forms.TypedChoiceField(
        label="Embargo", coerce=int, initial=0,
        choices=[(m, "Aucun" if m == 0 else f"{m} mois") for m in EMBARGOS_MOIS],
        help_text="Pendant l'embargo, seule la notice est visible.",
    )
    motif_embargo = forms.CharField(label="Motif de l'embargo", max_length=300, required=False)
    attestation_auteur = forms.BooleanField(label=ATTESTATION_AUTEUR)
    attestation_diffusion = forms.BooleanField(label=ATTESTATION_DIFFUSION)

    def donnees(self) -> dict:
        d = {k: v for k, v in self.cleaned_data.items() if k not in ("fichier", "attestation_auteur", "attestation_diffusion")}
        d["mots_cles"] = _decouper(d["mots_cles"])
        d["co_auteurs"] = _decouper(d["co_auteurs"])
        return d

    @classmethod
    def depuis(cls, depot):
        initial = {f: getattr(depot, f) for f in ("type_document", "titre", "sous_titre", "resume", "langue", "date_soutenance",
                                                   "directeur", "diffusion", "licence", "embargo_mois", "motif_embargo")}
        initial["mots_cles"] = " ; ".join(depot.mots_cles)
        initial["co_auteurs"] = " ; ".join(depot.co_auteurs)
        return initial


class ValidationForm(FormulaireUDDM):
    """Ce que la BU peut corriger avant de valider (la diffusion seulement vers plus fermé : contrôlé par le service)."""

    titre = forms.CharField(max_length=300)
    sous_titre = forms.CharField(label="Sous-titre", max_length=300, required=False)
    resume = forms.CharField(label="Résumé", widget=forms.Textarea(attrs={"rows": 8}))
    mots_cles = forms.CharField(label="Mots-clés", help_text="Séparés par « ; ».")
    cote = forms.CharField(max_length=50, required=False)
    diffusion = forms.ChoiceField(choices=Diffusion.choices)
    version = forms.CharField(widget=forms.HiddenInput)

    @classmethod
    def depuis(cls, depot):
        return {"version": depot.modifie_le.isoformat(), "titre": depot.titre, "sous_titre": depot.sous_titre, "resume": depot.resume,
                "mots_cles": " ; ".join(depot.mots_cles), "diffusion": depot.diffusion}
