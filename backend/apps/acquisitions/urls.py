from django.urls import path

from . import views

app_name = "acquisitions"
urlpatterns = [path("", views.suggerer, name="suggerer")]
