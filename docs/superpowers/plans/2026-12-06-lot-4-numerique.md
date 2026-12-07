# Bibliothèque UDDM — lot 4 (documents numériques) — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rattacher à une notice des documents numériques (fichier PDF/EPUB ou lien), en régler l'accès, et les lire en ligne dans une liseuse PDF embarquée, sous une règle de lecture unique.

**Architecture:** Modèle `RessourceNumerique` dans `apps.catalogue`. Les fichiers vivent **hors de `MEDIA_ROOT`**, dans un stockage protégé (`PROTEGE_ROOT`) qu'aucune URL publique ne sert : seule une vue Django les livre, après `selectors.peut_lire(lecteur, ressource)` — la même fonction décide pour la page de la notice, la liseuse, le fichier et (lot 6) l'API. Écritures par `services.py`, comme le reste du catalogue.

**Tech Stack:** Django 5.2 ; pdf.js (`pdfjs-dist` 6.5.438, Apache 2.0) **copié dans `static/vendor/pdfjs/`** — pas de CDN (O2switch, réseaux lents, aucune dépendance extérieure à l'exécution).

**Spec:** `docs/superpowers/specs/2026-12-06-bibliotheque-design.md` (section *Catalogue → RessourceNumerique*). Lot 3 : `docs/superpowers/plans/2026-12-06-lot-3-catalogue.md`, `CLAUDE.md`.

## Global Constraints

- Règles des lots 1-3 inchangées (français, gabarits, services, `ServiceError`, journal, habilitations). Données passées au JavaScript par `json_script`, jamais `|safe`.
- `visibilite` : `PUBLIC` | `COMMUNAUTE` | `RESTREINT` (catégories cochées) ; `mode` : `LECTURE_SEULE` | `TELECHARGEABLE`.
- **Une seule règle de lecture** : `selectors.peut_lire(lecteur, ressource) -> bool`. Aucune vue ne réécrit la règle.
- **Même réponse (404) pour « absent » et « refusé »** sur les URL de fichier et de liseuse.
- Fichiers acceptés : **PDF** (lecture en ligne ou téléchargement) et **EPUB** (téléchargement seul : pas de liseuse EPUB en v1). Taille maximale `RESSOURCE_TAILLE_MAX` = 50 Mo (réglable). Type vérifié **sur le contenu** (signature `%PDF-` ; EPUB = archive ZIP dont le membre `mimetype` vaut `application/epub+zip`), jamais sur l'extension.
- Liens externes : `https://` seulement.

### Décisions de ce plan (à valider)

1. **`COMMUNAUTE` = la communauté UDDM en règle**, pas « tout compte connecté » : personnel (`ENSEIGNANT`, `PAT`) actif et étudiants **inscrits à l'année courante**. Ainsi un ancien étudiant, un compte technique ou un futur lecteur extérieur n'y ont pas accès d'office. `RESTREINT` applique la même condition, plus la catégorie cochée.
2. **Le personnel de la bibliothèque** (`bibliothecaire`, `admin_bu`) lit tout, pour contrôler ce qu'il publie.
3. **L'existence d'un document reste visible** sur la notice même quand son contenu est refusé (« Réservé aux enseignants — connectez-vous ») : le lecteur sait qu'il existe et à qui s'adresser. Seul le contenu est protégé.
4. **`LECTURE_SEULE` est une dissuasion, pas une protection** : la liseuse n'offre ni bouton de téléchargement ni impression, et la route de téléchargement répond 404, mais un PDF affiché à l'écran peut toujours être récupéré par un utilisateur averti. L'écran de gestion le dit.
5. **Retirer un document** le rend inaccessible à tous sauf au personnel ; le fichier reste sur le disque (traçabilité). Pas de suppression définitive en v1.
6. **Consultations** : compteur journalier **anonyme** par document (ni identité, ni IP), incrémenté à l'ouverture de la liseuse et à chaque téléchargement — de quoi bâtir plus tard « les documents les plus consultés ».
7. **Pas de requêtes partielles (HTTP Range)** en v1 : pdf.js télécharge le PDF entier (`disableRange`). Sur un réseau lent, un gros PDF met du temps à s'afficher ; la prise en charge de Range est une optimisation ultérieure.

## Review Focus

1. **Accès direct à l'URL d'un fichier** (anonyme, étudiant non inscrit, catégorie non cochée, document retiré, identifiant inexistant) → **404 identique** dans tous les cas, sans fuite du nom de fichier. → `test_refus_et_absence_indiscernables` (Task 3).
2. **Faux PDF** (exécutable ou HTML renommé `.pdf`), fichier vide, fichier de 50 Mo + 1 octet, EPUB qui n'est qu'un ZIP quelconque → refusés avec message, **rien n'est écrit sur le disque**. → `test_contenu_verifie_pas_l_extension`, `test_taille_maximale`, `test_rien_n_est_ecrit_en_cas_de_refus` (Task 2).
3. **Étudiant dont l'inscription n'est plus à jour** → voit le document listé, ne peut pas l'ouvrir, et lit pourquoi (« réservé aux membres de l'UDDM inscrits cette année »). → `test_etudiant_non_inscrit_voit_pourquoi` (Task 3).
4. **`LECTURE_SEULE`** : la route de téléchargement renvoie 404, le fichier inline porte `Content-Disposition: inline` sans nom de fichier d'origine. → `test_lecture_seule_pas_de_telechargement` (Task 3).
5. **Nom de fichier hostile** (`../../settings.py`, accents, 300 caractères) → stocké sous un nom aléatoire dans `PROTEGE_ROOT`, jamais ailleurs. → `test_nom_de_stockage_aleatoire` (Task 2).

