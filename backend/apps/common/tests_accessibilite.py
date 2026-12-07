"""Accessibilité (RGAA 4.1.2, niveau AA) : ce qui se vérifie dans le HTML rendu, sur toutes les pages.

Vérificateur maison (bibliothèque standard) : ni axe-core ni navigateur dans la suite. Contraste, focus et affichage
étroit : `tests_styles.py`. Clavier, zoom et lecteur d'écran : contrôle manuel consigné dans
`docs/accessibilite/audit-rgaa-2026-12.md`.

**Toute page HTML nouvelle entre dans `PAGES`** (sinon `test_pages_couvertes` échoue).
"""

import pathlib
import re
from collections import Counter
from datetime import date
from html.parser import HTMLParser

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import URLPattern, URLResolver, get_resolver, reverse

VIDES = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
BLOCS = {"div", "form", "table", "ul", "ol", "dl", "fieldset", "section", "h1", "h2", "h3", "h4", "h5", "h6", "p"}
CHAMPS_SANS_ETIQUETTE = {"hidden", "submit", "button", "reset", "image"}


class Verificateur(HTMLParser):
    def __init__(self, html: str):
        super().__init__(convert_charrefs=True)
        self.pile, self.ids, self.titres, self.etiquettes_pour = [], Counter(), [], set()
        self.champs, self.nommes, self.liens, self._ecarts = [], [], [], []
        self.groupes = {}  # name → (type, dans un fieldset avec legend ?)
        self.lang, self.title, self._dans_title, self._dans_label, self.mains = None, "", False, 0, 0
        self._fieldsets = []  # pile de [legend vue ?]
        self._formulaire = 0  # les cases de même nom ne forment un groupe que dans un même formulaire
        self._roles = []  # rôle de chaque élément de `pile`, dans le même ordre
        self._tableaux = []  # pile du nombre de th vus dans chaque tableau ouvert
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "title":
            self._dans_title = True
        elif tag == "main":
            self.mains += 1
        elif tag == "label":
            self._dans_label += 1
            if a.get("for"):
                self.etiquettes_pour.add(a["for"])
        elif tag == "fieldset":
            self._fieldsets.append([False])
        elif tag == "form":
            self._formulaire += 1
        elif tag == "legend" and self._fieldsets:
            self._fieldsets[-1][0] = True
        elif tag == "img" and "alt" not in a:
            self._ecarts.append(f"img sans alt ({a.get('src')})")
        elif tag == "table":
            self._tableaux.append(0)
        elif tag == "th":
            if self._tableaux:
                self._tableaux[-1] += 1
            if not a.get("scope"):
                self._ecarts.append("th sans scope")
        elif tag == "a" and "href" in a:
            self.liens.append(a["href"])
        if "id" in a:
            self.ids[a["id"]] += 1
        if tag in ("input", "select", "textarea") and a.get("type") not in CHAMPS_SANS_ETIQUETTE:
            self.champs.append((tag, a, self._dans_label > 0))
            if a.get("type") in ("checkbox", "radio") and a.get("name"):
                groupe = bool(self._fieldsets and self._fieldsets[-1][0])
                self.groupes.setdefault((self._formulaire, a["name"]), []).append(groupe)
        if tag in BLOCS and "p" in self.pile:
            self._ecarts.append(f"<{tag}> dans un <p>")
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6", "a", "button"):
            self.nommes.append([tag, a, ""])
        if a.get("role") == "alert" and "alert" in self._roles:
            self._ecarts.append(f"alerte imbriquée dans une autre (<{tag}>) : message annoncé deux fois")
        if tag not in VIDES:
            self.pile.append(tag)
            self._roles.append(a.get("role", ""))

    def handle_endtag(self, tag):
        if tag == "title":
            self._dans_title = False
        elif tag == "label":
            self._dans_label -= 1
        elif tag == "fieldset" and self._fieldsets:
            self._fieldsets.pop()
        elif tag == "table" and self._tableaux and self._tableaux.pop() == 0:
            self._ecarts.append("tableau sans en-tête (aucun th)")
        for i in range(len(self.nommes) - 1, -1, -1):
            if self.nommes[i][0] == tag:
                t, a, texte = self.nommes.pop(i)
                texte = " ".join(texte.split())
                if t[0] == "h":
                    self.titres.append((int(t[1]), texte))
                elif not texte and not a.get("aria-label"):
                    self._ecarts.append(f"<{t}> sans nom ({a.get('href') or a.get('name') or ''})")
                break
        if tag in self.pile:
            while self.pile:
                self._roles.pop()
                if self.pile.pop() == tag:
                    break

    def handle_data(self, data):
        if self._dans_title:
            self.title += data
        for n in self.nommes:
            n[2] += data

    def ecarts(self) -> list[str]:
        e = list(self._ecarts)
        if not self.lang:
            e.append("html sans lang")
        if not self.title.strip():
            e.append("title vide")
        e += [f"id dupliqué : {k}" for k, v in self.ids.items() if v > 1]
        for tag, a, dans_label in self.champs:
            if not (dans_label or a.get("id") in self.etiquettes_pour or a.get("aria-label") or a.get("aria-labelledby")):
                e.append(f"champ sans étiquette : {tag} name={a.get('name')}")
        for nom, dans in self.groupes.items():
            if len(dans) > 1 and not all(dans):
                e.append(f"groupe de cases sans fieldset/legend : {nom[1]}")
        h1 = [t for n, t in self.titres if n == 1]
        if len(h1) != 1:
            e.append(f"{len(h1)} h1")
        precedent = 0
        for n, t in self.titres:
            if n > precedent + 1:
                e.append(f"saut de titre h{precedent} → h{n} « {t[:40]} »")
            precedent = n
        if self.mains != 1:
            e.append(f"{self.mains} main")
        if not self.liens or self.liens[0] != "#contenu":
            e.append("lien d'évitement absent (premier lien vers #contenu)")
        elif "contenu" not in self.ids:
            e.append("cible #contenu absente")
        return e


