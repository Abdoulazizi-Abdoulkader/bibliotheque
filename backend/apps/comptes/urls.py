from django.urls import path

from . import views

app_name = "comptes"

urlpatterns = [
    path("connexion/", views.connexion, name="connexion"),
    path("connexion/locale/", views.ConnexionLocale.as_view(), name="connexion_locale"),
    path("deconnexion/", views.deconnexion, name="deconnexion"),
    path("oidc/<str:fournisseur>/", views.oidc_debut, name="oidc_debut"),
    path("oidc/<str:fournisseur>/retour/", views.oidc_retour, name="oidc_retour"),
    path("habilitations/", views.habilitations, name="habilitations"),
]
