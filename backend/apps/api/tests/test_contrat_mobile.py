"""Contrat entre l'API v1 et le paquet Flutter `bibliotheque_uddm` (lot 7).

Le paquet lit ses fixtures dans `mobile_module/test/fixtures/` ; on vérifie ici que chacune a exactement les clés
d'une réponse réelle. Une forme JSON qui change d'un côté sans l'autre fait échouer ce test ou les tests Flutter.
"""

import json
from datetime import timedelta

from django.conf import settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.catalogue.models import ModeAcces, Visibilite
from apps.catalogue.tests.test_lecture import Base
from apps.circulation import services
from apps.circulation.tests.fabriques import agent, aujourdhui, etudiant, ouvrage
from apps.comptes import courtier
from apps.comptes.tests.test_courtier import DEFI, VERIFICATEUR

FIXTURES = settings.BASE_DIR.parent / "mobile_module" / "test" / "fixtures"


def cles(obj, prefixe="") -> set[str]:
    """Chemins de toutes les clés ; une liste vaut l'union des clés de ses éléments (`[]` marque la liste)."""
    if isinstance(obj, dict):
        resultat = set()
        for k, v in obj.items():
            chemin = f"{prefixe}.{k}" if prefixe else k
            resultat.add(chemin)
            resultat |= cles(v, chemin)
        return resultat
    if isinstance(obj, list):
        resultat = set()
        for element in obj:
            resultat |= cles(element, f"{prefixe}[]")
        return resultat
    return set()


def sans_listes_vides(chemins: set[str], obj) -> set[str]:
    """Retire les chemins sous une liste vide dans `obj` (rien à comparer de ce côté)."""
    vides = {p for p in _listes_vides(obj)}
    return {c for c in chemins if not any(c.startswith(f"{v}[]") for v in vides)}


def _listes_vides(obj, prefixe=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            chemin = f"{prefixe}.{k}" if prefixe else k
            if v == []:
                yield chemin
            yield from _listes_vides(v, chemin)
    elif isinstance(obj, list):
        for element in obj:
            yield from _listes_vides(element, f"{prefixe}[]")


class ContratMobileTests(Base):
    def setUp(self):
        super().setUp()
        self.api = APIClient()
        self.e = etudiant(nom_complet="Aïcha Issa", sub="UDDM26001")
        self.publique = self.ressource(Visibilite.PUBLIC, libelle="Texte intégral")
        self.ressource(Visibilite.PUBLIC, mode=ModeAcces.TELECHARGEABLE, libelle="Annexes",
                       embargo_jusqua=aujourdhui() + timedelta(days=90))
        # La notice de Base n'a pas d'exemplaire en rayon : un exemplaire prêté rend la réservation possible.
        _, (ex,) = ouvrage(titre="Agronomie sahélienne")
        self.pret = services.preter(ex, self.e, par=self.b)
        self.reservable, (x,) = ouvrage(titre="Hydrologie appliquée")
        services.preter(x, agent(), par=self.b)
        self.reponses = {}

    def appeler(self, methode, nom, *args, lecteur=None, corps=None, **params):
        self.api.force_authenticate(user=lecteur)
        url = reverse(f"api:{nom}", args=args)
        r = self.api.post(url, corps or {}, format="json") if methode == "post" else self.api.get(url, params)
        self.assertLess(r.status_code, 500, nom)
        return r.json()

    def reponses_reelles(self) -> dict:
        r = {
            "catalogue.json": self.appeler("get", "catalogue", q="hydrologie"),
            "notice_anonyme.json": self.appeler("get", "notice", self.n.pk),
            "acces.json": self.appeler("get", "acces", self.publique.pk),
        }
        services.reserver(self.reservable, self.e, par=self.e)
        r["notice.json"] = self.appeler("get", "notice", self.reservable.pk, lecteur=self.e)
        r["notice.json"]["ressources"] = self.appeler("get", "notice", self.n.pk, lecteur=self.e)["ressources"]
        r["moi.json"] = self.appeler("get", "moi", lecteur=self.e)
        services.rendre(self.pret.exemplaire, par=self.b)
        r["moi.json"]["historique"] = self.appeler("get", "moi", lecteur=self.e)["historique"]
        r["moi_vide.json"] = self.appeler("get", "moi", lecteur=etudiant(inscrit=False))
        r["pret.json"] = self.appeler("post", "renouveler", services.preter(
            ouvrage(titre="Botanique")[1][0], self.e, par=self.b).pk, lecteur=self.e)
        autre, (y,) = ouvrage(titre="Géologie")
        services.preter(y, agent(), par=self.b)
        r["reservation.json"] = self.appeler("post", "reserver", autre.pk, lecteur=self.e)
        r["erreur_400.json"] = self.appeler("post", "reserver", autre.pk, lecteur=self.e)
        code = courtier.emettre_code(self.e, app="etudiant", fournisseur="escolarite", defi=DEFI)
        r["echange.json"] = self.appeler("post", "echange", corps={"code": code, "code_verifier": VERIFICATEUR})
        return r

    def test_fixtures_conformes_aux_reponses(self):
        reelles = self.reponses_reelles()
        presentes = {p.name for p in FIXTURES.glob("*.json")}
        self.assertEqual(presentes, set(reelles), "fixtures du paquet Flutter ≠ réponses vérifiées")
        for nom, reelle in reelles.items():
            with self.subTest(nom):
                fixture = json.loads((FIXTURES / nom).read_text(encoding="utf-8"))
                attendu = sans_listes_vides(cles(reelle), fixture)
                obtenu = sans_listes_vides(cles(fixture), reelle)
                self.assertEqual(obtenu, attendu, nom)