def _gabarits_html():
    for config in settings.TEMPLATES:
        for racine in config.get("DIRS", []):
            yield from sorted(pathlib.Path(racine).rglob("*.html"))


# (profil, nom d'URL, clé de l'objet dans `self.objets` ou None[, chaîne de requête pour rendre une branche remplie])
PAGES = [
    ("anonyme", "accueil", None), ("anonyme", "confidentialite", None), ("anonyme", "accessibilite", None), ("anonyme", "catalogue:recherche", None),
    ("anonyme", "catalogue:notice", "notice"), ("anonyme", "comptes:connexion", None), ("anonyme", "comptes:connexion_locale", None),
    ("etudiant", "circulation:compte", None), ("etudiant", "acquisitions:suggerer", None), ("etudiant", "depots:mes_depots", None),
    ("etudiant", "depots:nouveau", None), ("etudiant", "depots:depot", "depot"), ("etudiant", "catalogue:liseuse", "ressource"),
    ("etudiant", "catalogue:notice", "revue"),
    ("personnel", "circulation:guichet", None), ("personnel", "gestion:accueil", None), ("personnel", "gestion:notice_nouvelle", None),
    ("personnel", "gestion:notice", "notice"), ("personnel", "gestion:notice_modifier", "notice"), ("personnel", "gestion:ressource", "ressource"),
    ("personnel", "gestion:export", None), ("personnel", "gestion:recolements", None), ("personnel", "gestion:recolement", "recolement"),
    ("personnel", "gestion:import", None), ("personnel", "statistiques:tableau", None), ("personnel", "depots_gestion:liste", None),
    ("personnel", "depots_gestion:depot", "depot"), ("personnel", "acquisitions_gestion:liste", None),
    ("personnel", "acquisitions_gestion:suggestion", "suggestion"), ("personnel", "periodiques:liste", None),
    ("personnel", "periodiques:abonnement", "abonnement"), ("personnel", "periodiques:retards", None),
    ("admin", "gestion:sites", None), ("admin", "circulation:regles", None), ("admin", "circulation:fermetures", None),
    ("admin", "comptes:habilitations", None), ("admin", "comptes:habilitations", None, "?q=a"),
]

# Routes sans page HTML à vérifier, avec la raison.
HORS_PARCOURS = {
    "couverture": "image de couverture, pas une page",
    "admin": "admin Django, hors de notre charte",
    "api": "API JSON (contrat docs/api-v1.md)",
    "oai": "XML OAI-PMH",
    "mobile_debut": "redirection du courtier mobile",
    "comptes:deconnexion": "POST, redirection",
    "comptes:oidc_debut": "redirection vers le fournisseur",
    "comptes:oidc_retour": "retour du fournisseur, redirection",
    "catalogue:fichier": "fichier PDF/EPUB",
    "catalogue:telecharger": "fichier PDF/EPUB",
    "depots:fichier": "fichier PDF",
    "gestion:ressource_ajouter": "POST seulement (formulaire dans gestion:notice)",
    "gestion:etiquettes": "PDF",
    "gestion:recolement_pdf": "PDF",
    "gestion:import_modele": "classeur xlsx",
    "circulation:reserver": "POST seulement (bouton dans la notice)",
}


