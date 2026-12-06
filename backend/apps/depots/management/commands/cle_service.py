"""Tire une clé pour une application de l'UDDM (ex. SysUDDM) qui appelle l'API de service."""

import hashlib
import secrets

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Crée une clé de service : la clé est affichée une seule fois, seule son empreinte va dans SERVICES_CLES."

    def add_arguments(self, parser):
        parser.add_argument("--nom", required=True, help="Nom du service, ex. sysuddm.")

    def handle(self, *args, nom, **options):
        cle = secrets.token_urlsafe(32)
        empreinte = hashlib.sha256(cle.encode()).hexdigest()
        self.stdout.write(f"Clé : {cle}")
        self.stdout.write("À donner au service (en-tête X-Cle-Service) ; elle ne sera plus affichée.")
        self.stdout.write("Ajouter à backend/.env (plusieurs services séparés par des virgules) :")
        self.stdout.write(f"SERVICES_CLES={nom}:{empreinte}")
