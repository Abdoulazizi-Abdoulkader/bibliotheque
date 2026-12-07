from django.conf import settings
from django.db import models


class JournalActivite(models.Model):
    """Qui a fait quoi, sur quel objet. Écrit par `apps.common.journal.journaliser`."""

    horodatage = models.DateTimeField(auto_now_add=True, db_index=True)
    acteur = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    action = models.CharField(max_length=50, db_index=True)
    objet_type = models.CharField(max_length=100, blank=True)
    objet_id = models.CharField(max_length=64, blank=True)
    details = models.CharField(max_length=500, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-horodatage"]
        verbose_name = "ligne du journal"
        verbose_name_plural = "journal d'activité"

    def __str__(self):
        return f"{self.horodatage:%d/%m/%Y %H:%M} — {self.action}"