def _noms_de_routes(motifs=None, espace=""):
    for m in motifs if motifs is not None else get_resolver().url_patterns:
        if isinstance(m, URLResolver):
            sous = f"{espace}{m.namespace}:" if m.namespace else espace
            if m.namespace in ("admin", "api"):
                yield m.namespace
                continue
            yield from _noms_de_routes(m.url_patterns, sous)
        elif isinstance(m, URLPattern) and m.name:
            yield f"{espace}{m.name}"


class Donnees(TestCase):
    def setUp(self):
        from apps.acquisitions import services as acquisitions
        from apps.catalogue import recolement, services as catalogue
        from apps.catalogue.models import ModeAcces, TypeDocument, Visibilite
        from apps.catalogue.tests.fabriques import admin_bu, bibliothecaire, notice, site_buc
        from apps.catalogue.tests.test_ressources import pdf
        from apps.circulation.tests.fabriques import etudiant
        from apps.depots.tests.fabriques import depot
        from apps.periodiques import services as periodiques

        self.profils = {"anonyme": None, "etudiant": etudiant(), "personnel": bibliothecaire(), "admin": admin_bu()}
        par = self.profils["personnel"]
        n = catalogue.creer_notice({"titre": "Hydrologie du Niger", "type_document": "LIVRE"},
                                   auteurs=["Issa, Aïcha"], sujets=["Eau"], par=par)
        catalogue.ajouter_exemplaires(n, 2, site=site_buc(), par=par)
        revue = notice(titre="Revue sahélienne", type_document=TypeDocument.REVUE)
        self.objets = {
            "notice": n,
            "revue": revue,
            "ressource": catalogue.ajouter_ressource(n, libelle="Texte intégral", visibilite=Visibilite.COMMUNAUTE,
                                                     mode=ModeAcces.LECTURE_SEULE, fichier=pdf(), par=par),
            "abonnement": periodiques.creer_abonnement(revue, periodicite="MENSUELLE", debut=date(2027, 1, 15), site=site_buc(), par=par),
            "recolement": recolement.ouvrir(site_buc(), par=self.profils["admin"]),
            "suggestion": acquisitions.suggerer(self.profils["etudiant"], titre="Atlas du Niger"),
            "depot": depot(self.profils["etudiant"]),
        }

    def connecter(self, profil):
        self.client.logout()
        if self.profils[profil] is not None:
            self.client.force_login(self.profils[profil])

    def verifier(self, reponse, url):
        self.assertEqual(reponse.status_code, 200, url)
        self.assertEqual(Verificateur(reponse.content.decode()).ecarts(), [], url)


class VerificateurTests(TestCase):
    PAGE = ('<html lang="fr"><head><title>T</title></head><body><a href="#contenu">Aller</a>'
            '<main id="contenu"><h1>Titre</h1>{}</main></body></html>')

    def ecarts(self, corps):
        return Verificateur(self.PAGE.format(corps)).ecarts()

    def test_verificateur(self):
        self.assertEqual(self.ecarts('<h2>A</h2><label for="x">X</label><input id="x"><table><tr><th scope="col">C</th></tr></table>'), [])
        cas = {
            "<table><tr><th>C</th></tr></table>": "scope",
            '<input name="q">': "étiquette",
            '<img src="a.png">': "alt",
            "<h3>Saut</h3>": "saut",
            "<h1>Deux</h1>": "2 h1",
            '<a href="/x"></a>': "sans nom",
            "<button></button>": "sans nom",
            "<p><div>bloc</div></p>": "dans un <p>",
            '<span id="contenu"></span>': "dupliqué",
            '<label><input type="checkbox" name="c"> A</label><label><input type="checkbox" name="c"> B</label>': "fieldset",
            '<div role="alert"><ul role="alert"><li>x</li></ul></div>': "alerte imbriquée",
            "<table><tr><td>x</td></tr></table>": "tableau sans en-tête",
        }
        for fragment, attendu in cas.items():
            with self.subTest(fragment):
                self.assertTrue(any(attendu in e for e in self.ecarts(fragment)), self.ecarts(fragment))
        groupe = '<fieldset><legend>Choix</legend><label><input type="checkbox" name="c"> A</label><label><input type="checkbox" name="c"> B</label></fieldset>'
        self.assertEqual(self.ecarts(groupe), [])
        self.assertIn("lien d'évitement absent (premier lien vers #contenu)",
                      Verificateur('<html lang="fr"><title>T</title><main><h1>x</h1></main></html>').ecarts())


