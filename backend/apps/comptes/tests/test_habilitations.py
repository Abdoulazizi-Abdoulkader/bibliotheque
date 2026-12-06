from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.common.services import ServiceError
from apps.comptes.habilitations import a_habilitation, octroyer, retirer
from apps.comptes.models import Categorie, Fournisseur, Habilitation, Lecteur
from apps.comptes.services import synchroniser_lecteur

from .donnees import USERINFO_AGENT, USERINFO_ETUDIANT


def admin_bu(sub="admin"):
    lecteur = Lecteur.objects.create(fournisseur=Fournisseur.LOCAL, sub=sub, categorie=Categorie.TECHNIQUE)
    Habilitation.objects.create(lecteur=lecteur, module="admin_bu")
    return lecteur


class ReglesTests(TestCase):
    def test_aucun_role_externe_ne_confere_de_droit(self):
        fonctions = [{"fonction": "recteur", "niveau": "UNIVERSITE"}]
        l = synchroniser_lecteur("ent", {**USERINFO_AGENT, "fonctions": fonctions})
        self.assertFalse(a_habilitation(l, "bibliothecaire", "admin_bu"))

    def test_superutilisateur_sans_octroi_n_a_rien(self):
        l = Lecteur.objects.create(fournisseur="local", sub="root", categorie="TECHNIQUE", is_superuser=True, is_staff=True)
        self.assertFalse(a_habilitation(l, "bibliothecaire", "admin_bu"))

    def test_lecteur_inactif_perd_ses_droits(self):
        a = admin_bu()
        a.is_active = False
        self.assertFalse(a_habilitation(a, "admin_bu"))

    def test_anonyme_n_a_rien(self):
        from django.contrib.auth.models import AnonymousUser

        self.assertFalse(a_habilitation(AnonymousUser(), "admin_bu"))

    def test_octroyer_par_admin_bu(self):
        a = admin_bu()
        l = synchroniser_lecteur("ent", USERINFO_AGENT)
        octroyer(l, "bibliothecaire", par=a)
        self.assertTrue(a_habilitation(l, "bibliothecaire"))
        self.assertFalse(a_habilitation(l, "admin_bu"))

    def test_octroyer_deux_fois_ne_duplique_pas(self):
        a = admin_bu()
        l = synchroniser_lecteur("ent", USERINFO_AGENT)
        octroyer(l, "bibliothecaire", par=a)
        octroyer(l, "bibliothecaire", par=a)
        self.assertEqual(Habilitation.objects.filter(lecteur=l).count(), 1)

    def test_octroyer_sans_admin_bu_refuse(self):
        l = synchroniser_lecteur("ent", USERINFO_AGENT)
        with self.assertRaises(ServiceError) as c:
            octroyer(l, "admin_bu", par=l)
        self.assertEqual(c.exception.code, "interdit")

    def test_module_inconnu_refuse(self):
        a = admin_bu()
        with self.assertRaises(ServiceError) as c:
            octroyer(a, "recteur", par=a)
        self.assertEqual(c.exception.code, "module_inconnu")

    def test_retirer(self):
        a = admin_bu()
        l = synchroniser_lecteur("ent", USERINFO_AGENT)
        octroyer(l, "bibliothecaire", par=a)
        retirer(l, "bibliothecaire", par=a)
        self.assertFalse(a_habilitation(l, "bibliothecaire"))

    def test_retirer_dernier_admin_refuse(self):
        a = admin_bu()
        with self.assertRaises(ServiceError) as c:
            retirer(a, "admin_bu", par=a)
        self.assertEqual(c.exception.code, "dernier_admin")

    def test_retirer_un_admin_quand_il_en_reste_un(self):
        a, b = admin_bu("a"), admin_bu("b")
        retirer(b, "admin_bu", par=a)
        self.assertFalse(a_habilitation(b, "admin_bu"))


class AmorcerAdminTests(TestCase):
    def test_amorcer_admin_idempotent(self):
        for _ in range(2):
            call_command("amorcer_admin", "--identifiant", "admin", "--mot-de-passe", "Biblio-2026!", stdout=StringIO())
        self.assertEqual(Lecteur.objects.count(), 1)
        admin = Lecteur.objects.get()
        self.assertEqual((admin.fournisseur, admin.sub, admin.categorie), ("local", "admin", "TECHNIQUE"))
        self.assertTrue(admin.check_password("Biblio-2026!"))
        self.assertEqual(Habilitation.objects.filter(lecteur=admin, module="admin_bu").count(), 1)
        self.assertTrue(a_habilitation(admin, "admin_bu"))


class EcranHabilitationsTests(TestCase):
    url = reverse("comptes:habilitations")

    def test_anonyme_renvoye_a_la_connexion(self):
        r = self.client.get(self.url)
        self.assertRedirects(r, f"{reverse('comptes:connexion')}?next={self.url}", fetch_redirect_response=False)

    def test_lecteur_simple_refuse(self):
        self.client.force_login(synchroniser_lecteur("escolarite", USERINFO_ETUDIANT))
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_bibliothecaire_refuse(self):
        a = admin_bu()
        l = synchroniser_lecteur("ent", USERINFO_AGENT)
        octroyer(l, "bibliothecaire", par=a)
        self.client.force_login(l)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_admin_voit_l_ecran_et_cherche(self):
        self.client.force_login(admin_bu())
        synchroniser_lecteur("ent", USERINFO_AGENT)
        r = self.client.get(self.url, {"q": "Garba"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Moussa Garba")

    def test_ecran_octroie_par_post(self):
        self.client.force_login(admin_bu())
        l = synchroniser_lecteur("ent", USERINFO_AGENT)
        r = self.client.post(self.url, {"action": "octroyer", "lecteur": l.pk, "module": "bibliothecaire"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(a_habilitation(l, "bibliothecaire"))

    def test_ecran_retrait_du_dernier_admin_affiche_un_message(self):
        a = admin_bu()
        self.client.force_login(a)
        r = self.client.post(self.url, {"action": "retirer", "lecteur": a.pk, "module": "admin_bu"}, follow=True)
        self.assertContains(r, "dernier")
        self.assertTrue(a_habilitation(a, "admin_bu"))
