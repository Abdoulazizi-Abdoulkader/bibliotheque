"""Admin Django du catalogue : CONSULTATION seulement.

Toute écriture passe par `services.py` (droits, journal, `texte_recherche`) : une notice modifiée
ici ne serait plus retrouvée par la recherche. On écrit depuis `/gestion/`.
"""

from django.contrib import admin

from .models import Exemplaire, Notice, NoticeAuteur, Site


class LectureSeule:
    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Site)
class SiteAdmin(LectureSeule, admin.ModelAdmin):
    list_display = ("code", "libelle", "actif")


class NoticeAuteurInline(LectureSeule, admin.TabularInline):
    model = NoticeAuteur
    extra = 0


@admin.register(Notice)
class NoticeAdmin(LectureSeule, admin.ModelAdmin):
    list_display = ("titre", "annee", "type_document", "isbn")
    search_fields = ("titre", "isbn")
    inlines = [NoticeAuteurInline]


@admin.register(Exemplaire)
class ExemplaireAdmin(LectureSeule, admin.ModelAdmin):
    list_display = ("code_barres", "notice", "site", "statut")
    list_filter = ("site", "statut")
    search_fields = ("code_barres",)
