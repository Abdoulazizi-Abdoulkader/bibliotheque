from django.apps import AppConfig


class CirculationConfig(AppConfig):
    name = "apps.circulation"
    verbose_name = "Circulation"

    def ready(self):
        from apps.catalogue.signaux import exemplaires_en_rayon

        from .services import servir_la_file

        exemplaires_en_rayon.connect(servir_la_file, dispatch_uid="circulation_servir_la_file")
