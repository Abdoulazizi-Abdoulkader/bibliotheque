from django.urls import path

from . import views_public

app_name = "catalogue"

urlpatterns = [
    path("", views_public.recherche, name="recherche"),
    path("notice/<int:pk>/", views_public.notice, name="notice"),
]
