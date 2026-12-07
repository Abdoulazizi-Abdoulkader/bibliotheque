# Bibliothèque UDDM — lot 3 (catalogue) — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Le catalogue des ouvrages papier : saisie rapide d'une notice et de ses exemplaires, import Excel, étiquettes code-barres en PDF, recherche publique avec disponibilité par site.

**Architecture:** App `apps.catalogue`. Modèles `Site`, `Auteur`, `Sujet`, `Notice` (+ `NoticeAuteur` ordonné), `Exemplaire`, `Compteur`. Toute écriture passe par `services.py` (journalisée) ; la recherche par `recherche.py` ; les pages publiques (`views_public.py`) sont ouvertes aux anonymes, le back-office (`views_gestion.py`, `/gestion/`) est réservé aux habilitations `bibliothecaire` et `admin_bu`.

**Tech Stack:** Django 5.2, openpyxl 3.1.5 (import), reportlab 4.5.1 (étiquettes, `reportlab.graphics.barcode.code128`), Pillow (couverture). Aucune dépendance nouvelle.

**Spec:** `docs/superpowers/specs/2026-12-06-bibliotheque-design.md` (section *Catalogue*). Lots 1-2 : `docs/superpowers/plans/2026-12-06-lots-1-2-socle-comptes.md`, `CLAUDE.md`.

## Global Constraints

- Contraintes des lots 1-2 inchangées : français accentué partout, `{# #}` sur une ligne, jamais `|safe`, logique dans `services.py`, `ServiceError(message, code=…)`, `journaliser` ne lève jamais, droits par `apps.comptes.habilitations` uniquement.
- `type_document` : `LIVRE`, `MEMOIRE`, `THESE`, `COURS`, `REVUE`, `ARTICLE`, `RAPPORT` (libellés : Livre, Mémoire, Thèse, Cours, Revue, Article, Rapport).
- Statuts d'exemplaire : `DISPONIBLE`, `PRETE`, `RESERVE`, `EN_REPARATION`, `PERDU`, `RETIRE`. **`PRETE` et `RESERVE` ne se posent que par la circulation (lot 5)**, jamais depuis le back-office du catalogue.
- Codes-barres d'exemplaire : `EX` + 7 chiffres (`EX0000001`), uniques, attribués en série. Le préfixe `EX` les distingue au guichet des matricules (`UDDM…`) scannés sur la carte du lecteur.
- Site initial : « BU centrale » (code `BUC`), créé par migration de données.
- Back-office : `habilitation_requise("bibliothecaire", "admin_bu")` ; gestion des sites : `admin_bu` seul.
- **Décision de ce plan (écart à la conception)** : la conception prévoyait MariaDB FULLTEXT. On lui substitue un champ dénormalisé `Notice.texte_recherche` (minuscules, sans accents) interrogé terme à terme par `contains` : portable SQLite/MariaDB, et insensible aux accents (« memoire » trouve « Mémoire »), ce que FULLTEXT avec la collation par défaut ne garantit pas sur les mots courts. Suffisant pour le fonds d'une BU (quelques dizaines de milliers de notices) ; FULLTEXT reste une optimisation possible plus tard.

## Review Focus

