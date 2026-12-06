import re
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.circulation import services
from apps.circulation.models import Pret, Reservation, StatutReservation, Suspension
from apps.circulation.tests.fabriques import agent, aujourdhui, bibliothecaire, etudiant, ouvrage


class CompteTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()
        self.e = etudiant(nom_complet="Aïcha Issa", sub="UDDM26001")
        self.api = APIClient()
        self.api.force_authenticate(user=self.e)
        self.notice, (self.ex,) = ouvrage(titre="Hydrologie")
        self.pret = services.preter(self.ex, self.e, par=self.b)

    def post(self, nom, pk):
        return self.api.post(reverse(f"api:{nom}", args=[pk]))

    def test_anonyme_401(self):
        self.api.force_authenticate(user=None)
        self.assertEqual(self.api.get(reverse("api:moi")).status_code, 401)

    def test_moi(self):
        autre, (x,) = ouvrage(titre="Agronomie")
        services.preter(x, agent(), par=self.b)
        services.reserver(autre, self.e, par=self.e)
        Pret.objects.filter(pk=self.pret.pk).update(echeance=aujourdhui() - timedelta(days=2))
        r = self.api.get(reverse("api:moi"))
        self.assertEqual(r.status_code, 200)
        m = r.json()
        self.assertEqual((m["nom"], m["matricule"], m["categorie"], m["max_prets"]), ("Aïcha Issa", "UDDM26001", "ETUDIANT", 3))
        self.assertEqual(m["motif_refus"], "Rendez d'abord les documents en retard.")
        (p,) = m["prets"]
        self.assertEqual((p["id"], p["titre"], p["jours_de_retard"], p["renouvelable"]), (self.pret.pk, "Hydrologie", 2, False))
        self.assertEqual(p["echeance"], (aujourdhui() - timedelta(days=2)).isoformat())
        (res,) = m["reservations"]
        self.assertEqual((res["titre"], res["statut"], res["rang"]), ("Agronomie", "EN_ATTENTE", 1))
        self.assertEqual(m["historique"], [])

    def test_moi_suspension(self):
        Suspension.objects.create(lecteur=self.e, debut=aujourdhui(), fin=aujourdhui() + timedelta(days=3), motif="Retard")
        m = self.api.get(reverse("api:moi")).json()
        self.assertEqual(m["suspendu_jusqua"], (aujourdhui() + timedelta(days=3)).isoformat())

    def test_renouveler(self):
        r = self.post("renouveler", self.pret.pk)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["renouvellements"], 1)
        r = self.post("renouveler", self.pret.pk)
        self.assertEqual((r.status_code, r.json()["code"]), (400, "renouvellements_epuises"))
        self.assertEqual(r.json()["detail"], "Nombre de renouvellements atteint.")

    def test_reserver_et_erreurs_metier(self):
        dispo, _ = ouvrage()
        r = self.post("reserver", dispo.pk)
        self.assertEqual((r.status_code, r.json()["code"]), (400, "exemplaire_disponible"))
        autre, (x,) = ouvrage()
        services.preter(x, agent(), par=self.b)
        r = self.post("reserver", autre.pk)
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.json()["statut"], r.json()["rang"]), ("EN_ATTENTE", 1))
        refuse = etudiant(inscrit=False)
        self.api.force_authenticate(user=refuse)
        r = self.post("reserver", autre.pk)
        self.assertEqual((r.json()["code"], r.json()["detail"]), ("lecteur_refuse", "Inscription à l'année courante requise."))
        self.assertEqual(self.post("reserver", 999999).status_code, 404)

    def test_annuler(self):
        autre, (x,) = ouvrage()
        services.preter(x, agent(), par=self.b)
        res = services.reserver(autre, self.e, par=self.e)
        r = self.post("annuler", res.pk)
        self.assertEqual((r.status_code, r.json()["statut"]), (200, "ANNULEE"))
        self.assertEqual(self.post("annuler", res.pk).status_code, 404)

    def test_objets_d_autrui_404(self):
        autre_lecteur = agent()
        _, (x,) = ouvrage()
        p = services.preter(x, autre_lecteur, par=self.b)
        n, (y,) = ouvrage()
        services.preter(y, agent(), par=self.b)
        res = services.reserver(n, autre_lecteur, par=autre_lecteur)
        self.assertEqual(self.post("renouveler", p.pk).status_code, 404)
        self.assertEqual(self.post("annuler", res.pk).status_code, 404)
        p.refresh_from_db()
        res.refresh_from_db()
        self.assertEqual((p.renouvellements, res.statut), (0, StatutReservation.EN_ATTENTE))
        self.assertNotIn(p.pk, [q["id"] for q in self.api.get(reverse("api:moi")).json()["prets"]])

    def test_documentation_couvre_les_routes(self):
        from apps.api import urls

        doc = (Path(settings.BASE_DIR).parent / "docs" / "api-v1.md").read_text(encoding="utf-8")
        for motif in urls.urlpatterns:
            chemin = re.sub(r"<\w+:(\w+)>", r"{\1}", str(motif.pattern))
            with self.subTest(chemin):
                self.assertIn(f"/api/v1/{chemin}", doc)
        self.assertIn("/auth/mobile/{fournisseur}/", doc)
        self.assertEqual(Reservation.objects.count(), 0)


class DatesTests(TestCase):
    def test_historique_en_jours_de_niamey(self):
        from datetime import datetime, timezone as tz

        b = bibliothecaire()
        e = etudiant()
        _, (ex,) = ouvrage()
        p = services.preter(ex, e, par=b)
        services.rendre(ex, par=b)
        # 23 h 30 UTC le 5 = 0 h 30 le 6 à Niamey (UTC+1).
        Pret.objects.filter(pk=p.pk).update(
            date_pret=datetime(2026, 12, 1, 23, 30, tzinfo=tz.utc), date_retour=datetime(2026, 12, 5, 23, 30, tzinfo=tz.utc)
        )
        api = APIClient()
        api.force_authenticate(user=e)
        (h,) = api.get(reverse("api:moi")).json()["historique"]
        self.assertEqual((h["date_pret"], h["date_retour"]), ("2026-12-02", "2026-12-06"))
