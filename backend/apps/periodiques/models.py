"""Abonnements aux revues et bulletinage. Écritures par `services.py`."""

from django.conf import settings
from django.db import models


class Periodicite(models.TextChoices):
    HEBDOMADAIRE = "HEBDOMADAIRE", "Hebdomadaire"
    MENSUELLE = "MENSUELLE", "Mensuelle"
    BIMESTRIELLE = "BIMESTRIELLE", "Bimestrielle"
    TRIMESTRIELLE = "TRIMESTRIELLE", "Trimestrielle"
    SEMESTRIELLE = "SEMESTRIELLE", "Semestrielle"
    ANNUELLE = "ANNUELLE", "Annuelle"


# Intervalle entre deux numéros, en mois (l'hebdomadaire se compte en jours : 7).
MOIS_PAR_PERIODICITE = {
    Periodicite.MENSUELLE: 1, Periodicite.BIMESTRIELLE: 2, Periodicite.TRIMESTRIELLE: 3,
    Periodicite.SEMESTRIELLE: 6, Periodicite.ANNUELLE: 12,
}


class Abonnement(models.Model):
    notice = models.ForeignKey("catalogue.Notice", on_delete=models.PROTECT, related_name="abonnements")
    periodicite = models.CharField("périodicité", max_length=15, choices=Periodicite.choices)
    debut = models.DateField("premier numéro attendu le")
    fournisseur = models.CharField(max_length=200, blank=True)
    site = models.ForeignKey("catalogue.Site", on_delete=models.PROTECT, related_name="abonnements")
    actif = models.BooleanField(default=True)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["notice__titre", "pk"]

    def __str__(self):
        return f"{self.notice.titre} ({self.get_periodicite_display().lower()})"


class Numero(models.Model):
    abonnement = models.ForeignKey(Abonnement, on_delete=models.CASCADE, related_name="numeros")
    libelle = models.CharField("libellé", max_length=100)
    date_prevue = models.DateField(null=True, blank=True)  # vide pour un hors-série
    recu_le = models.DateField(null=True, blank=True)
    exemplaire = models.OneToOneField("catalogue.Exemplaire", on_delete=models.SET_NULL, null=True, blank=True, related_name="numero")
    hors_serie = models.BooleanField(default=False)

    class Meta:
        verbose_name = "numéro"
        ordering = ["date_prevue", "pk"]
        constraints = [models.UniqueConstraint(fields=["abonnement", "libelle"], name="numero_libelle_unique")]

    def __str__(self):
        return self.libelle