class PagesTests(Donnees):
    def test_toutes_les_pages(self):
        for profil, nom, cle, *requete in PAGES:
            self.connecter(profil)
            url = reverse(nom, args=[self.objets[cle].pk] if cle else []) + "".join(requete)
            with self.subTest(profil=profil, url=url):
                self.verifier(self.client.get(url), url)

    def test_formulaires_invalides(self):
        cas = [
            ("personnel", "gestion:notice_nouvelle", {"titre": "", "langue": "Français", "type_document": "LIVRE", "nombre_exemplaires": 1}),
            ("etudiant", "acquisitions:suggerer", {"titre": "Atlas", "isbn": "123"}),
            ("etudiant", "depots:nouveau", {"titre": ""}),  # un POST vide laisserait le formulaire non lié
            ("personnel", "periodiques:liste", {"fournisseur": ""}),
            ("anonyme", "comptes:connexion_locale", {"username": "admin", "password": "faux"}),
        ]
        for profil, nom, donnees in cas:
            self.connecter(profil)
            url = reverse(nom)
            with self.subTest(url=url):
                r = self.client.post(url, donnees)
                self.verifier(r, url)
                html = r.content.decode()
                self.assertTrue('role="alert"' in html or 'aria-invalid="true"' in html, url)

    def test_messages_annonces(self):
        from apps.catalogue.models import Exemplaire

        self.connecter("personnel")
        url = reverse("circulation:guichet")
        self.client.post(url, {"action": "lecteur", "code": self.profils["etudiant"].sub})
        code = Exemplaire.objects.filter(notice=self.objets["notice"]).first().code_barres
        r = self.client.post(url, {"action": "preter", "code": code}, follow=True)
        self.assertRegex(r.content.decode(), r'<li class="message success"[^>]*role="status"[^>]*>Prêté')
        r = self.client.post(url, {"action": "retour", "code": "EX9999999"}, follow=True)
        self.assertRegex(r.content.decode(), r'<li class="message error"[^>]*role="alert"')
        self.verifier(r, url)

    def test_champs_obligatoires_signales(self):
        self.connecter("personnel")
        html = self.client.get(reverse("gestion:notice_nouvelle")).content.decode()
        self.assertRegex(html, r'<div class="requis">\s*<label for="id_titre"')
        self.assertIn("Les champs marqués d'un astérisque (*) sont obligatoires.", html)

    def test_pages_couvertes(self):
        couvertes = {page[1] for page in PAGES}
        manquantes = sorted(n for n in set(_noms_de_routes()) if n not in couvertes and n not in HORS_PARCOURS)
        self.assertEqual(manquantes, [], "Page HTML hors du parcours d'accessibilité : l'ajouter à PAGES (ou à HORS_PARCOURS, avec la raison).")


class GabaritsTests(TestCase):
    def test_th_ont_un_scope(self):
        fautifs = [f"{g}:{i}" for g in _gabarits_html() for i, l in enumerate(g.read_text().splitlines(), 1)
                   if re.search(r"<th(?![^>]*\bscope=)[\s>]", l)]
        self.assertEqual(fautifs, [])

    def test_aucun_as_p(self):
        fautifs = [f"{g}:{i}" for g in _gabarits_html() for i, l in enumerate(g.read_text().splitlines(), 1)
                   if re.search(r"\.as_(p|table|ul)\b", l)]
        self.assertEqual(fautifs, [], "Rendre les formulaires avec as_div (fieldset/legend pour les groupes de cases).")


class DeclarationTests(Donnees):
    @override_settings(CONTACT_BIBLIOTHEQUE="accessibilite@bu.example")
    def test_declaration(self):
        r = self.client.get(reverse("accessibilite"))
        self.assertContains(r, "partiellement conforme")
        self.assertContains(r, "RGAA 4.1.2")
        self.assertContains(r, 'href="mailto:accessibilite@bu.example"')

    def test_lien_dans_le_pied(self):
        lien = f'href="{reverse("accessibilite")}"'
        self.connecter("personnel")
        for url in (reverse("accueil"), reverse("catalogue:notice", args=[self.objets["notice"].pk]), reverse("gestion:accueil")):
            with self.subTest(url=url):
                self.assertRegex(self.client.get(url).content.decode(), rf'<footer class="pied">.*{lien}[^>]*>Accessibilité : partiellement conforme</a>')
