"""La commande `donnees_demo` charge une démo cohérente et ne s'applique qu'à une base vide."""

from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from apps.catalogue.models import Notice, RessourceNumerique
from apps.circulation import regles
from apps.circulation.models import Pret, Reservation
from apps.comptes.models import Habilitation, Lecteur, Module
from apps.depots.models import Depot, StatutDepot


class DonneesDemoTests(TestCase):
    def charger(self):
        with self.captureOnCommitCallbacks(execute=True):
            call_command("donnees_demo", stdout=StringIO())

    def test_charge_une_demo_coherente(self):
        self.charger()
        self.assertEqual(Lecteur.objects.count(), 8)
        # Une cheffe à la tête (plus le compte technique), trois agents.
        self.assertEqual(sorted(Habilitation.objects.filter(module=Module.ADMIN_BU).values_list("lecteur__sub", flat=True)), ["admin", "chef"])
        self.assertEqual(Habilitation.objects.filter(module=Module.BIBLIOTHECAIRE).count(), 3)
        self.assertTrue(Lecteur.objects.get(sub="etudiant").check_password("demo-uddm"))
        self.assertGreaterEqual(Notice.objects.count(), 12)
        self.assertEqual(RessourceNumerique.objects.count(), 6)
        self.assertEqual(Pret.objects.filter(date_retour=None).count(), 6)
        self.assertEqual(Reservation.objects.count(), 1)
        self.assertEqual(sorted(Depot.objects.values_list("statut", flat=True)), [StatutDepot.SOUMIS, StatutDepot.VALIDE])
        # La recherche voit les notices créées (texte_recherche calculé par les services).
        self.assertTrue(Notice.objects.filter(texte_recherche__contains="hydrologie").exists())
        self.assertEqual(regles.motif_refus(Lecteur.objects.get(sub="etudiant2"), pour="emprunter"),
                         "Rendez d'abord les documents en retard.")
        self.assertIsNone(regles.motif_refus(Lecteur.objects.get(sub="etudiant"), pour="emprunter"))

    def test_refuse_un_catalogue_deja_rempli(self):
        self.charger()
        with self.assertRaisesMessage(CommandError, "pas vide"):
            call_command("donnees_demo", stdout=StringIO())

    @override_settings(DJANGO_ENV="prod")
    def test_refuse_la_production(self):
        with self.assertRaisesMessage(CommandError, "production"):
            call_command("donnees_demo", stdout=StringIO())
        self.assertFalse(Notice.objects.exists())
