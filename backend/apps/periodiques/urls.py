from django.urls import path

from . import views

app_name = "periodiques"
urlpatterns = [
    path("", views.liste, name="liste"),
    path("<int:pk>/", views.abonnement, name="abonnement"),
    path("reclamations/", views.retards, name="retards"),
]
