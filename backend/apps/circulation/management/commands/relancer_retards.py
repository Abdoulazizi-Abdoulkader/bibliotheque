"""Cron quotidien (7 h) : rappel deux jours avant l'échéance, relances de retard."""

from django.core.management.base import BaseCommand

from apps.circulation import services

from ._jour import lire_jour


class Command(BaseCommand):
    help = "Envoie les rappels J-2 et les relances de retard (J+1 puis tous les 7 jours)."

    def add_arguments(self, parser):
        parser.add_argument("--jour", help="Jour simulé, AAAA-MM-JJ (essais).")

    def handle(self, *args, **options):
        bilan = services.relancer(lire_jour(options["jour"]))
        self.stdout.write(f"{bilan['rappels']} rappel(s), {bilan['retards']} relance(s) de retard.")
