from django.urls import path

from . import views

urlpatterns = [
    path("", views.accueil, name="accueil"),
    path("confidentialite/", views.confidentialite, name="confidentialite"),
    path("accessibilite/", views.accessibilite, name="accessibilite"),
]
