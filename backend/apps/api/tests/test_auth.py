from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.common.services import ServiceError
from apps.comptes import courtier
from apps.comptes.models import CodeEchange, Lecteur
from apps.comptes.tests.test_courtier import DEFI, VERIFICATEUR


def lecteur():
    return Lecteur.objects.create(fournisseur="escolarite", sub="UDDM26001", categorie="ETUDIANT", nom_complet="Aïcha Issa")


class EchangeTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.lecteur = lecteur()
        self.code = courtier.emettre_code(self.lecteur, app="etudiant", fournisseur="escolarite", defi=DEFI)

    def echanger(self, code=None, verificateur=VERIFICATEUR):
        return self.client.post(reverse("api:echange"), {"code": code or self.code, "code_verifier": verificateur}, format="json")

    def test_echange_rend_un_couple_de_jetons(self):
        r = self.echanger()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(set(r.json()), {"access", "refresh", "lecteur"})
        self.assertEqual(r.json()["lecteur"], {"nom": "Aïcha Issa", "categorie": "ETUDIANT", "matricule": "UDDM26001"})
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")
        r2 = self.client.post(reverse("api:deconnexion"), {"refresh": r.json()["refresh"]}, format="json")
        self.assertEqual(r2.status_code, 204)

    def test_code_a_usage_unique(self):
        self.assertEqual(self.echanger().status_code, 200)
        r = self.echanger()
        self.assertEqual((r.status_code, r.json()["code"]), (400, "code_invalide"))

    def test_code_expire(self):
        CodeEchange.objects.update(expire_le=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.echanger().json()["code"], "code_invalide")

    def test_verificateur_faux(self):
        self.assertEqual(self.echanger(verificateur="w" * 64).json()["code"], "code_invalide")
        # Le code n'est pas brûlé par une tentative fausse… mais il ne sert qu'à son app.
        self.assertEqual(self.echanger().status_code, 200)

    def test_double_echange_simultane_un_seul_gagne(self):
        courtier.echanger_code(self.code, VERIFICATEUR)
        with self.assertRaises(ServiceError) as c:
            courtier.echanger_code(self.code, VERIFICATEUR)
        self.assertEqual(c.exception.code, "code_invalide")

    def test_erreurs_identiques(self):
        corps = {self.echanger(code="inconnu").content}
        corps.add(self.echanger(verificateur="w" * 64).content)
        self.echanger()
        corps.add(self.echanger().content)
        autre = courtier.emettre_code(self.lecteur, app="etudiant", fournisseur="escolarite", defi=DEFI)
        CodeEchange.objects.filter(utilise_le__isnull=True).update(expire_le=timezone.now() - timedelta(seconds=1))
        corps.add(self.echanger(code=autre).content)
        corps.add(self.client.post(reverse("api:echange"), {}, format="json").content)
        self.assertEqual(len(corps), 1, corps)

    def test_lecteur_inactif_ne_peut_pas_echanger(self):
        Lecteur.objects.update(is_active=False)
        self.assertEqual(self.echanger().json()["code"], "code_invalide")

    def test_vieux_codes_purges(self):
        CodeEchange.objects.update(cree_le=timezone.now() - timedelta(hours=2))
        courtier.emettre_code(self.lecteur, app="etudiant", fournisseur="escolarite", defi=DEFI)
        self.echanger(code="inconnu")
        self.assertEqual(CodeEchange.objects.count(), 1)


class JetonsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.lecteur = lecteur()
        code = courtier.emettre_code(self.lecteur, app="etudiant", fournisseur="escolarite", defi=DEFI)
        self.jetons = self.client.post(reverse("api:echange"), {"code": code, "code_verifier": VERIFICATEUR}, format="json").json()

    def rafraichir(self):
        return self.client.post(reverse("api:rafraichir"), {"refresh": self.jetons["refresh"]}, format="json")

    def test_rafraichir(self):
        r = self.rafraichir()
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.json())

    def test_deconnexion_invalide_le_rafraichissement(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.jetons['access']}")
        self.client.post(reverse("api:deconnexion"), {"refresh": self.jetons["refresh"]}, format="json")
        self.client.credentials()
        self.assertEqual(self.rafraichir().status_code, 401)

    def test_compte_desactive_refuse(self):
        Lecteur.objects.update(is_active=False)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.jetons['access']}")
        self.assertEqual(self.client.post(reverse("api:deconnexion"), {"refresh": self.jetons["refresh"]}, format="json").status_code, 401)
        self.client.credentials()
        self.assertEqual(self.rafraichir().status_code, 401)

    def test_sans_jeton_401(self):
        self.assertEqual(self.client.post(reverse("api:deconnexion"), {"refresh": "x"}, format="json").status_code, 401)

    def test_jeton_de_rafraichissement_d_un_autre_refuse_a_la_deconnexion(self):
        autre = Lecteur.objects.create(fournisseur="ent", sub="UDDM26001", categorie="PAT")
        from rest_framework_simplejwt.tokens import RefreshToken

        jeton_autre = str(RefreshToken.for_user(autre))
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.jetons['access']}")
        r = self.client.post(reverse("api:deconnexion"), {"refresh": jeton_autre}, format="json")
        self.assertEqual(r.status_code, 400)
