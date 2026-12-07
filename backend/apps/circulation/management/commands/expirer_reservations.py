"""Cron quotidien (0 h 30) : les mises de côté non retirées passent au lecteur suivant."""

from django.core.management.base import BaseCommand

from apps.circulation import services

from ._jour import lire_jour


class Command(BaseCommand):
    help = "Expire les réservations mises de côté depuis plus de 3 jours et passe l'exemplaire au suivant."

    def add_arguments(self, parser):
        parser.add_argument("--jour", help="Jour simulé, AAAA-MM-JJ (essais).")

    def handle(self, *args, **options):
        nombre = services.expirer_reservations(lire_jour(options["jour"]))
        self.stdout.write(f"{nombre} réservation(s) expirée(s).")
