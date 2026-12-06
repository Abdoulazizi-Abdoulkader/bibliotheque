from django.urls import path

from . import views_gestion

app_name = "gestion"

urlpatterns = [
    path("", views_gestion.accueil, name="accueil"),
    path("notices/nouvelle/", views_gestion.notice_nouvelle, name="notice_nouvelle"),
    path("notices/<int:pk>/", views_gestion.notice, name="notice"),
    path("notices/<int:pk>/modifier/", views_gestion.notice_modifier, name="notice_modifier"),
    path("sites/", views_gestion.sites, name="sites"),
    path("etiquettes.pdf", views_gestion.etiquettes, name="etiquettes"),
    path("import/", views_gestion.import_catalogue, name="import"),
    path("import/modele.xlsx", views_gestion.import_modele, name="import_modele"),
]
