"""Contrôle après déploiement : ce qu'une mise en ligne ratée laisse d'ordinaire derrière elle.

Une ligne par point (`  ok` ou `ÉCHEC … : cause`) ; code de sortie 1 s'il y a au moins un échec.
"""

import uuid
from pathlib import Path

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from apps.comptes.models import Habilitation, Module

DELAI_FOURNISSEUR = 10


def _production():
    if getattr(settings, "DJANGO_ENV", "") != "prod":
        return f"DJANGO_ENV vaut « {getattr(settings, 'DJANGO_ENV', '')} »"
    if settings.DEBUG:
        return "DEBUG est vrai"


def _moteur():
    moteur = settings.DATABASES["default"]["ENGINE"]
    if moteur != "django.db.backends.mysql":
        return f"moteur {moteur}"


def _migrations():
    executeur = MigrationExecutor(connection)
    plan = executeur.migration_plan(executeur.loader.graph.leaf_nodes())
    if plan:
        return f"{len(plan)} migration(s) en attente (python manage.py migrate)"


def _dossiers():
    for nom in ("PROTEGE_ROOT", "MEDIA_ROOT"):
        dossier = Path(getattr(settings, nom))
        if not dossier.is_dir():
            return f"{nom} ({dossier}) n'existe pas"
        temoin = dossier / f".controle-{uuid.uuid4().hex}"
        try:
            temoin.write_bytes(b"")
            temoin.unlink()
        except OSError as e:
            return f"{nom} ({dossier}) n'est pas accessible en écriture : {e.strerror}"


def _fournisseur(config):
    session = requests.Session()
    session.trust_env = False
    try:
        r = session.get(config["metadata"], timeout=DELAI_FOURNISSEUR)
    except requests.RequestException as e:
        return f"{config['metadata']} injoignable ({e.__class__.__name__})"
    if r.status_code != 200:
        return f"{config['metadata']} répond {r.status_code}"


def _admin_bu():
    if not Habilitation.objects.filter(module=Module.ADMIN_BU, lecteur__is_active=True).exists():
        return "aucun (python manage.py amorcer_admin)"


def _courriel():
    if settings.EMAIL_HOST in ("", "localhost", "127.0.0.1"):
        return f"EMAIL_HOST vaut « {settings.EMAIL_HOST} »"
    if not settings.DEFAULT_FROM_EMAIL:
        return "DEFAULT_FROM_EMAIL n'est pas posé"


class Command(BaseCommand):
    help = "Contrôle d'une installation de production (à lancer sur le serveur après chaque mise en ligne)."

    def add_arguments(self, parser):
        parser.add_argument("--sans-reseau", action="store_true", help="Ne pas interroger les fournisseurs OIDC.")

    def handle(self, *args, sans_reseau=False, **options):
        points = [
            ("réglages de production", _production),
            ("base MariaDB", _moteur),
            ("migrations appliquées", _migrations),
            ("dossiers des documents et des couvertures", _dossiers),
        ]
        if not sans_reseau:
            for nom, config in settings.OIDC_FOURNISSEURS.items():
                if config.get("client_id"):
                    points.append((f"fournisseur {nom}", lambda c=config: _fournisseur(c)))
        points += [("compte admin_bu actif", _admin_bu), ("envoi des e-mails", _courriel)]

        echecs = 0
        for libelle, controle in points:
            try:
                cause = controle()
            except Exception as e:  # un contrôle qui plante est un échec, pas une trace
                cause = f"{e.__class__.__name__} : {e}"
            if cause:
                echecs += 1
                self.stdout.write(f"ÉCHEC {libelle} : {cause}")
            else:
                self.stdout.write(f"  ok  {libelle}")
        if echecs:
            raise CommandError(f"{echecs} contrôle(s) en échec.")