---

## Structure des fichiers

```
backend/apps/catalogue/
  models.py            # + RessourceNumerique, ConsultationJournaliere
  stockage.py          # stockage_protege, valider_fichier()
  selectors.py         # peut_lire, raison_refus, ressources_listees
  services.py          # + ajouter_ressource, modifier_ressource, retirer_ressource, compter_consultation
  forms.py             # + RessourceForm
  views_lecture.py     # fichier, telecharger, liseuse
  urls.py / urls_gestion.py / views_gestion.py   # modifiés
  recherche.py         # + filtre numerique
  tests/{test_stockage,test_selectors,test_ressources,test_lecture}.py
backend/static/vendor/pdfjs/{pdf.min.mjs,pdf.worker.min.mjs,LICENSE}
backend/static/js/liseuse.js
backend/templates/catalogue/{notice,liseuse}.html     # notice modifié
backend/templates/gestion/notice.html                  # modifié
```

---

### Task 1: Modèle, stockage protégé, contrôle des fichiers

**Files:**
- Create: `backend/apps/catalogue/stockage.py`, `backend/apps/catalogue/tests/test_stockage.py`, migration `0003`
- Modify: `backend/apps/catalogue/models.py`, `settings/base.py` (`PROTEGE_ROOT = BASE_DIR / "fichiers_proteges"`, `RESSOURCE_TAILLE_MAX = config(..., default=50 * 1024 * 1024, cast=int)`), `settings/test.py` (`PROTEGE_ROOT` dans un dossier temporaire créé par `tempfile.mkdtemp`), `.gitignore` (`backend/fichiers_proteges/`)

**Interfaces:**
- Produces:
  - `Visibilite(TextChoices)`: `PUBLIC` « Public », `COMMUNAUTE` « Communauté UDDM », `RESTREINT` « Restreint ». `ModeAcces`: `LECTURE_SEULE` « Lecture en ligne seulement », `TELECHARGEABLE` « Téléchargeable ». `NatureRessource`: `PDF`, `EPUB`, `LIEN`.
  - `RessourceNumerique(notice FK CASCADE related_name="ressources", libelle CharField(150) défaut "Texte intégral", nature, fichier FileField(storage=stockage_protege, upload_to="ressources/", blank), url URLField(blank), taille PositiveBigIntegerField défaut 0, visibilite défaut COMMUNAUTE, categories JSONField(default=list) — codes de `apps.comptes.models.Categorie`, mode défaut LECTURE_SEULE, retiree bool défaut False, ajoutee_le auto, ajoutee_par FK Lecteur null SET_NULL)`. Propriété `est_pdf`.
  - `ConsultationJournaliere(ressource FK CASCADE, jour DateField, nombre PositiveIntegerField défaut 0)`, unicité `(ressource, jour)`.
  - `stockage_protege` : `FileSystemStorage(location=settings.PROTEGE_ROOT, base_url=None)` (évalué paresseusement pour suivre `override_settings`).
  - `valider_fichier(fichier) -> tuple[str, int]` (nature `"PDF"`/`"EPUB"`, taille) ; lève `ServiceError` : `"fichier_vide"`, `"fichier_trop_gros"` (message avec la limite en Mo), `"type_non_accepte"`. Lit les premiers octets puis rembobine (`seek(0)`) ; EPUB : `zipfile.is_zipfile` puis membre `mimetype` == `b"application/epub+zip"`.
  - `nom_de_stockage(nature: str) -> str` : `ressources/<uuid4 hex>.pdf|.epub` — jamais le nom envoyé.

