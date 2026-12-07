from datetime import timedelta

from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.catalogue.models import Exemplaire, Site, StatutExemplaire
from apps.common.models import JournalActivite
from apps.common.services import ServiceError
from apps.circulation import services
from apps.circulation.models import Pret, Suspension
from apps.circulation.regles import suspendu_jusqua
from apps.comptes.models import Categorie

from .fabriques import admin_bu, agent, aujourdhui, bibliothecaire, etudiant, ouvrage


def recharger(ex: Exemplaire) -> Exemplaire:
    return Exemplaire.objects.get(pk=ex.pk)


def en_retard(pret: Pret, jours: int) -> Pret:
    """Fait comme si l'échéance était passée de `jours` jours."""
    Pret.objects.filter(pk=pret.pk).update(echeance=aujourdhui() - timedelta(days=jours))
    pret.refresh_from_db()
    return pret


class PreterTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()

    def assertCode(self, code, fonction, *args, **kwargs):
        with self.assertRaises(ServiceError) as c:
            fonction(*args, **kwargs)
        self.assertEqual(c.exception.code, code)
        return c.exception

    def test_preter_pose_echeance_et_statut(self):
        _, (ex,) = ouvrage()
        p = services.preter(ex, etudiant(), par=self.b)
        self.assertEqual(p.echeance, aujourdhui() + timedelta(days=14))
        self.assertEqual(p.prete_par, self.b)
        self.assertEqual(recharger(ex).statut, StatutExemplaire.PRETE)
        p2 = services.preter(ouvrage()[1][0], agent(), par=self.b)
        self.assertEqual(p2.echeance, aujourdhui() + timedelta(days=30))

    def test_duree_selon_le_type_de_document(self):
        services.enregistrer_regle("ETUDIANT", "THESE", max_prets=3, duree_jours=7, renouvellements=0, par=admin_bu())
        _, (ex,) = ouvrage(type_document="THESE")
        self.assertEqual(services.preter(ex, etudiant(), par=self.b).echeance, aujourdhui() + timedelta(days=7))

    def test_quota_atteint(self):
        e = etudiant()
        for _ in range(3):
            services.preter(ouvrage()[1][0], e, par=self.b)
        _, (ex,) = ouvrage()
        erreur = self.assertCode("quota_atteint", services.preter, ex, e, par=self.b)
        self.assertIn("3 prêts en cours sur 3", erreur.message)
        self.assertEqual(recharger(ex).statut, StatutExemplaire.DISPONIBLE)

    def test_exemplaire_deja_prete(self):
        _, (ex,) = ouvrage()
        services.preter(ex, etudiant(), par=self.b)
        self.assertCode("exemplaire_indisponible", services.preter, ex, etudiant(), par=self.b)

    def test_exemplaire_hors_circulation(self):
        for statut in (StatutExemplaire.EN_REPARATION, StatutExemplaire.PERDU, StatutExemplaire.RETIRE):
            with self.subTest(statut):
                _, (ex,) = ouvrage()
                Exemplaire.objects.filter(pk=ex.pk).update(statut=statut)
                self.assertCode("exemplaire_indisponible", services.preter, ex, etudiant(), par=self.b)

    def test_un_seul_pret_en_cours_par_exemplaire(self):
        _, (ex,) = ouvrage()
        services.preter(ex, etudiant(), par=self.b)
        # Un second guichet qui a lu l'exemplaire « disponible » avant le premier prêt.
        ex.statut = StatutExemplaire.DISPONIBLE
        self.assertCode("exemplaire_indisponible", services.preter, ex, etudiant(), par=self.b)
        self.assertEqual(Pret.objects.filter(exemplaire=ex).count(), 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Pret.objects.create(exemplaire=ex, lecteur=etudiant(), echeance=aujourdhui())

    def test_site_ferme_refuse(self):
        _, (ex,) = ouvrage()
        Site.objects.filter(pk=ex.site_id).update(actif=False)
        self.assertCode("site_ferme", services.preter, ex, etudiant(), par=self.b)

    def test_lecteur_suspendu_ou_en_retard_refuse(self):
        suspendu = etudiant()
        Suspension.objects.create(lecteur=suspendu, debut=aujourdhui(), fin=aujourdhui() + timedelta(days=2), motif="Retard")
        erreur = self.assertCode("lecteur_refuse", services.preter, ouvrage()[1][0], suspendu, par=self.b)
        self.assertIn("Suspendu jusqu'au", erreur.message)

        retardataire = etudiant()
        en_retard(services.preter(ouvrage()[1][0], retardataire, par=self.b), 1)
        erreur = self.assertCode("lecteur_refuse", services.preter, ouvrage()[1][0], retardataire, par=self.b)
        self.assertEqual(erreur.message, "Rendez d'abord les documents en retard.")

    def test_reserve_au_personnel(self):
        _, (ex,) = ouvrage()
        e = etudiant()
        self.assertCode("interdit", services.preter, ex, e, par=e)


class RendreTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()

    def test_rendre_a_l_heure(self):
        _, (ex,) = ouvrage()
        p = services.preter(ex, etudiant(), par=self.b)
        bilan = services.rendre(ex, par=self.b)
        p.refresh_from_db()
        self.assertIsNotNone(p.date_retour)
        self.assertEqual(p.rendu_par, self.b)
        self.assertEqual((bilan["pret"], bilan["jours_de_retard"], bilan["suspension"], bilan["reservation"]), (p, 0, None, None))
        self.assertEqual(recharger(ex).statut, StatutExemplaire.DISPONIBLE)

    def test_rendre_sans_pret(self):
        _, (ex,) = ouvrage()
        with self.assertRaises(ServiceError) as c:
            services.rendre(ex, par=self.b)
        self.assertEqual(c.exception.code, "pas_de_pret_en_cours")

    def test_rendre_en_retard_suspend_n_jours(self):
        e = etudiant()
        _, (ex,) = ouvrage()
        en_retard(services.preter(ex, e, par=self.b), 5)
        bilan = services.rendre(ex, par=self.b)
        s = bilan["suspension"]
        self.assertEqual(bilan["jours_de_retard"], 5)
        self.assertEqual((s.debut, s.fin), (aujourdhui(), aujourdhui() + timedelta(days=4)))
        self.assertEqual(s.pret, bilan["pret"])
        self.assertEqual(suspendu_jusqua(e), aujourdhui() + timedelta(days=4))

    def test_suspensions_cumulees(self):
        e = etudiant()
        _, (a,) = ouvrage()
        _, (b,) = ouvrage()
        en_retard(services.preter(a, e, par=self.b), 5)
        Pret.objects.create(exemplaire=b, lecteur=e, echeance=aujourdhui() - timedelta(days=3))
        Exemplaire.objects.filter(pk=b.pk).update(statut=StatutExemplaire.PRETE)
        services.rendre(a, par=self.b)
        s = services.rendre(b, par=self.b)["suspension"]
        self.assertEqual((s.debut, s.fin), (aujourdhui() + timedelta(days=5), aujourdhui() + timedelta(days=7)))
        self.assertEqual(suspendu_jusqua(e), aujourdhui() + timedelta(days=7))

    def test_un_lecteur_refuse_peut_toujours_rendre(self):
        e = etudiant()
        _, (ex,) = ouvrage()
        services.preter(ex, e, par=self.b)
        e.is_active = False
        e.save()
        services.rendre(ex, par=self.b)
        self.assertEqual(recharger(ex).statut, StatutExemplaire.DISPONIBLE)


class RenouvelerTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()
        self.e = etudiant()
        _, (self.ex,) = ouvrage()
        self.pret = services.preter(self.ex, self.e, par=self.b)

    def test_renouveler(self):
        Pret.objects.filter(pk=self.pret.pk).update(echeance=aujourdhui() + timedelta(days=2))
        self.pret.refresh_from_db()
        p = services.renouveler(self.pret, par=self.e)
        self.assertEqual(p.echeance, aujourdhui() + timedelta(days=14))
        self.assertEqual(p.renouvellements, 1)

    def test_renouvellements_epuises(self):
        services.renouveler(self.pret, par=self.b)
        with self.assertRaises(ServiceError) as c:
            services.renouveler(self.pret, par=self.e)
        self.assertEqual(c.exception.code, "renouvellements_epuises")

    def test_pret_en_retard_ne_se_renouvelle_pas(self):
        en_retard(self.pret, 1)
        with self.assertRaises(ServiceError) as c:
            services.renouveler(self.pret, par=self.e)
        self.assertEqual(c.exception.code, "pret_en_retard")

    def test_lecteur_refuse_ne_renouvelle_pas(self):
        Suspension.objects.create(lecteur=self.e, debut=aujourdhui(), fin=aujourdhui(), motif="Retard")
        with self.assertRaises(ServiceError) as c:
            services.renouveler(self.pret, par=self.e)
        self.assertEqual(c.exception.code, "lecteur_refuse")

    def test_renouveler_le_pret_d_un_autre_refuse(self):
        with self.assertRaises(ServiceError) as c:
            services.renouveler(self.pret, par=etudiant())
        self.assertEqual(c.exception.code, "interdit")

    def test_pret_clos_ne_se_renouvelle_pas(self):
        services.rendre(self.ex, par=self.b)
        self.pret.refresh_from_db()
        with self.assertRaises(ServiceError) as c:
            services.renouveler(self.pret, par=self.e)
        self.assertEqual(c.exception.code, "pas_de_pret_en_cours")


class PerteEtSuspensionTests(TestCase):
    def setUp(self):
        self.b = bibliothecaire()

    def test_declarer_perdu(self):
        e = etudiant()
        _, (ex,) = ouvrage()
        p = services.declarer_perdu(services.preter(ex, e, par=self.b), par=self.b, motif="Perdu dans le bus")
        self.assertTrue(p.perdu)
        self.assertIsNotNone(p.date_retour)
        self.assertEqual(recharger(ex).statut, StatutExemplaire.PERDU)
        self.assertFalse(Suspension.objects.filter(lecteur=e).exists())
        with self.assertRaises(ServiceError) as c:
            services.declarer_perdu(p, par=self.b, motif="Encore")
        self.assertEqual(c.exception.code, "pas_de_pret_en_cours")

    def test_declarer_perdu_reserve_au_personnel(self):
        e = etudiant()
        p = services.preter(ouvrage()[1][0], e, par=self.b)
        with self.assertRaises(ServiceError) as c:
            services.declarer_perdu(p, par=e, motif="x")
        self.assertEqual(c.exception.code, "interdit")

    def test_lever_suspension_admin_bu_seulement(self):
        e = etudiant()
        s = Suspension.objects.create(lecteur=e, debut=aujourdhui(), fin=aujourdhui() + timedelta(days=9), motif="Retard")
        with self.assertRaises(ServiceError) as c:
            services.lever_suspension(s, par=self.b, motif="Erreur de saisie")
        self.assertEqual(c.exception.code, "interdit")
        a = admin_bu()
        with self.assertRaises(ServiceError) as c:
            services.lever_suspension(s, par=a, motif="  ")
        self.assertEqual(c.exception.code, "motif_requis")
        services.lever_suspension(s, par=a, motif="Erreur de saisie")
        s.refresh_from_db()
        self.assertEqual((s.levee_par, s.motif_levee), (a, "Erreur de saisie"))
        self.assertIsNone(suspendu_jusqua(e))

    def test_journal(self):
        e = etudiant()
        a = admin_bu()
        _, (x, y) = ouvrage(2)
        p = services.preter(x, e, par=self.b)
        services.renouveler(p, par=self.b)
        services.rendre(x, par=self.b)
        services.declarer_perdu(services.preter(y, e, par=self.b), par=self.b, motif="Perdu")
        s = Suspension.objects.create(lecteur=e, debut=aujourdhui(), fin=aujourdhui(), motif="Retard")
        services.lever_suspension(s, par=a, motif="Geste")
        actions = set(JournalActivite.objects.values_list("action", flat=True))
        self.assertLessEqual({"pret", "retour", "renouvellement", "perte", "suspension_levee"}, actions)

    def test_personnel_categorie_pat(self):
        _, (ex,) = ouvrage()
        self.assertEqual(services.preter(ex, agent(categorie=Categorie.PAT), par=self.b).echeance, aujourdhui() + timedelta(days=30))
