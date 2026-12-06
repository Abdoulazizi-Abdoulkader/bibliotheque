"""Règles par défaut de la conception : étudiant 3 / 14 j / 1 ; personnel 5 / 30 j / 2."""

from django.db import migrations

REGLES = [
    ("ETUDIANT", 3, 14, 1),
    ("ENSEIGNANT", 5, 30, 2),
    ("PAT", 5, 30, 2),
]


def creer(apps, schema_editor):
    RegleCirculation = apps.get_model("circulation", "RegleCirculation")
    for categorie, max_prets, duree, renouvellements in REGLES:
        RegleCirculation.objects.get_or_create(
            categorie=categorie,
            type_document="",
            defaults={"max_prets": max_prets, "duree_jours": duree, "renouvellements": renouvellements},
        )


class Migration(migrations.Migration):
    dependencies = [("circulation", "0001_initial")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
