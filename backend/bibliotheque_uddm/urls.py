from django.contrib import admin
from django.urls import include, path

from apps.comptes import views_mobile
from apps.depots import oai

urlpatterns = [
    path("admin/", admin.site.urls),
    path("comptes/", include("apps.comptes.urls")),
    path("auth/mobile/<str:fournisseur>/", views_mobile.mobile_debut, name="mobile_debut"),
    path("catalogue/", include("apps.catalogue.urls")),
    path("gestion/statistiques/", include("apps.statistiques.urls")),
    path("gestion/depots/", include("apps.depots.urls_gestion")),
    path("gestion/suggestions/", include("apps.acquisitions.urls_gestion")),
    path("gestion/periodiques/", include("apps.periodiques.urls")),
    path("gestion/", include("apps.catalogue.urls_gestion")),
    path("circulation/", include("apps.circulation.urls")),
    path("depots/", include("apps.depots.urls")),
    path("suggestions/", include("apps.acquisitions.urls")),
    path("oai/", oai.point_d_acces, name="oai"),
    path("api/v1/", include("apps.api.urls")),
    path("", include("apps.common.urls")),
]
