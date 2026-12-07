"""Suggestions d'achat : un lecteur propose un titre, la BU décide. Écritures par `services.py`."""

from django.conf import settings
from django.db import models


class StatutSuggestion(models.TextChoices):
    NOUVELLE = "NOUVELLE", "Nouvelle"
    ACCEPTEE = "ACCEPTEE", "Acceptée (commandée)"
    REFUSEE = "REFUSEE", "Refusée"
    ARRIVEE = "ARRIVEE", "Arrivée"


OUVERTES = (StatutSuggestion.NOUVELLE, StatutSuggestion.ACCEPTEE)
MAX_OUVERTES = 5


class Suggestion(models.Model):
    # NULL : anonymisée (12 mois après la décision, `circulation.conservation.anonymiser`) ou lecteur supprimé.
    lecteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="suggestions")
    titre = models.CharField(max_length=300)
    auteur = models.CharField(max_length=200, blank=True)
    editeur = models.CharField("éditeur", max_length=200, blank=True)
    isbn = models.CharField("ISBN", max_length=13, blank=True)
    motif = models.CharField(max_length=500, blank=True)
    statut = models.CharField(max_length=10, choices=StatutSuggestion.choices, default=StatutSuggestion.NOUVELLE)
    reponse = models.CharField("réponse de la bibliothèque", max_length=500, blank=True)
    notice = models.ForeignKey("catalogue.Notice", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    creee_le = models.DateTimeField(auto_now_add=True)
    traitee_le = models.DateTimeField(null=True, blank=True)
    traitee_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        verbose_name = "suggestion d'achat"
        ordering = ["-creee_le", "-pk"]

    def __str__(self):
        return self.titre

    @property
    def ouverte(self) -> bool:
        return self.statut in OUVERTES
