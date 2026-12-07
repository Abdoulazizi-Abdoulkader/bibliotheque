from django.urls import path

from . import views_gestion

app_name = "gestion"

urlpatterns = [
    path("", views_gestion.accueil, name="accueil"),
    path("notices/nouvelle/", views_gestion.notice_nouvelle, name="notice_nouvelle"),
    path("notices/<int:pk>/", views_gestion.notice, name="notice"),
    path("notices/<int:pk>/modifier/", views_gestion.notice_modifier, name="notice_modifier"),
    path("notices/<int:pk>/ressources/ajouter/", views_gestion.ressource_ajouter, name="ressource_ajouter"),
    path("ressources/<int:pk>/", views_gestion.ressource, name="ressource"),
    path("sites/", views_gestion.sites, name="sites"),
    path("etiquettes.pdf", views_gestion.etiquettes, name="etiquettes"),
    path("export/", views_gestion.export, name="export"),
    path("recolements/", views_gestion.recolements, name="recolements"),
    path("recolements/<int:pk>/", views_gestion.recolement_detail, name="recolement"),
    path("recolements/<int:pk>/bilan.pdf", views_gestion.recolement_pdf, name="recolement_pdf"),
    path("import/", views_gestion.import_catalogue, name="import"),
    path("import/modele.xlsx", views_gestion.import_modele, name="import_modele"),
]
