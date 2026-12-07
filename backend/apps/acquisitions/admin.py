from django.contrib import admin

from .models import Suggestion


@admin.register(Suggestion)
class SuggestionAdmin(admin.ModelAdmin):
    """Lecture seule : les décisions passent par les services (journal, e-mail)."""

    list_display = ("titre", "statut", "creee_le", "traitee_le")
    list_filter = ("statut",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
