"""Crée (ou remet en état) le compte local d'administration de la bibliothèque.

Idempotente. Le compte reçoit `admin_bu` par un octroi explicite : être
superutilisateur ne suffit pas (voir `apps/comptes/habilitations.py`).
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.comptes.models import Categorie, Fournisseur, Habilitation, Lecteur, Module


class Command(BaseCommand):
    help = "Crée ou met à jour le compte local d'administration de la bibliothèque."

    def add_arguments(self, parser):
        parser.add_argument("--identifiant", required=True)
        parser.add_argument("--mot-de-passe", required=True, dest="mot_de_passe")

    @transaction.atomic
    def handle(self, *args, identifiant, mot_de_passe, **options):
        lecteur = Lecteur.objects.filter(fournisseur=Fournisseur.LOCAL, sub=identifiant).first()
        if lecteur is None:
            lecteur = Lecteur(fournisseur=Fournisseur.LOCAL, sub=identifiant)
        lecteur.categorie = Categorie.TECHNIQUE
        lecteur.nom_complet = lecteur.nom_complet or "Administration de la bibliothèque"
        lecteur.is_active = lecteur.is_staff = lecteur.is_superuser = True
        lecteur.set_password(mot_de_passe)
        lecteur.save()
        Habilitation.objects.get_or_create(lecteur=lecteur, module=Module.ADMIN_BU)
        self.stdout.write(self.style.SUCCESS(f"Compte d'administration prêt : {lecteur.username}"))
