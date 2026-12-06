from django.urls import path

from . import views

app_name = "depots"
urlpatterns = [
    path("", views.mes_depots, name="mes_depots"),
    path("nouveau/", views.nouveau, name="nouveau"),
    path("<int:pk>/", views.depot, name="depot"),
    path("<int:pk>/fichier", views.fichier, name="fichier"),
]
