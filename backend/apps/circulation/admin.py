"""Admin Django en lecture seule : les écritures passent par les services (journal, statuts)."""

from django.contrib import admin

from apps.catalogue.admin import LectureSeule

from .models import Pret, RegleCirculation, Reservation, Suspension


@admin.register(RegleCirculation)
class RegleAdmin(LectureSeule, admin.ModelAdmin):
    list_display = ("categorie", "type_document", "max_prets", "duree_jours", "renouvellements")


@admin.register(Pret)
class PretAdmin(LectureSeule, admin.ModelAdmin):
    list_display = ("exemplaire", "lecteur", "date_pret", "echeance", "date_retour")
    list_select_related = ("exemplaire", "lecteur")


@admin.register(Reservation)
class ReservationAdmin(LectureSeule, admin.ModelAdmin):
    list_display = ("notice", "lecteur", "statut", "creee_le", "expire_le")


@admin.register(Suspension)
class SuspensionAdmin(LectureSeule, admin.ModelAdmin):
    list_display = ("lecteur", "debut", "fin", "levee_le")