- [ ] **Step 1: Tests**

```python
def test_pdf_reconnu(self): self.assertEqual(valider_fichier(fichier(b"%PDF-1.7\n...")), ("PDF", 13))
def test_epub_reconnu(self): ...            # ZIP avec membre mimetype = application/epub+zip
def test_contenu_verifie_pas_l_extension(self):
    for contenu in (b"MZ\x90\x00exe", b"<html><script>", zip_quelconque()):
        with self.assertRaises(ServiceError) as c: valider_fichier(fichier(contenu, nom="these.pdf"))
        self.assertEqual(c.exception.code, "type_non_accepte")
def test_fichier_vide(self): ...            # "fichier_vide"
@override_settings(RESSOURCE_TAILLE_MAX=100)
def test_taille_maximale(self): ...         # 101 octets → "fichier_trop_gros" ; 100 → accepté
def test_fichier_rembobine(self): ...       # après valider_fichier, f.read() rend tout le contenu
def test_nom_de_stockage_aleatoire(self):
    a, b = nom_de_stockage("PDF"), nom_de_stockage("PDF")
    self.assertNotEqual(a, b); self.assertRegex(a, r"^ressources/[0-9a-f]{32}\.pdf$")
def test_stockage_hors_media(self): ...     # stockage_protege.location == PROTEGE_ROOT, n'est pas sous MEDIA_ROOT ; .url(...) lève ValueError
```
- [ ] **Step 2: Échec**, **Step 3: Implémenter**, `makemigrations catalogue`, **Step 4: `python manage.py test apps.catalogue`** → OK.
- [ ] **Step 5: Commit** — `feat(catalogue): ressources numériques, stockage protégé, contrôle du contenu des fichiers`

### Task 2: Règle de lecture et services d'écriture

**Files:**
- Create: `backend/apps/catalogue/selectors.py`, `backend/apps/catalogue/tests/{test_selectors,test_ressources}.py`
- Modify: `backend/apps/catalogue/services.py`

**Interfaces:**
- Consumes: `RessourceNumerique`, `valider_fichier`, `nom_de_stockage` (Task 1) ; `Categorie`, `a_habilitation`.
- Produces:
  - `est_membre_en_regle(lecteur) -> bool` (`selectors.py`) : connecté, actif, et (`ENSEIGNANT`/`PAT`, ou `ETUDIANT` avec `inscrit_annee_courante`).
  - `peut_lire(lecteur, ressource) -> bool` : personnel de la bibliothèque → vrai ; ressource retirée → faux ; `PUBLIC` → vrai (anonymes compris) ; `COMMUNAUTE` → `est_membre_en_regle` ; `RESTREINT` → `est_membre_en_regle` et `lecteur.categorie in ressource.categories`.
  - `raison_refus(lecteur, ressource) -> str | None` : texte affiché sous un document refusé — anonyme : « Connectez-vous pour consulter ce document. » ; étudiant non inscrit : « Réservé aux membres de l'UDDM inscrits cette année. » ; catégorie : « Réservé aux : Enseignants, … » ; `None` si lisible.
  - `ressources_listees(notice, lecteur) -> list[dict]` : ressources non retirées (toutes pour le personnel), chacune `{"ressource", "lisible": bool, "raison": str | None}`.
  - Services (habilitation `bibliothecaire`/`admin_bu`, journalisés) :
    - `ajouter_ressource(notice, *, libelle, visibilite, mode, categories=(), fichier=None, url="", par) -> RessourceNumerique` — exactement un de `fichier`/`url` (`"source_requise"`) ; `url` en `https://` (`"url_non_securisee"`) ; `RESTREINT` sans catégorie → `"categories_requises"` ; catégories inconnues → `"categorie_inconnue"` ; EPUB en `LECTURE_SEULE` → `"epub_telechargeable_seulement"` ; fichier contrôlé par `valider_fichier` **avant toute écriture**, enregistré sous `nom_de_stockage(nature)`.
    - `modifier_ressource(ressource, *, libelle, visibilite, mode, categories, par)` — mêmes contrôles ; ne change pas le fichier.
    - `retirer_ressource(ressource, *, par)` / `retablir_ressource(ressource, *, par)`.
    - `compter_consultation(ressource) -> None` — `get_or_create` du jour puis `update(nombre=F("nombre") + 1)` ; **ne lève jamais** (patron du journal).

- [ ] **Step 1: Tests** — matrice complète dans `test_selectors.py` :

