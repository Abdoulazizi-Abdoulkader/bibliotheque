from django.apps import AppConfig


class CatalogueConfig(AppConfig):
    name = "apps.catalogue"
    verbose_name = "Catalogue"

    def ready(self):
        from .signaux import exemplaires_en_rayon

        def noter(sender, exemplaires, **kwargs):
            from .recolement import noter_mouvements

            noter_mouvements(exemplaires)

        exemplaires_en_rayon.connect(noter, dispatch_uid="catalogue_recolement_mouvements", weak=False)
