from django.db import migrations


def creer_bu_centrale(apps, schema_editor):
    Site = apps.get_model("catalogue", "Site")
    Site.objects.get_or_create(code="BUC", defaults={"libelle": "BU centrale"})


class Migration(migrations.Migration):
    dependencies = [("catalogue", "0001_initial")]

    operations = [migrations.RunPython(creer_bu_centrale, migrations.RunPython.noop)]