```python
CAS = [  # (visibilite, categories, lecteur, attendu)
    ("PUBLIC", [], "anonyme", True), ("PUBLIC", [], "etudiant_non_inscrit", True),
    ("COMMUNAUTE", [], "anonyme", False), ("COMMUNAUTE", [], "etudiant_inscrit", True),
    ("COMMUNAUTE", [], "etudiant_non_inscrit", False), ("COMMUNAUTE", [], "pat", True),
    ("COMMUNAUTE", [], "technique", False), ("COMMUNAUTE", [], "inactif", False),
    ("RESTREINT", ["ENSEIGNANT"], "enseignant", True), ("RESTREINT", ["ENSEIGNANT"], "etudiant_inscrit", False),
    ("RESTREINT", ["ENSEIGNANT", "ETUDIANT"], "etudiant_inscrit", True), ("RESTREINT", ["ETUDIANT"], "etudiant_non_inscrit", False),
    ("RESTREINT", ["ENSEIGNANT"], "bibliothecaire_pat", True),  # personnel de la BU
]
def test_matrice_peut_lire(self):
    for visibilite, categories, qui, attendu in CAS:
        with self.subTest(visibilite=visibilite, categories=categories, qui=qui):
            self.assertIs(peut_lire(self.lecteurs[qui], ressource(visibilite, categories)), attendu)
def test_ressource_retiree_illisible_sauf_personnel(self): ...
def test_raisons_de_refus(self): ...       # les trois textes ci-dessus
def test_ressources_listees_cache_les_retirees(self): ...  # visible au personnel seulement
```
`test_ressources.py` :
```python
def test_ajouter_un_pdf(self): ...           # fichier stocké dans PROTEGE_ROOT/ressources/, taille et nature posées, journal ressource_ajoutee
def test_ajouter_un_lien(self): ...
def test_lien_http_refuse(self): ...         # "url_non_securisee"
def test_source_requise_et_unique(self): ... # ni fichier ni url / les deux → "source_requise"
def test_restreint_sans_categorie(self): ...
def test_epub_en_lecture_seule_refuse(self): ...
def test_rien_n_est_ecrit_en_cas_de_refus(self):
    # faux PDF → ServiceError ; RessourceNumerique.objects.count() == 0 ; PROTEGE_ROOT/ressources vide ou absent
def test_compter_consultation_ne_leve_jamais(self): ... # update qui lève → aucune exception, consigné
def test_compter_deux_fois_le_meme_jour(self): ...      # nombre == 2, une seule ligne
def test_lecteur_sans_droit_refuse(self): ...           # "interdit"
```
- [ ] **Step 2: Échec**, **Step 3: Implémenter**, **Step 4: `python manage.py test apps.catalogue`** → OK.
- [ ] **Step 5: Commit** — `feat(catalogue): règle de lecture unique et services des documents numériques`

### Task 3: Lecture — fichier, téléchargement, liseuse pdf.js, notice, gestion, recherche

**Files:**
- Create: `backend/apps/catalogue/views_lecture.py`, `templates/catalogue/liseuse.html`, `static/js/liseuse.js`, `static/vendor/pdfjs/{pdf.min.mjs,pdf.worker.min.mjs,LICENSE}`, `backend/apps/catalogue/tests/test_lecture.py`
- Modify: `urls.py`, `urls_gestion.py`, `views_gestion.py`, `views_public.py`, `forms.py` (`RessourceForm`), `recherche.py`, `templates/catalogue/{notice,recherche}.html`, `templates/gestion/notice.html`, `CLAUDE.md`

