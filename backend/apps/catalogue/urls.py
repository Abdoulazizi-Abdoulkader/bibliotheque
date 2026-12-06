from django.urls import path

from . import views_lecture, views_public

app_name = "catalogue"

urlpatterns = [
    path("", views_public.recherche, name="recherche"),
    path("notice/<int:pk>/", views_public.notice, name="notice"),
    path("ressource/<int:pk>/fichier", views_lecture.fichier, name="fichier"),
    path("ressource/<int:pk>/telecharger", views_lecture.telecharger, name="telecharger"),
    path("ressource/<int:pk>/lire", views_lecture.liseuse, name="liseuse"),
]
