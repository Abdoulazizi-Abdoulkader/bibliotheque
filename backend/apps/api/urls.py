from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from . import auth

app_name = "api"

urlpatterns = [
    path("auth/echange/", auth.echange, name="echange"),
    path("auth/rafraichir/", TokenRefreshView.as_view(), name="rafraichir"),
    path("auth/deconnexion/", auth.deconnexion, name="deconnexion"),
]
