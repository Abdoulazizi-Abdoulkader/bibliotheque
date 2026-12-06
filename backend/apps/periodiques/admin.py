from django.contrib import admin

from .models import Abonnement


@admin.register(Abonnement)
class AbonnementAdmin(admin.ModelAdmin):
    """Lecture seule : les écritures passent par les services (journal, exemplaires)."""

    list_display = ("notice", "periodicite", "site", "actif")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
