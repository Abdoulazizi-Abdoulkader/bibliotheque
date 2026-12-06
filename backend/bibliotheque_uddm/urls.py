from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("comptes/", include("apps.comptes.urls")),
    path("catalogue/", include("apps.catalogue.urls")),
    path("", include("apps.common.urls")),
]
