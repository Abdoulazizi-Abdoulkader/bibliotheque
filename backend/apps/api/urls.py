from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from . import auth, views_catalogue, views_compte, views_services

app_name = "api"

urlpatterns = [
    path("auth/echange/", auth.echange, name="echange"),
    path("auth/rafraichir/", TokenRefreshView.as_view(), name="rafraichir"),
    path("auth/deconnexion/", auth.deconnexion, name="deconnexion"),
    path("catalogue/", views_catalogue.catalogue, name="catalogue"),
    path("notices/<int:pk>/", views_catalogue.notice, name="notice"),
    path("ressources/<int:pk>/acces/", views_catalogue.acces, name="acces"),
    path("fichiers/<str:jeton>/", views_catalogue.fichier, name="fichier"),
    path("moi/", views_compte.moi, name="moi"),
    path("prets/<int:pk>/renouveler/", views_compte.renouveler, name="renouveler"),
    path("notices/<int:pk>/reserver/", views_compte.reserver, name="reserver"),
    path("reservations/<int:pk>/annuler/", views_compte.annuler, name="annuler"),
    path("doublons/", views_services.doublons, name="doublons"),
]
