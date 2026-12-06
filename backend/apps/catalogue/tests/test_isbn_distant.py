"""Pré-remplissage des notices par ISBN : BnF puis Open Library (lot 6d, tâche 1). Aucun appel réseau réel."""

from pathlib import Path
from unittest import mock

import requests
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from apps.catalogue import isbn_distant

from .fabriques import bibliothecaire, notice

DONNEES = Path(__file__).parent / "donnees_isbn"
BNF = (DONNEES / "bnf_9782070612758.xml").read_bytes()
BNF_VIDE = (DONNEES / "bnf_vide.xml").read_bytes()
OL = (DONNEES / "openlibrary_9780140328721.json").read_bytes()


class Reponse:
    def __init__(self, contenu=b"", statut=200):
        self.content, self.status_code = contenu, statut

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        import json

        return json.loads(self.content)


def reseau(bnf=BNF_VIDE, ol=b"{}"):
    """Simule les deux sources ; chaque valeur est une réponse, des octets ou une exception."""
    appels = []

    def get(self, url, params=None, timeout=None, **kw):
        appels.append({"url": url, "params": params, "timeout": timeout, "kw": kw})
        valeur = bnf if "bnf.fr" in url else ol
        if isinstance(valeur, Exception):
            raise valeur
        return valeur if isinstance(valeur, Reponse) else Reponse(valeur)

    return mock.patch("requests.Session.get", get), appels


class ChercherTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_bnf_complet(self):
        patch, appels = reseau(bnf=BNF)
        with patch:
            r = isbn_distant.chercher("978-2-07-061275-8")
        self.assertEqual(r["source"], "BnF")
        self.assertEqual((r["titre"], r["editeur"], r["annee"], r["langue"]), ("Le petit prince", "Gallimard", 2007, "Français"))
        self.assertEqual(r["auteurs"], ["Saint-Exupéry, Antoine de"])
        self.assertTrue(r["resume"].startswith("Le récit des aventures"))
        self.assertEqual(len(appels), 1)
        self.assertEqual(appels[0]["timeout"], 8)

    def test_repli_open_library_si_bnf_vide(self):
        patch, appels = reseau(ol=OL)
        with patch:
            r = isbn_distant.chercher("9780140328721")
        self.assertEqual(r["source"], "Open Library")
        self.assertEqual((r["titre"], r["editeur"], r["annee"]), ("Fantastic Mr. Fox", "Puffin", 1988))
        self.assertEqual(r["auteurs"], ["Dahl, Roald"])
        self.assertIn("Animals", r["sujets"])
        self.assertLessEqual(len(r["sujets"]), 10)
        self.assertEqual(len(appels), 2)

    def test_isbn10_converti(self):
        self.assertEqual(isbn_distant.vers_isbn13("0140328726"), "9780140328721")
        patch, appels = reseau(ol=OL)
        with patch:
            self.assertEqual(isbn_distant.chercher("0-14-032872-6")["titre"], "Fantastic Mr. Fox")
        self.assertIn("9780140328721", str(appels[0]["params"]) + appels[0]["url"])

    def test_cache_evite_un_second_appel(self):
        patch, appels = reseau(bnf=BNF)
        with patch:
            isbn_distant.chercher("9782070612758")
            isbn_distant.chercher("9782070612758")
        self.assertEqual(len(appels), 1)
        patch, appels = reseau()
        with patch:
            self.assertIsNone(isbn_distant.chercher("9780306406157"))
            self.assertIsNone(isbn_distant.chercher("9780306406157"))
        self.assertEqual(len(appels), 2)  # BnF + Open Library une seule fois : le « rien » est aussi gardé

    def test_panne_non_gardee_en_cache(self):
        """Revue finale n° 2 : une coupure ne fige pas l'ISBN pour 24 h."""
        patch, _ = reseau(bnf=requests.ConnectionError("coupé"), ol=requests.Timeout("lent"))
        with patch:
            self.assertIsNone(isbn_distant.chercher("9782070612758"))
        patch, appels = reseau(bnf=BNF)
        with patch:
            self.assertEqual(isbn_distant.chercher("9782070612758")["titre"], "Le petit prince")
        self.assertEqual(len(appels), 1)

    def test_sources_en_panne_ou_bizarres(self):
        cas = {
            "délai": requests.Timeout("lent"),
            "connexion": requests.ConnectionError("coupé"),
            "http 500": Reponse(b"erreur", 500),
            "xml tronqué": Reponse(BNF[:500]),
            "json vide": Reponse(b"{}"),
            "json sans titre": Reponse(b'{"ISBN:9780306406157": {"authors": []}}'),
            "json invalide": Reponse(b"<html>"),
        }
        for nom, valeur in cas.items():
            with self.subTest(nom):
                cache.clear()
                patch, _ = reseau(bnf=valeur if nom != "json sans titre" else BNF_VIDE, ol=valeur)
                with patch:
                    self.assertIsNone(isbn_distant.chercher("9780306406157"))

    def test_seul_l_isbn_part(self):
        patch, appels = reseau(bnf=BNF)
        with patch:
            isbn_distant.chercher("9782070612758")
        a = appels[0]
        self.assertNotIn("cookies", a["kw"])
        self.assertNotIn("auth", a["kw"])
        valeurs = " ".join(str(v) for v in (a["params"] or {}).values())
        self.assertIn("9782070612758", valeurs)
        self.assertNotIn("@", valeurs + a["url"])


class FormulaireTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.force_login(bibliothecaire())
        self.url = reverse("gestion:notice_nouvelle")

    def test_formulaire_prerempli(self):
        patch, _ = reseau(bnf=BNF)
        with patch:
            r = self.client.post(self.url, {"action": "prefill", "isbn": "9782070612758"})
        self.assertEqual(r.status_code, 200)
        form = r.context["form"]
        self.assertFalse(form.is_bound)
        self.assertEqual(form.initial["titre"], "Le petit prince")
        self.assertEqual(form.initial["auteurs"], "Saint-Exupéry, Antoine de")
        self.assertEqual(form.initial["isbn"], "9782070612758")
        self.assertContains(r, "Notice trouvée (BnF)")
        self.assertContains(r, 'value="prefill"')

    def test_isbn_deja_au_catalogue(self):
        n = notice(titre="Le petit prince", isbn="9782070612758")
        patch, appels = reseau(bnf=BNF)
        with patch:
            r = self.client.post(self.url, {"action": "prefill", "isbn": "978-2-07-061275-8"})
        self.assertContains(r, reverse("gestion:notice", args=[n.pk]))
        self.assertContains(r, "déjà au catalogue")
        self.assertEqual(appels, [])

    def test_isbn_invalide_message(self):
        patch, appels = reseau()
        with patch:
            r = self.client.post(self.url, {"action": "prefill", "isbn": "123"})
        self.assertContains(r, "ISBN invalide")
        self.assertEqual(appels, [])

    def test_rien_trouve(self):
        patch, _ = reseau()
        with patch:
            r = self.client.post(self.url, {"action": "prefill", "isbn": "9780306406157"})
        self.assertContains(r, "Aucune notice trouvée")
        self.assertEqual(r.context["form"].initial.get("isbn"), "9780306406157")
