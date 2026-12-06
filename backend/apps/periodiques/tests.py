"""Périodiques : abonnements, prévision et bulletinage (lot 6d, tâche 5)."""

from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from apps.catalogue.models import StatutExemplaire, TypeDocument
from apps.catalogue.tests.fabriques import bibliothecaire, etudiant, notice, site_buc
from apps.common.models import JournalActivite
from apps.common.services import ServiceError
from apps.periodiques import selectors, services
from apps.periodiques.models import Numero, Periodicite as P


class Base(TestCase):
    def setUp(self):
        self.biblio, self.site = bibliothecaire(), site_buc()
        self.revue = notice(titre="Revue d'hydrologie sahélienne", type_document=TypeDocument.REVUE)

    def abonnement(self, periodicite=P.MENSUELLE, debut=date(2027, 1, 15), **kw):
        return services.creer_abonnement(self.revue, periodicite=periodicite, debut=debut, site=self.site, par=self.biblio, **kw)

    def dates(self, ab):
        return [n.date_prevue for n in ab.numeros.filter(hors_serie=False).order_by("date_prevue")]


class AbonnementTests(Base):
    def test_abonnement_seulement_sur_une_revue(self):
        with self.assertRaises(ServiceError) as e:
            services.creer_abonnement(notice(titre="Un livre"), periodicite=P.MENSUELLE, debut=date(2027, 1, 1), site=self.site, par=self.biblio)
        self.assertEqual(e.exception.code, "notice_pas_une_revue")
        with self.assertRaises(ServiceError):
            services.creer_abonnement(self.revue, periodicite=P.MENSUELLE, debut=date(2027, 1, 1), site=self.site, par=etudiant())
        ab = self.abonnement(fournisseur="Éditions du Sahel")
        self.assertEqual((ab.fournisseur, ab.actif, ab.cree_par), ("Éditions du Sahel", True, self.biblio))
        self.assertTrue(JournalActivite.objects.filter(action="abonnement_cree").exists())

    def test_prevision_mensuelle_idempotente(self):
        ab = self.abonnement()
        Numero.objects.filter(abonnement=ab).delete()
        self.assertEqual(services.prevoir(ab, date(2027, 6, 30)), 6)
        self.assertEqual(services.prevoir(ab, date(2027, 6, 30)), 0)
        self.assertEqual(services.prevoir(ab, date(2027, 8, 15)), 2)
        self.assertEqual(self.dates(ab)[:3], [date(2027, 1, 15), date(2027, 2, 15), date(2027, 3, 15)])
        self.assertEqual(ab.numeros.get(date_prevue=date(2027, 2, 15)).libelle, "15/02/2027")
        self.assertTrue(JournalActivite.objects.filter(action="numeros_prevus").exists())

    def test_prevision_fins_de_mois(self):
        ab = self.abonnement(debut=date(2027, 1, 31))
        Numero.objects.filter(abonnement=ab).delete()
        services.prevoir(ab, date(2027, 5, 1))
        self.assertEqual(self.dates(ab), [date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31), date(2027, 4, 30)])
        bim = self.abonnement(periodicite=P.BIMESTRIELLE, debut=date(2027, 12, 31))
        Numero.objects.filter(abonnement=bim).delete()
        services.prevoir(bim, date(2028, 9, 1))
        self.assertEqual(self.dates(bim), [date(2027, 12, 31), date(2028, 2, 29), date(2028, 4, 30), date(2028, 6, 30), date(2028, 8, 31)])

    def test_hebdomadaire(self):
        ab = self.abonnement(periodicite=P.HEBDOMADAIRE, debut=date(2027, 1, 4))
        Numero.objects.filter(abonnement=ab).delete()
        self.assertEqual(services.prevoir(ab, date(2027, 1, 31)), 4)
        self.assertEqual(self.dates(ab), [date(2027, 1, 4), date(2027, 1, 11), date(2027, 1, 18), date(2027, 1, 25)])

    def test_debut_ancien_ni_blocage_ni_inondation(self):
        """Revue finale n° 4 : un abonnement repris de longue date ne crée pas des années de réclamations,
        et la prévision continue au-delà du garde-fou."""
        from django.utils import timezone

        aujourdhui = timezone.localdate()
        ab = self.abonnement(periodicite=P.HEBDOMADAIRE, debut=date(2010, 1, 4))
        dates = self.dates(ab)
        self.assertGreaterEqual(min(dates), aujourdhui - timedelta(days=30))
        self.assertGreaterEqual(max(dates), aujourdhui + timedelta(days=300))
        self.assertEqual(selectors.en_retard().filter(abonnement=ab).count(), 0)
        avant = len(dates)
        self.assertGreater(services.prevoir(ab, aujourdhui + timedelta(days=500)), 0)
        self.assertEqual(services.prevoir(ab, aujourdhui + timedelta(days=500)), 0)
        self.assertGreater(len(self.dates(ab)), avant)
        self.assertEqual(len(self.dates(ab)), len(set(self.dates(ab))))

    def test_creation_prevoit_douze_mois(self):
        ab = self.abonnement(periodicite=P.TRIMESTRIELLE, debut=date(2027, 1, 15))
        self.assertEqual(self.dates(ab), [date(2027, 1, 15), date(2027, 4, 15), date(2027, 7, 15), date(2027, 10, 15)])