1. **Accents et casse dans la recherche** : « memoire agronomie » trouve « Mémoire de fin d'études — Agronomie ». → `test_recherche_insensible_aux_accents_et_a_la_casse` (Task 3).
2. **Fichier Excel imparfait** (titre vide, ISBN faux, année en lettres, type inconnu, lignes vides intercalées, colonnes dans le désordre) → **rien n'est écrit**, chaque erreur est listée avec son numéro de ligne Excel ; les lignes entièrement vides sont ignorées. → `test_import_tout_ou_rien_avec_erreurs_par_ligne`, `test_lignes_vides_ignorees`, `test_colonnes_dans_le_desordre` (Task 6).
3. **Notice sans exemplaire, ou exemplaires tous retirés/perdus** → la page publique affiche « Aucun exemplaire disponible » ; `RETIRE` et `PERDU` ne sont jamais comptés comme exemplaires du fonds. → `test_disponibilite_exclut_retires_et_perdus`, `test_notice_sans_exemplaire` (Task 3).
4. **Deux bibliothécaires saisissent en même temps** → aucun code-barres en double (compteur verrouillé + contrainte d'unicité). → `test_codes_en_serie_sans_trou_ni_doublon` (Task 2) ; la concurrence réelle n'est pas reproductible sous SQLite : le verrou `select_for_update` sur `Compteur` est l'invariant à relire.
5. **Planche d'étiquettes déjà entamée** (`depart` = position de la première étiquette libre) et demandes absurdes (`depart` hors 1-24, liste vide ou > 500 exemplaires, identifiant inexistant) → 400 avec message, jamais 500. → `test_etiquettes_parametres_invalides` (Task 5).

---

## Structure des fichiers

```
backend/apps/common/texte.py                         # normaliser()
backend/apps/catalogue/
  apps.py  models.py  admin.py
  isbn.py                 # normaliser_isbn / isbn_valide
  services.py             # creer_notice, modifier_notice, ajouter_exemplaires, changer_statut
  recherche.py            # rechercher(q, filtres) -> QuerySet ; disponibilite(notice)
  etiquettes.py           # planche_pdf(exemplaires, depart) -> bytes
  import_excel.py         # lire_classeur(fichier) -> Analyse ; importer(analyse, par) -> Bilan
  forms.py  views_public.py  views_gestion.py  urls.py
  migrations/0001_initial.py  0002_site_bu_centrale.py
  tests/{__init__,fabriques,test_isbn,test_modeles,test_services,test_recherche,test_pages,test_gestion,test_etiquettes,test_import}.py
backend/templates/catalogue/{recherche,notice}.html
backend/templates/gestion/{accueil,notice_form,notice,sites,import,import_apercu}.html
```

---

### Task 1: Modèles, normalisation du texte, ISBN

**Files:**
- Create: `backend/apps/common/texte.py`, `backend/apps/catalogue/{__init__,apps,models,admin,isbn}.py`, migrations `0001`, `0002_site_bu_centrale` (RunPython, réversible), `backend/apps/catalogue/tests/{__init__,fabriques,test_isbn,test_modeles}.py`
- Modify: `settings/base.py` (`INSTALLED_APPS += ["apps.catalogue"]`), `backend/apps/common/tests.py` (tests de `normaliser`)

**Interfaces:**
- Produces:
  - `normaliser(texte: str | None) -> str` (`apps/common/texte.py`) : NFKD sans diacritiques, minuscules, espaces/ponctuation (`’'-–—_,;:./()«»"`) réduits à une espace, bords rognés. `None` → `""`.
  - `normaliser_isbn(brut: str) -> str` (retire espaces et tirets, `x` → `X`) ; `isbn_valide(isbn: str) -> bool` (ISBN-10 avec clé `X` admise, ou ISBN-13 préfixe 978/979, sommes de contrôle).
  - `TypeDocument(TextChoices)`, `StatutExemplaire(TextChoices)` (valeurs ci-dessus).
  - `Site(code CharField(10) unique, libelle CharField(150), actif bool défaut True)`.
  - `Auteur(nom CharField(200), nom_normalise CharField(200) unique)` — `save()` pose `nom_normalise = normaliser(nom)`.
  - `Sujet(libelle CharField(150), libelle_normalise unique)` — idem.
  - `Notice(titre 300, sous_titre 300 blank, editeur 200 blank, annee PositiveSmallIntegerField null, isbn CharField(13) blank db_index, langue CharField(30) défaut "Français", type_document défaut LIVRE, cote CharField(50) blank, resume TextField blank, couverture ImageField(upload_to="couvertures/", blank), sujets M2M Sujet blank, cree_le auto, modifie_le auto, texte_recherche TextField blank editable=False)` ; `auteurs` via `NoticeAuteur(notice, auteur, rang PositiveSmallIntegerField)`, `unique_together (notice, rang)`, ordre par `rang`. Méthodes : `auteurs_ordonnes() -> list[Auteur]`, `recalculer_texte_recherche() -> None` (normalise titre, sous-titre, auteurs, sujets, éditeur, ISBN, cote, résumé ; sauvegarde le seul champ).
  - `Exemplaire(notice FK CASCADE related_name="exemplaires", code_barres CharField(20) unique, site FK PROTECT, cote CharField(50) blank, etat CharField(200) blank, statut défaut DISPONIBLE, cree_le auto)` ; propriété `cote_effective` (sa cote, sinon celle de la notice).
  - `Compteur(nom CharField(30) unique, valeur PositiveIntegerField défaut 0)`.
  - `fabriques.py` (tests) : `notice(**champs) -> Notice`, `exemplaire(notice, **champs) -> Exemplaire`, `bibliothecaire() -> Lecteur` (lecteur ENT + habilitation), `admin_bu() -> Lecteur`.

- [ ] **Step 1: Tests**

```python
# common/tests.py
def test_normaliser(self):
    self.assertEqual(normaliser("  Mémoire  de fin d’études — AGRONOMIE "), "memoire de fin d etudes agronomie")
    self.assertEqual(normaliser(None), "")
# catalogue/tests/test_isbn.py
def test_isbn13_valide(self): self.assertTrue(isbn_valide(normaliser_isbn("978-2-07-036822-8")))
def test_isbn10_avec_x(self): self.assertTrue(isbn_valide(normaliser_isbn("2-86889-006-x")))  # clé X
def test_isbn_faux(self): self.assertFalse(isbn_valide("9782070368229"))
def test_isbn_longueur(self): self.assertFalse(isbn_valide("12345"))
# catalogue/tests/test_modeles.py
def test_site_bu_centrale_present(self): self.assertTrue(Site.objects.filter(code="BUC", libelle="BU centrale").exists())
def test_auteur_dedoublonne_par_forme_normalisee(self):  # "Issa, Aïcha" puis "ISSA, Aicha" → IntegrityError
def test_cote_effective(self):  # exemplaire sans cote → cote de la notice
def test_auteurs_ordonnes(self):  # rangs 2 puis 1 insérés → ordre [rang1, rang2]
```
- [ ] **Step 2: Échec** — `python manage.py test apps.catalogue apps.common`.
- [ ] **Step 3: Implémenter** ; `makemigrations catalogue` puis `makemigrations catalogue --empty -n site_bu_centrale` (RunPython `get_or_create(code="BUC", defaults={"libelle": "BU centrale"})`, inverse : rien). `admin.py` : enregistrer `Site`, `Notice` (inline `NoticeAuteur`), `Exemplaire` en lecture.
- [ ] **Step 4: Vérifier** — `python manage.py test` → tout OK.
- [ ] **Step 5: Commit** — `feat(catalogue): modèles du catalogue, normalisation du texte, contrôle des ISBN`

### Task 2: Services d'écriture du catalogue

**Files:**
- Create: `backend/apps/catalogue/services.py`, `backend/apps/catalogue/tests/test_services.py`

**Interfaces:**
- Consumes: modèles et `normaliser`, `isbn_valide` (Task 1) ; `ServiceError`, `journaliser`.
- Produces:
  - `creer_notice(donnees: dict, *, auteurs: list[str], sujets: list[str], par) -> Notice` — `donnees` : champs de `Notice` hors relations. Titre vide → `ServiceError(code="titre_requis")` ; ISBN non vide et invalide → `"isbn_invalide"` (stocké normalisé) ; année hors 1450..année courante + 1 → `"annee_invalide"`. Auteurs/sujets : chaînes rognées, vides ignorées, retrouvés par forme normalisée sinon créés, rangs 1..n dans l'ordre donné, doublons retirés. Appelle `recalculer_texte_recherche()`. Journal `notice_creee`.
  - `modifier_notice(notice, donnees, *, auteurs, sujets, par) -> Notice` — mêmes règles, remplace auteurs et sujets. Journal `notice_modifiee`.
  - `ajouter_exemplaires(notice, nombre: int, *, site: Site, cote: str = "", par) -> list[Exemplaire]` — `1 <= nombre <= 200` sinon `"nombre_invalide"` ; site inactif → `"site_inactif"`. Codes par `prochains_codes(nombre)`. Journal `exemplaires_ajoutes` (détail : nombre et premier/dernier code).
  - `prochains_codes(nombre: int) -> list[str]` — **dans `transaction.atomic()`**, `Compteur.objects.select_for_update().get_or_create(nom="exemplaire")`, incrémente de `nombre`, renvoie `EX` + 7 chiffres.
  - `changer_statut(exemplaire, statut: str, *, par, motif: str = "") -> Exemplaire` — statuts autorisés depuis le back-office : `DISPONIBLE`, `EN_REPARATION`, `PERDU`, `RETIRE` ; `PRETE`/`RESERVE` → `ServiceError(code="statut_reserve_a_la_circulation")` ; un exemplaire actuellement `PRETE` ou `RESERVE` ne change pas ici → `"exemplaire_en_circulation"`. Journal `statut_exemplaire` (ancien → nouveau, motif).
  - Tous exigent `a_habilitation(par, "bibliothecaire", "admin_bu")` sinon `ServiceError(code="interdit")`.

- [ ] **Step 1: Tests**

```python
def test_creer_notice_avec_auteurs_ordonnes_et_sujets(self):
    n = creer_notice({"titre": "Agronomie sahélienne", "annee": 2019}, auteurs=["Issa, Aïcha", "Garba, Moussa"], sujets=["Agronomie", "Sahel"], par=self.biblio)
    self.assertEqual([a.nom for a in n.auteurs_ordonnes()], ["Issa, Aïcha", "Garba, Moussa"])
    self.assertIn("agronomie sahelienne", n.texte_recherche); self.assertIn("issa", n.texte_recherche)
def test_auteur_existant_reutilise(self):  # "ISSA, Aicha" ensuite → Auteur.objects.count() == 1
def test_titre_requis(self): ...           # code "titre_requis"
def test_isbn_invalide(self): ...          # "isbn_invalide" ; un ISBN valide avec tirets est stocké sans tirets
def test_annee_invalide(self): ...         # 1200 et année courante + 2 refusées
def test_modifier_remplace_auteurs(self): ...
def test_codes_en_serie_sans_trou_ni_doublon(self):
    a = ajouter_exemplaires(n, 3, site=buc, par=self.biblio); b = ajouter_exemplaires(n, 2, site=buc, par=self.biblio)
    self.assertEqual([e.code_barres for e in a + b], ["EX0000001", "EX0000002", "EX0000003", "EX0000004", "EX0000005"])
def test_nombre_invalide(self): ...        # 0 et 201 → "nombre_invalide"
def test_site_inactif(self): ...
def test_statut_pret_interdit_ici(self): ... # changer_statut(e, "PRETE") → "statut_reserve_a_la_circulation"
def test_exemplaire_prete_intouchable(self): ... # e.statut = PRETE (posé directement) → "exemplaire_en_circulation"
def test_retirer_un_exemplaire(self): ...  # statut RETIRE, journal statut_exemplaire avec le motif
def test_lecteur_sans_droit_refuse(self): ...  # étudiant → "interdit" pour chaque service
```
- [ ] **Step 2: Échec**, **Step 3: Implémenter**, **Step 4: `python manage.py test apps.catalogue`** → OK.
- [ ] **Step 5: Commit** — `feat(catalogue): services de saisie, codes-barres en série, statuts d'exemplaire`

### Task 3: Recherche et pages publiques

**Files:**
- Create: `backend/apps/catalogue/{recherche,views_public,urls}.py`, `templates/catalogue/{recherche,notice}.html`, `backend/apps/catalogue/tests/{test_recherche,test_pages}.py`
- Modify: `bibliotheque_uddm/urls.py` (`path("catalogue/", include("apps.catalogue.urls"))`), `templates/accueil.html` (champ de recherche → `catalogue:recherche`), `static/css/bibliotheque.css`

**Interfaces:**
- Consumes: modèles (Task 1) ; fabriques et `creer_notice` (Task 2) pour les données de test.
- Produces:
  - `rechercher(q: str = "", *, type_document: str = "", annee_min: int | None = None, annee_max: int | None = None, site: str = "", disponible: bool = False) -> QuerySet[Notice]` — chaque terme de `normaliser(q)` doit figurer dans `texte_recherche` (ET) ; `site` = code de site (au moins un exemplaire hors `RETIRE`/`PERDU` dans ce site) ; `disponible` = au moins un exemplaire `DISPONIBLE` ; `distinct()` ; tri : `-cree_le` sans `q`, sinon `titre`. `prefetch_related` auteurs.
  - `disponibilite(notice) -> list[dict]` — par site, `{"site": Site, "total": int, "disponibles": int}`, `total` hors `RETIRE`/`PERDU`, sites sans exemplaire omis, ordre par libellé.
  - Vues (`app_name = "catalogue"`) : `recherche` `/catalogue/` (GET `q`, `type`, `annee_min`, `annee_max`, `site`, `disponible`, `page` ; 20 par page ; paramètres numériques invalides ignorés, jamais d'erreur) ; `notice` `/catalogue/notice/<int:pk>/` (404 si absente) : titre, auteurs, éditeur, année, ISBN, cote, sujets (liens vers la recherche), résumé, couverture, tableau de disponibilité ou « Aucun exemplaire disponible ».

- [ ] **Step 1: Tests**

```python
def test_recherche_insensible_aux_accents_et_a_la_casse(self):
    n = creer_notice({"titre": "Mémoire de fin d'études — Agronomie"}, auteurs=[], sujets=[], par=b)
    self.assertEqual(list(rechercher("memoire AGRONOMIE")), [n])
def test_tous_les_termes_requis(self): ...       # "agronomie physique" ne trouve pas la notice ci-dessus
def test_recherche_par_auteur_et_sujet(self): ...
def test_filtre_type_et_annees(self): ...
def test_filtre_disponible(self): ...            # notice dont l'unique exemplaire est EN_REPARATION exclue
def test_filtre_site(self): ...
def test_sans_q_les_plus_recentes_d_abord(self): ...
def test_disponibilite_exclut_retires_et_perdus(self):
    # BUC : 1 DISPONIBLE, 1 PRETE, 1 RETIRE, 1 PERDU → [{"site": buc, "total": 2, "disponibles": 1}]
def test_notice_sans_exemplaire(self):  # page → 200, contient "Aucun exemplaire disponible"
def test_pages_ouvertes_aux_anonymes(self): ...  # recherche et notice → 200 sans connexion
def test_parametres_invalides_ignores(self): ... # ?annee_min=abc&page=zz → 200
def test_notice_inexistante_404(self): ...
def test_pagination_20(self): ...                # 25 notices → 20 en page 1, 5 en page 2
```
- [ ] **Step 2: Échec**, **Step 3: Implémenter**, **Step 4: `python manage.py test apps.catalogue`** → OK.
- [ ] **Step 5: Commit** — `feat(catalogue): recherche sans accents et pages publiques avec disponibilité par site`

### Task 4: Back-office — saisie rapide, modification, exemplaires, sites

**Files:**
- Create: `backend/apps/catalogue/{forms,views_gestion}.py`, `backend/apps/comptes/context_processors.py`, `templates/gestion/{accueil,notice_form,notice,sites}.html`, `backend/apps/catalogue/tests/test_gestion.py`
- Modify: `backend/apps/catalogue/urls.py` (ou `urls_gestion.py` monté sur `gestion/`), `bibliotheque_uddm/urls.py`, `templates/base.html` (lien « Gestion » si `droits.gestion`), `settings/base.py` (context processor `apps.comptes.context_processors.droits(request) -> {"droits": {"gestion": bool, "admin_bu": bool}}`, calculés par `a_habilitation`)

**Interfaces:**
- Consumes: services (Task 2), `habilitation_requise`, `a_habilitation`.
- Produces (`app_name = "gestion"`, préfixe `/gestion/`) :
  - `accueil` `/gestion/` : dernières notices saisies + liens.
  - `notice_nouvelle` `/gestion/notices/nouvelle/` : **saisie rapide** — formulaire `NoticeForm` (champs de la notice ; `auteurs` et `sujets` en zones de texte, **une entrée par ligne**) + `nombre_exemplaires` (0..200, défaut 1) + `site` (sites actifs, défaut BUC) + `cote_exemplaires` (facultatif). POST valide → `creer_notice` puis `ajouter_exemplaires` dans **une seule transaction**, redirection vers `gestion:notice` avec message « Notice enregistrée, N exemplaire(s) : EX… à EX… » ; `ServiceError` → erreur rattachée au formulaire, rien n'est écrit.
  - `notice` `/gestion/notices/<pk>/` : fiche, liste des exemplaires (code, site, cote, statut), formulaire « ajouter des exemplaires », formulaire de statut par exemplaire (statuts autorisés uniquement, motif), lien étiquettes (Task 5).
  - `notice_modifier` `/gestion/notices/<pk>/modifier/`.
  - `sites` `/gestion/sites/` (**`admin_bu` seul**) : liste, création (code, libellé), activer/désactiver. Un site désactivé ne reçoit plus d'exemplaires (déjà garanti par `ajouter_exemplaires`).
  - `NoticeForm.clean_isbn` normalise et valide (message « ISBN invalide »).

- [ ] **Step 1: Tests**

```python
def test_gestion_reservee(self):  # anonyme → connexion ; étudiant → 403 ; bibliothécaire → 200
def test_saisie_rapide_cree_notice_et_exemplaires(self):
    r = self.client.post(url_nouvelle, {"titre": "Hydrologie", "auteurs": "Issa, Aïcha\nGarba, Moussa", "sujets": "Eau", "type_document": "LIVRE", "langue": "Français", "nombre_exemplaires": 3, "site": buc.pk})
    n = Notice.objects.get(); self.assertEqual(n.exemplaires.count(), 3); self.assertRedirects(r, reverse("gestion:notice", args=[n.pk]))
def test_saisie_isbn_faux_n_ecrit_rien(self):  # 200, "ISBN invalide", Notice.objects.count() == 0
def test_saisie_sans_exemplaire(self): ...      # nombre_exemplaires=0 → notice seule
def test_modifier_notice(self): ...
def test_changer_statut_depuis_la_fiche(self): ...   # RETIRE avec motif
def test_statut_prete_absent_du_formulaire(self): ...  # POST statut=PRETE → message d'erreur, statut inchangé
def test_sites_reserves_admin_bu(self): ...      # bibliothécaire → 403 ; admin → crée "BUFSA"
def test_lien_gestion_dans_l_entete(self): ...   # visible pour un bibliothécaire, absent pour un étudiant
```
- [ ] **Step 2: Échec**, **Step 3: Implémenter**, **Step 4: `python manage.py test`** → OK ; `grep -rn '{#' templates/ | grep -v '#}'` vide.
- [ ] **Step 5: Commit** — `feat(catalogue): back-office de saisie rapide, exemplaires et sites`

### Task 5: Planches d'étiquettes code-barres (PDF)

**Files:**
- Create: `backend/apps/catalogue/etiquettes.py`, `backend/apps/catalogue/tests/test_etiquettes.py`
- Modify: `views_gestion.py`, urls (`gestion:etiquettes`), `templates/gestion/notice.html` (bouton « Imprimer les étiquettes » avec choix de `depart`)

**Interfaces:**
- Produces:
  - Constantes : planche A4, **3 colonnes × 8 lignes = 24 étiquettes de 70 × 37 mm**, marges haut/bas 4,5 mm, aucune marge latérale.
  - `planche_pdf(exemplaires: list[Exemplaire], depart: int = 1) -> bytes` — commence à la position `depart` (1..24) de la première page, enchaîne les pages ; chaque étiquette : Code 128 du `code_barres` (`reportlab.graphics.barcode.code128.Code128`, `barHeight` 12 mm), code en clair, `cote_effective`, titre tronqué à 40 caractères, « BU UDDM ». `ValueError` si `depart` hors bornes ou liste vide.
  - Vue `etiquettes` `/gestion/etiquettes.pdf` (GET `exemplaires=1,2,3` **ou** `notice=<pk>`, `depart`) : ordre conservé, au plus 500 exemplaires ; réponse `application/pdf`, `Content-Disposition: inline; filename="etiquettes.pdf"` ; paramètres invalides, identifiants inconnus, liste vide ou trop longue → **400** avec message texte, jamais 500. Exemplaires `RETIRE` exclus d'office quand on passe `notice=`.

- [ ] **Step 1: Tests**

```python
def test_planche_produit_un_pdf(self):
    pdf = planche_pdf([e1, e2, e3]); self.assertTrue(pdf.startswith(b"%PDF")); self.assertIn(b"EX0000001", pdf_texte(pdf))
def test_depart_decale_et_pages_multiples(self): ...  # 30 exemplaires, depart=20 → 2 pages (reportlab : compter b"/Type /Page")
def test_depart_hors_bornes(self): ...                # ValueError pour 0 et 25
def test_vue_etiquettes_par_notice(self): ...         # 200, application/pdf ; exemplaire RETIRE absent
def test_etiquettes_parametres_invalides(self):
    for q in ["exemplaires=abc", "exemplaires=999999", "exemplaires=", "depart=30&notice=1", f"exemplaires={','.join(['1']*501)}"]:
        self.assertEqual(self.client.get(f"{url}?{q}").status_code, 400)
def test_etiquettes_reservees(self): ...              # étudiant → 403
```
`planche_pdf` crée toujours son `Canvas` avec `pageCompression=0` (la taille n'est pas un enjeu) : le texte des étiquettes se lit alors dans les octets du PDF, et `pdf_texte(pdf)` vaut `pdf` lui-même.
- [ ] **Step 2: Échec**, **Step 3: Implémenter**, **Step 4: `python manage.py test apps.catalogue`** → OK ; ouvrir une planche générée (`/tmp/…/etiquettes.pdf` dans le scratchpad) et vérifier visuellement l'alignement.
- [ ] **Step 5: Commit** — `feat(catalogue): planches d'étiquettes code-barres en PDF`

### Task 6: Import Excel des notices

**Files:**
- Create: `backend/apps/catalogue/import_excel.py`, `templates/gestion/{import,import_apercu}.html`, `backend/apps/catalogue/tests/test_import.py`
- Modify: `views_gestion.py`, urls (`gestion:import`, `gestion:import_modele`), `templates/gestion/accueil.html`

**Interfaces:**
- Consumes: `creer_notice`, `ajouter_exemplaires`, `normaliser_isbn`, `isbn_valide`, `TypeDocument`, `Site`.
- Produces:
  - Colonnes reconnues (en-tête en ligne 1, **ordre libre**, en-têtes comparés par `normaliser`) : `titre`*, `sous_titre`, `auteurs` (séparés par « ; »), `editeur`, `annee`, `isbn`, `langue`, `type` (libellé ou code de `TypeDocument`, défaut Livre), `cote`, `sujets` (« ; »), `resume`, `exemplaires` (entier 0..200, défaut 1), `site` (code, défaut BUC). Colonne inconnue → ignorée et signalée en avertissement. `titre` absent de l'en-tête → erreur de fichier.
  - `@dataclass Ligne(numero: int, donnees: dict, auteurs: list[str], sujets: list[str], exemplaires: int, site_code: str, notice_existante_id: int | None)` ; `@dataclass Analyse(lignes: list[Ligne], erreurs: list[str], avertissements: list[str])`.
  - `lire_classeur(fichier) -> Analyse` — `openpyxl.load_workbook(read_only=True, data_only=True)`, première feuille ; ignore les lignes entièrement vides ; **au plus 2 000 lignes** (au-delà : erreur de fichier) ; erreurs préfixées « Ligne N : » (numéro Excel). **ISBN déjà au catalogue → la ligne ajoute ses exemplaires à la notice existante** (`notice_existante_id`), avertissement « Ligne N : ISBN déjà au catalogue, exemplaires ajoutés à « titre » » ; même ISBN deux fois dans le fichier → erreur. Fichier illisible (pas un .xlsx) → `Analyse` avec une erreur, jamais d'exception.
  - `importer(analyse: Analyse, *, par) -> dict` — refuse (`ServiceError(code="analyse_en_erreur")`) si `analyse.erreurs` ; **une seule transaction** ; renvoie `{"notices": int, "exemplaires": int, "premier_code": str | None, "dernier_code": str | None, "ids_exemplaires": list[int]}`.
  - Vues : `import` `/gestion/import/` — POST fichier → `lire_classeur` ; erreurs → page avec la liste, rien n'est écrit ; sinon aperçu (nombre de notices, d'exemplaires, 20 premières lignes, avertissements) et analyse gardée en session (sérialisée en JSON, clé `import_catalogue`) ; POST `confirmer` → `importer`, message de bilan, lien vers les étiquettes des exemplaires créés. `import_modele` `/gestion/import/modele.xlsx` : classeur vide avec les en-têtes et une ligne d'exemple.

- [ ] **Step 1: Tests** (classeurs construits en mémoire avec openpyxl dans une fonction `classeur(lignes, entetes=…)`)

```python
def test_import_simple(self):
    a = lire_classeur(classeur([["Hydrologie", "Issa, Aïcha; Garba, Moussa", 2019, "", "Livre", 2, "BUC"]], entetes=["titre", "auteurs", "annee", "isbn", "type", "exemplaires", "site"]))
    self.assertEqual(a.erreurs, []); bilan = importer(a, par=b)
    self.assertEqual((bilan["notices"], bilan["exemplaires"]), (1, 2))
def test_import_tout_ou_rien_avec_erreurs_par_ligne(self):
    # ligne 2 OK ; ligne 3 titre vide ; ligne 4 isbn "123" ; ligne 5 annee "deux mille" ; ligne 6 type "Roman"
    a = lire_classeur(...)
    self.assertEqual([e.split(" :")[0] for e in a.erreurs], ["Ligne 3", "Ligne 4", "Ligne 5", "Ligne 6"])
    with self.assertRaises(ServiceError): importer(a, par=b)
    self.assertEqual(Notice.objects.count(), 0)
def test_lignes_vides_ignorees(self): ...
def test_colonnes_dans_le_desordre(self): ...       # en-têtes "Année", "TITRE", "Auteurs" → reconnus
def test_colonne_inconnue_avertit(self): ...
def test_isbn_existant_ajoute_des_exemplaires(self): ...  # Notice.count inchangé, exemplaires +N, avertissement
def test_isbn_double_dans_le_fichier(self): ...
def test_site_inconnu(self): ...                    # "Ligne N : site « XYZ » inconnu"
def test_fichier_illisible(self): ...               # b"pas un classeur" → 1 erreur, pas d'exception
def test_plus_de_2000_lignes(self): ...
def test_parcours_web_apercu_puis_confirmation(self): ...  # POST fichier → aperçu, 0 notice ; POST confirmer → notices créées ; session vidée
def test_modele_telechargeable(self): ...           # 200, en-têtes attendus en ligne 1
```
- [ ] **Step 2: Échec**, **Step 3: Implémenter**, **Step 4: `python manage.py test`** → tout OK.
- [ ] **Step 5: Essai manuel** — `runserver`, compte `amorcer_admin` + octroi `bibliothecaire` ; saisir une notice avec 3 exemplaires, imprimer la planche (départ 5), importer le modèle rempli de 3 lignes, retrouver « memoire » dans la recherche publique en navigation privée.
- [ ] **Step 6: `CLAUDE.md`** — section *Catalogue* : codes `EX`, statuts réservés à la circulation, `texte_recherche` à recalculer par les services (jamais d'écriture directe des auteurs/sujets hors services), import tout-ou-rien.
- [ ] **Step 7: Commit** — `feat(catalogue): import Excel des notices avec aperçu et confirmation`

---

## Hors de ce plan
Documents numériques et liseuse (lot 4), prêts/réservations (lot 5 : seule à poser `PRETE`/`RESERVE`), API (lot 6), filtre « numérique » de la recherche (lot 4), recherche par ISBN externe (Open Library : écartée, aucun appel extérieur pour l'instant).
