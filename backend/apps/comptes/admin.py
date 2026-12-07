from django.contrib import admin

from .models import Lecteur


@admin.register(Lecteur)
class LecteurAdmin(admin.ModelAdmin):
    list_display = ("username", "nom_complet", "categorie", "inscrit_annee_courante", "is_active")
    list_filter = ("fournisseur", "categorie", "is_active")
    search_fields = ("sub", "nom_complet", "email")
    readonly_fields = ("fournisseur", "sub", "username", "derniere_synchro", "last_login", "date_joined")
    exclude = ("password", "user_permissions", "groups")
