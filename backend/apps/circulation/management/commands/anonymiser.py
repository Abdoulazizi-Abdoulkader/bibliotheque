"""Cron quotidien (1 h) : durées de conservation des données personnelles."""

from django.core.management.base import BaseCommand

from apps.circulation import conservation

from ._jour import lire_jour


class Command(BaseCommand):
    help = "Anonymise les prêts rendus depuis 12 mois et purge réservations, suspensions et journal anciens."

    def add_arguments(self, parser):
        parser.add_argument("--jour", help="Jour simulé, AAAA-MM-JJ (essais).")

    def handle(self, *args, **options):
        b = conservation.anonymiser(lire_jour(options["jour"]))
        self.stdout.write(
            f"{b['prets']} prêt(s) et {b['reservations']} réservation(s) anonymisé(s), {b['suspensions']} suspension(s) "
            f"supprimée(s), {b['journal_supprime']} ligne(s) du journal supprimée(s), {b['ip_effacees']} adresse(s) IP effacée(s), {b['depots']} dépôt(s) refusé(s) ou retiré(s) supprimé(s)."
        )
