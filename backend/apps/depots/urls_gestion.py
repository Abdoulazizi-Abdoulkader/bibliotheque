from django.urls import path

from . import views_gestion

app_name = "depots_gestion"
urlpatterns = [
    path("", views_gestion.liste, name="liste"),
    path("<int:pk>/", views_gestion.depot, name="depot"),
]
