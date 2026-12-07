from django.urls import path

from . import views

app_name = "acquisitions_gestion"
urlpatterns = [
    path("", views.liste, name="liste"),
    path("<int:pk>/", views.suggestion, name="suggestion"),
]