**Interfaces:**
- Consumes: `peut_lire`, `ressources_listees`, services (Task 2).
- Produces:
  - Vues (`catalogue:`) — toutes : ressource absente, retirée ou `peut_lire` faux → `Http404` (même réponse) :
    - `fichier` `/catalogue/ressource/<pk>/fichier` : PDF seulement, `FileResponse` `application/pdf`, `Content-Disposition: inline` **sans nom de fichier**, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`. Utilisée par la liseuse.
    - `telecharger` `/catalogue/ressource/<pk>/telecharger` : `mode == TELECHARGEABLE` sinon 404 ; `attachment; filename="<titre de la notice normalisé>.pdf|.epub"` ; compte une consultation.
    - `liseuse` `/catalogue/ressource/<pk>/lire` : PDF seulement ; page plein écran : titre, retour à la notice, navigation (page précédente/suivante, n° de page, zoom +/−) ; URL du fichier passée par `json_script` ; aucun bouton télécharger/imprimer ; compte une consultation. Lien externe (`LIEN`) : redirection 302 vers l'URL après `peut_lire`.
  - `liseuse.js` (module ES) : importe `/static/vendor/pdfjs/pdf.min.mjs`, `GlobalWorkerOptions.workerSrc` vers le worker local, `getDocument({url, disableRange: true, disableStream: true})`, rend une page à la fois dans un `<canvas>`, adapte à la largeur, clavier ←/→. Désactive le menu contextuel sur le canvas.
  - Notice publique : section « Documents numériques » listant `ressources_listees` — bouton « Lire en ligne » (PDF lisible), « Télécharger » (si téléchargeable), « Ouvrir le lien » (LIEN), sinon la `raison` (et lien « Se connecter » pour un anonyme, `?next=` vers la notice).
  - Gestion (fiche notice) : liste des ressources (libellé, nature, visibilité, mode, taille, consultations totales, état) ; formulaire `RessourceForm` (libellé, fichier **ou** lien, visibilité, catégories en cases à cocher, mode) en `multipart/form-data` ; actions modifier l'accès, retirer, rétablir. Mention : « La lecture en ligne seule décourage la copie sans l'empêcher. »
  - `rechercher(..., numerique: bool = False)` : notices ayant au moins une ressource non retirée ; case « Document numérique » dans le formulaire de recherche.
  - pdf.js : télécharger `https://registry.npmjs.org/pdfjs-dist/-/pdfjs-dist-6.5.438.tgz` dans le scratchpad, en extraire `package/build/pdf.min.mjs`, `package/build/pdf.worker.min.mjs`, `package/LICENSE` ; noter la version dans `static/vendor/pdfjs/VERSION`.

- [ ] **Step 1: Tests**

```python
def test_refus_et_absence_indiscernables(self):
    reponses = [self.client.get(url) for url in (url_fichier(restreinte), url_fichier(retiree), url_fichier(99999))]
    self.assertEqual({r.status_code for r in reponses}, {404})
    self.assertEqual(len({r.content for r in reponses}), 1)
def test_public_lisible_par_un_anonyme(self): ...  # 200, application/pdf, inline sans filename, nosniff, no-store
def test_lecture_seule_pas_de_telechargement(self): ...  # telecharger → 404 ; fichier → 200 inline
def test_telechargement_autorise(self): ...      # attachment, filename dérivé du titre, consultation +1
def test_liseuse_compte_et_passe_l_url_par_json_script(self): ...  # <script id="liseuse-donnees" type="application/json"> ; consultation +1
def test_liseuse_sans_bouton_telecharger_en_lecture_seule(self): ...
def test_lien_externe_redirige_apres_controle(self): ...
def test_epub_pas_de_liseuse(self): ...          # lire → 404 ; telecharger → 200
def test_etudiant_non_inscrit_voit_pourquoi(self):
    # notice → contient le libellé du document et « inscrits cette année », pas de lien vers la liseuse
def test_anonyme_invite_a_se_connecter(self): ...  # lien connexion avec next vers la notice
def test_gestion_ajoute_un_pdf_par_formulaire(self): ...  # POST multipart → ressource créée
def test_gestion_affiche_l_avertissement_lecture_seule(self): ...
def test_gestion_retirer_puis_retablir(self): ...
def test_recherche_filtre_numerique(self): ...
def test_pdfjs_embarque(self): ...               # fichiers présents dans static/vendor/pdfjs, VERSION == "6.5.438"
```
- [ ] **Step 2: Échec**, **Step 3: Implémenter** (dont la copie de pdf.js), **Step 4: `python manage.py test`** → tout OK ; `grep -rn '{#' templates/ | grep -v '#}'` vide.
- [ ] **Step 5: Essai manuel** — `runserver` ; ajouter à une notice un vrai PDF de plusieurs pages en `COMMUNAUTE`/`LECTURE_SEULE` ; l'ouvrir dans la liseuse (pages, zoom, clavier) via un navigateur (Playwright) ; vérifier en navigation privée : notice → « Connectez-vous… », URL du fichier → 404 ; capture d'écran de la liseuse.
- [ ] **Step 6: `CLAUDE.md`** — section *Documents numériques* : stockage protégé hors `MEDIA_ROOT`, `peut_lire` seule règle, 404 uniforme, `COMMUNAUTE` = membres en règle, limite de `LECTURE_SEULE`, pdf.js embarqué (version, mise à jour).
- [ ] **Step 7: Commit** — `feat(catalogue): liseuse PDF embarquée, lecture et téléchargement contrôlés`

---

## Hors de ce plan
API et URL signées pour le mobile (lot 6) ; requêtes partielles HTTP Range ; liseuse EPUB ; dépôt de mémoires par les étudiants ; page de statistiques (les compteurs existent dès ce lot) ; filigrane nominatif des PDF.