class BulletinageTests(Base):
    def setUp(self):
        super().setUp()
        self.ab = self.abonnement()
        self.numero = self.ab.numeros.order_by("date_prevue").first()

    def test_recevoir_avec_exemplaire_empruntable(self):
        n = services.recevoir(self.numero, par=self.biblio, le=date(2027, 1, 20), creer_exemplaire=True)
        self.assertEqual(n.recu_le, date(2027, 1, 20))
        ex = n.exemplaire
        self.assertEqual((ex.statut, ex.cote, ex.site, ex.notice), (StatutExemplaire.DISPONIBLE, "15/01/2027", self.site, self.revue))
        self.assertTrue(ex.code_barres.startswith("EX"))
        from apps.circulation import services as circulation
        from apps.circulation.tests.fabriques import etudiant as lecteur_inscrit

        pret = circulation.preter(ex, lecteur_inscrit(), par=self.biblio)
        self.assertEqual(pret.exemplaire, ex)
        sans = services.recevoir(self.ab.numeros.order_by("date_prevue")[1], par=self.biblio, creer_exemplaire=False)
        self.assertIsNone(sans.exemplaire)
        self.assertTrue(JournalActivite.objects.filter(action="numero_recu").exists())

    def test_recevoir_deux_fois_refuse(self):
        services.recevoir(self.numero, par=self.biblio, creer_exemplaire=True)
        with self.assertRaises(ServiceError) as e:
            services.recevoir(self.numero, par=self.biblio, creer_exemplaire=True)
        self.assertEqual(e.exception.code, "deja_recu")
        self.assertEqual(self.revue.exemplaires.count(), 1)

    def test_retards_et_reclamations(self):
        jour = date(2027, 3, 20)  # 15/01 et 15/02 ont plus de 30 jours ; 15/03 non
        services.recevoir(self.numero, par=self.biblio, creer_exemplaire=False)
        self.assertEqual([n.libelle for n in selectors.en_retard(jour)], ["15/02/2027"])
        self.assertEqual(list(selectors.en_retard(date(2027, 3, 17))), [])  # 15/02 + 30 j = 17/03 : pas encore
        inactif = services.creer_abonnement(
            notice(titre="Autre revue", type_document=TypeDocument.REVUE), periodicite=P.MENSUELLE, debut=date(2027, 1, 15), site=self.site, par=self.biblio
        )
        inactif.actif = False
        inactif.save()
        self.assertEqual(len(selectors.en_retard(jour)), 1)

    def test_hors_serie(self):
        hs = services.ajouter_hors_serie(self.ab, "  Hors-série n° 3 — Le fleuve Niger  ", par=self.biblio)
        self.assertEqual((hs.libelle, hs.hors_serie, hs.recu_le), ("Hors-série n° 3 — Le fleuve Niger", True, None))
        with self.assertRaises(ServiceError) as e:
            services.ajouter_hors_serie(self.ab, "Hors-série n° 3 — Le fleuve Niger", par=self.biblio)
        self.assertEqual(e.exception.code, "numero_existe")
        with self.assertRaises(ServiceError) as e:
            services.ajouter_hors_serie(self.ab, " ", par=self.biblio)
        self.assertEqual(e.exception.code, "libelle_requis")
        n = services.recevoir(hs, par=self.biblio, creer_exemplaire=True)
        self.assertLessEqual(len(n.exemplaire.cote), 50)
        self.assertEqual(services.prevoir(self.ab, date(2027, 12, 31)), 0)  # le hors-série ne dérange pas la prévision


class EcransTests(Base):
    def test_notice_affiche_les_numeros(self):
        ab = self.abonnement()
        premier = ab.numeros.order_by("date_prevue").first()
        services.recevoir(premier, par=self.biblio, creer_exemplaire=True)
        r = self.client.get(reverse("catalogue:notice", args=[self.revue.pk]))
        self.assertContains(r, "Numéros reçus")
        self.assertContains(r, "15/01/2027")
        self.assertNotContains(r, "15/02/2027")  # attendu, pas encore reçu
        self.assertNotContains(self.client.get(reverse("catalogue:notice", args=[notice().pk])), "Numéros reçus")

    def test_ecrans_reserves_au_personnel(self):
        ab = self.abonnement()
        urls = [reverse("periodiques:liste"), reverse("periodiques:abonnement", args=[ab.pk]), reverse("periodiques:retards")]
        self.client.force_login(etudiant())
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.client.force_login(self.biblio)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        r = self.client.post(reverse("periodiques:liste"), {
            "notice": self.revue.pk, "periodicite": P.ANNUELLE, "debut": "2027-03-01", "site": self.site.pk, "fournisseur": "",
        })
        self.assertEqual(r.status_code, 302)
        numero = ab.numeros.order_by("date_prevue").first()
        r = self.client.post(reverse("periodiques:abonnement", args=[ab.pk]), {"action": "recevoir", "numero": numero.pk, "creer_exemplaire": "on"})
        self.assertRedirects(r, reverse("periodiques:abonnement", args=[ab.pk]))
        numero.refresh_from_db()
        self.assertIsNotNone(numero.exemplaire)
        r = self.client.post(reverse("periodiques:abonnement", args=[ab.pk]), {"action": "hors_serie", "libelle": "HS 1"})
        self.assertTrue(ab.numeros.filter(libelle="HS 1", hors_serie=True).exists())
        self.assertContains(self.client.get(reverse("periodiques:retards")), "Réclamations")
