"""Admin des dépôts en lecture seule : toute écriture passe par les services (journal, fichiers, notice)."""

from django.contrib import admin

from apps.catalogue.admin import LectureSeule

from .models import Depot


@admin.register(Depot)
class DepotAdmin(LectureSeule, admin.ModelAdmin):
    list_display = ("titre", "type_document", "statut", "cree_le")
    list_filter = ("statut", "type_document")
    exclude = ("fichier",)
