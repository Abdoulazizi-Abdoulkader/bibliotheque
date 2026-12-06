from django.contrib import admin

from .models import Exemplaire, Notice, NoticeAuteur, Site


@admin.register(Site)
class SiteAdmin(admin.ModelAdmin):
    list_display = ("code", "libelle", "actif")


class NoticeAuteurInline(admin.TabularInline):
    model = NoticeAuteur
    extra = 0


@admin.register(Notice)
class NoticeAdmin(admin.ModelAdmin):
    list_display = ("titre", "annee", "type_document", "isbn")
    search_fields = ("titre", "isbn")
    inlines = [NoticeAuteurInline]


@admin.register(Exemplaire)
class ExemplaireAdmin(admin.ModelAdmin):
    list_display = ("code_barres", "notice", "site", "statut")
    list_filter = ("site", "statut")
    search_fields = ("code_barres",)
    readonly_fields = ("notice", "code_barres", "site", "statut")
