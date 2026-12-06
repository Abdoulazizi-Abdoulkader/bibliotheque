from django.urls import path

from . import views_regles

app_name = "circulation"

urlpatterns = [
    path("regles/", views_regles.regles, name="regles"),
]
