from django.urls import path

from . import views_compte, views_guichet, views_regles

app_name = "circulation"

urlpatterns = [
    path("guichet/", views_guichet.guichet_vue, name="guichet"),
    path("compte/", views_compte.compte, name="compte"),
    path("reserver/<int:pk>/", views_compte.reserver, name="reserver"),
    path("regles/", views_regles.regles, name="regles"),
    path("fermetures/", views_regles.fermetures, name="fermetures"),
]
