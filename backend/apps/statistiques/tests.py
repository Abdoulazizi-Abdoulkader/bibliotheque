from datetime import date, datetime, timedelta
from io import BytesIO

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from apps.catalogue.models import ConsultationJournaliere, RessourceNumerique
from apps.circulation import services
from apps.circulation.models import Pret
from apps.circulation.tests.fabriques import agent, bibliothecaire, etudiant, ouvrage
from apps.statistiques import calculs, export

URL = reverse("statistiques:tableau")


def a_niamey(jour: date, heure=10) -> datetime:
    return timezone.make_aware(datetime(jour.year, jour.month, jour.day, heure))


class PeriodeTests(TestCase):
    def test_periode_academique(self):
        self.assertEqual(calculs.periode_par_defaut(date(2026, 12, 5)), (date(2026, 10, 1), date(2027, 9, 30)))
        self.assertEqual(calculs.periode_par_defaut(date(2026, 9, 15)), (date(2025, 10, 1), date(2026, 9, 30)))


class CalculsTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()

    def pret(self, lecteur, quand: date, rendu: date | None = None, echeance: date | None = None, notice_titre=None):
        n, (ex,) = ouvrage(**({"titre": notice_titre} if notice_titre else {}))
        p = services.preter(ex, lecteur, par=self.b)
        if rendu:
            services.rendre(ex, par=self.b)
        Pret.objects.filter(pk=p.pk).update(
            date_pret=a_niamey(quand), date_retour=a_niamey(rendu) if rendu else None, echeance=echeance or quand + timedelta(days=14)
        )
        return p

    def test_prets_par_mois_avec_zeros(self):
        e = etudiant()
        self.pret(e, date(2026, 10, 3), rendu=date(2026, 12, 1))
        self.pret(e, date(2026, 10, 20))
        s = calculs.calculer(date(2026, 10, 1), date(2026, 12, 31))
        self.assertEqual(s["prets_par_mois"], [
            {"mois": "2026-10", "prets": 2, "retours": 0},
            {"mois": "2026-11", "prets": 0, "retours": 0},
            {"mois": "2026-12", "prets": 0, "retours": 1},
        ])

    def test_par_categorie_et_entite_depuis_le_pret(self):
        e = etudiant(entite_code="FSA", entite_libelle="Faculté des sciences agronomiques")
        self.pret(e, date(2026, 10, 3))
        self.pret(agent(), date(2026, 10, 4))
        e.entite_libelle = "Autre faculté"
        e.save()
        s = calculs.calculer(date(2026, 10, 1), date(2026, 10, 31))
        self.assertEqual(dict((l["categorie"], l["prets"]) for l in s["prets_par_categorie"]), {"Étudiant": 1, "Enseignant": 1})
        self.assertEqual(dict((l["entite"], l["prets"]) for l in s["prets_par_entite"]),
                         {"Faculté des sciences agronomiques": 1, "Non renseignée": 1})

    def test_plus_empruntes_et_plus_consultes(self):
        e = etudiant()
        self.pret(e, date(2026, 10, 3), rendu=date(2026, 10, 5), notice_titre="Hydrologie")
        s = calculs.calculer(date(2026, 10, 1), date(2026, 10, 31))
        self.assertEqual(s["plus_empruntes"][0], {"titre": "Hydrologie", "prets": 1})
        n, _ = ouvrage(titre="Thèse numérique")
        r = RessourceNumerique.objects.create(notice=n, libelle="Texte", nature="LIEN", url="https://exemple.org/t")
        ConsultationJournaliere.objects.create(ressource=r, jour=date(2026, 10, 2), nombre=7)
        ConsultationJournaliere.objects.create(ressource=r, jour=date(2026, 9, 2), nombre=100)
        s = calculs.calculer(date(2026, 10, 1), date(2026, 10, 31))
        self.assertEqual(s["plus_consultes"][0], {"titre": "Thèse numérique", "document": "Texte", "consultations": 7})

    def test_taux_de_retard(self):
        e = etudiant()
        self.pret(e, date(2026, 10, 1), rendu=date(2026, 10, 10), echeance=date(2026, 10, 15))
        self.pret(e, date(2026, 10, 1), rendu=date(2026, 10, 20), echeance=date(2026, 10, 15))
        s = calculs.calculer(date(2026, 10, 1), date(2026, 10, 31))
        self.assertEqual(s["retards"], {"retours": 2, "rendus_en_retard": 1, "taux": 0.5})

    def test_reservations_fonds_lecteurs(self):
        e = etudiant()
        self.pret(e, date(2026, 10, 3))
        s = calculs.calculer(date(2025, 1, 1), date(2025, 1, 31))
        self.assertEqual(s["lecteurs_actifs"], 0)
        s = calculs.calculer(date(2026, 10, 1), date(2026, 10, 31))
        self.assertEqual(s["lecteurs_actifs"], 1)
        self.assertGreaterEqual(s["fonds"]["notices"], 1)
        self.assertIn("Prêté", dict((l["statut"], l["exemplaires"]) for l in s["fonds"]["exemplaires_par_statut"]))
        self.assertEqual(set(s["reservations"]), {"creees", "honorees", "expirees", "annulees"})

    def test_periode_vide(self):
        s = calculs.calculer(date(2020, 1, 1), date(2020, 1, 31))
        self.assertEqual(s["prets_par_mois"], [{"mois": "2020-01", "prets": 0, "retours": 0}])
        self.assertEqual(s["retards"], {"retours": 0, "rendus_en_retard": 0, "taux": 0.0})
        self.assertEqual((s["plus_empruntes"], s["prets_par_entite"]), ([], []))

    def test_export_excel(self):
        s = calculs.calculer(date(2026, 10, 1), date(2026, 10, 31))
        wb = load_workbook(BytesIO(export.classeur(s)))
        self.assertIn("Prêts par mois", wb.sheetnames)
        self.assertIn("Plus consultés", wb.sheetnames)
        self.assertEqual([c.value for c in wb["Prêts par mois"][1]], ["Mois", "Prêts", "Retours"])

    def test_export_neutralise_les_formules(self):
        n, (ex,) = ouvrage(titre="=HYPERLINK(\"http://x\")")
        services.preter(ex, etudiant(), par=bibliothecaire())
        debut, fin = calculs.periode_par_defaut()
        wb = load_workbook(BytesIO(export.classeur(calculs.calculer(debut, fin))))
        cellule = wb["Plus empruntés"]["A2"]
        self.assertEqual(cellule.data_type, "s")
        self.assertEqual(cellule.value, "=HYPERLINK(\"http://x\")")


class VueTests(TestCase):
    def test_reserve_au_personnel(self):
        self.client.force_login(etudiant())
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(URL).status_code, 302)

    def test_tableau_et_export(self):
        self.client.force_login(bibliothecaire())
        r = self.client.get(URL, {"debut": "2026-10-01", "fin": "2026-10-31"})
        self.assertContains(r, "Prêts par mois")
        self.assertContains(r, "01/10/2026")
        r = self.client.get(URL, {"debut": "2026-10-01", "fin": "2026-10-31", "format": "xlsx"})
        self.assertEqual(r["Content-Disposition"], 'attachment; filename="statistiques-2026-10-01-2026-10-31.xlsx"')

    def test_parametres_invalides(self):
        self.client.force_login(bibliothecaire())
        debut, fin = calculs.periode_par_defaut()
        for params in ({"debut": "hier"}, {"debut": "2026-12-01", "fin": "2026-01-01"}, {"debut": "1900-01-01", "fin": "2100-01-01"}):
            with self.subTest(params):
                r = self.client.get(URL, params)
                self.assertEqual(r.status_code, 200)
                self.assertEqual((r.context["debut"], r.context["fin"]), (debut, fin))
