"""Remplit, pour les prêts déjà enregistrés, les champs copiés du lecteur."""

from django.db import migrations


def remplir(apps, schema_editor):
    Pret = apps.get_model("circulation", "Pret")
    for pret in Pret.objects.select_related("lecteur").filter(categorie_lecteur=""):
        l = pret.lecteur
        pret.categorie_lecteur, pret.entite_code, pret.entite_libelle, pret.cycle = l.categorie, l.entite_code, l.entite_libelle, l.cycle
        pret.save(update_fields=["categorie_lecteur", "entite_code", "entite_libelle", "cycle"])


class Migration(migrations.Migration):
    dependencies = [("circulation", "0004_pret_copie_du_lecteur")]
    operations = [migrations.RunPython(remplir, migrations.RunPython.noop)]
