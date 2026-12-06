# Bibliothèque UDDM — lot 6e (accessibilité RGAA) — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mettre les pages web de la bibliothèque au niveau AA du RGAA 4.1.2 sur ce qui se vérifie dans le code, empêcher les régressions par un test qui parcourt toutes les pages, et publier une déclaration d'accessibilité.

**Architecture :**
- Un vérificateur HTML sans dépendance (`html.parser` de la bibliothèque standard) est réservé aux tests (`apps/common/tests_accessibilite.py`) : on n'installe ni axe-core ni navigateur dans la suite.
- Le test rend chaque page pour chaque profil (anonyme, étudiant, personnel, `admin_bu`), y compris après un formulaire invalide.
- Les corrections se font dans `base.html`, la feuille de style, quelques gabarits et la liseuse.
- Ce qui ne se vérifie pas automatiquement (clavier, zoom à 200 %, lecteur d'écran) est contrôlé une fois au navigateur, et le résultat est consigné dans la grille d'audit.

**Tech Stack :** Django 5.2 (gabarits, rendu `as_div` des formulaires), CSS existant, pdf.js 6.5.438 embarqué (`TextLayer`).

**Spec :**
- La conception (`docs/superpowers/specs/2026-12-06-bibliotheque-design.md`) prévoit des pages web servies aux étudiants et au personnel.
- L'analyse d'écarts du 06/12/2026 a ajouté le lot 6e (accessibilité), avec l'ordre 6b, 6c, 6d, 6e choisi par l'utilisateur.

## État constaté (audit automatique du 06/12/2026, 37 pages rendues avec données)

**Déjà conforme :**
- `lang="fr"` partout ; un titre de page explicite par page ; un seul `h1` et un seul `main` ;
- titres sans saut de niveau ; aucun identifiant dupliqué ;
- chaque champ a son étiquette ; les erreurs de champ sont reliées au champ (`aria-invalid`, `aria-describedby`, ajoutés par Django 5.2) ;
- l'image de couverture a une alternative ;
- contrastes de texte de 5,08:1 à 15:1.

**Écarts :**

| # | Écart | Critère RGAA |
|---|---|---|
| E1 | `<th>` sans `scope` (9 gabarits) | 5.6, 5.7 |
| E2 | `form.as_p` (12 gabarits) : la case à cocher multiple « Catégories » met un `<div>` dans un `<p>`, et le groupe n'a ni `fieldset` ni `legend` | 8.2, 11.5, 11.6 |
| E3 | pas de lien d'évitement vers le contenu | 12.7 |
| E4 | menus `nav` sans nom (`aria-label`), page courante non signalée | 12.2, 12.6 |
| E5 | messages (« Prêté… », erreurs) sans `role="status"` / `role="alert"` : au guichet, un lecteur d'écran ne les annonce pas | 7.5 |
| E6 | erreurs générales de formulaire (`.erreurs`) non annoncées | 11.10 |
| E7 | champs obligatoires signalés seulement par l'attribut `required` (aucune indication visible) | 11.10 |
| E8 | boutons `.en-ligne` hors de l'en-tête : bordure blanche sur fond blanc (1:1), ils ne ressemblent pas à des boutons | 3.3 |
| E9 | focus clavier laissé au navigateur (souvent peu visible sur fond bleu) | 10.7 |
| E10 | à 320 px de large, l'en-tête déborde (`.compte` sans retour à la ligne) et les tableaux larges élargissent la page | 10.11 |
| E11 | titres de notices en arabe ou en anglais sans `lang` ni `dir` | 8.7 |
| E12 | liseuse : la page n'est qu'un `<canvas>`, et le texte du PDF est illisible pour un lecteur d'écran | 13.3 |
| E13 | aucune déclaration d'accessibilité ni contact | (obligation de la loi française, reprise comme bonne pratique) |

## Global Constraints

- Les règles des lots 1 à 6d restent valables :
  - texte en français, avec les accents ;
  - `{# #}` sur une seule ligne ; jamais `|safe` (données passées aux scripts par `json_script`) ;
  - logique dans les services.
- Aucune dépendance nouvelle (ni Python ni npm), aucune requête vers un service extérieur.
- Référentiel : **RGAA 4.1.2, niveau AA.**
- Les tests de gabarits existants (`apps/common/tests_gabarits.py`) restent verts.
- La liseuse garde `LECTURE_SEULE` : elle décourage la copie sans l'empêcher, et n'offre pas de bouton de téléchargement.

## Décisions de ce plan (à valider)

1. **Test maison plutôt qu'axe-core.**
   - Le vérificateur des tests couvre les critères lisibles dans le HTML : E1 à E7, E11, ainsi que les acquis ci-dessus pour empêcher les régressions.
   - Contraste, focus et affichage à 320 px se vérifient sur la feuille de style (Tâche 2) et une fois au navigateur (Tâche 4).
2. **Formulaires en `as_div`** (rendu par défaut de Django depuis la 5.0) au lieu de `as_p`. Les cases multiples y sont rendues dans un `fieldset`, avec une `legend`.
3. **Champs obligatoires :**
   - un astérisque visible après l'étiquette (`required_css_class = "requis"` sur une classe de base commune) ;
   - la phrase « Les champs marqués d'un astérisque (*) sont obligatoires. » en tête de chaque formulaire qui en a.
4. **Liseuse :**
   - une couche de texte pdf.js (`TextLayer`) transparente est posée sur le `<canvas>`, qui passe en `aria-hidden="true"` ;
   - en `LECTURE_SEULE`, la couche est non sélectionnable (`user-select: none`), mais le lecteur d'écran la lit.

   La copie reste découragée sans être empêchée, comme aujourd'hui. Un PDF scanné sans texte reste inaccessible : c'est une dérogation, déclarée dans la déclaration d'accessibilité.
5. **Langue :**
   - la langue d'une notice (`Notice.langue`) donne `lang` (et `dir="rtl"` pour l'arabe) sur son titre, dans la notice, les résultats de recherche et la liseuse ;
   - correspondance : Arabe → `ar`, Anglais → `en`, Haoussa → `ha`, Allemand → `de`, Espagnol → `es` ; Français ou langue inconnue → rien.
6. **Déclaration d'accessibilité :**
   - page `/accessibilite/`, liée dans le pied de page ;
   - état « partiellement conforme », parce qu'aucun audit humain complet des 106 critères n'a été fait ;
   - contact `CONTACT_BIBLIOTHEQUE` (réglage, défaut `bibliotheque@uddm.edu.ne`, **à confirmer par la BU**).
   - La grille d'audit est versionnée dans `docs/accessibilite/audit-rgaa-2026-12.md`.

## Review Focus

1. **Page après un formulaire invalide** (titre vide, ISBN faux, dépôt incomplet) : l'erreur est annoncée et reliée à son champ, et le reste de la page garde sa structure. Test : `test_formulaires_invalides` (Tâche 1).
2. **Tableau vide jamais rendu en test** : un `<th>` sans `scope` passerait inaperçu. Test : `test_th_ont_un_scope` lit les fichiers (Tâche 1).
3. **Message après redirection au guichet** (prêt, retour, refus) : il est dans une zone `role="status"` ou `role="alert"`. Test : `test_messages_annonces` (Tâche 1).
4. **Écran étroit (320 px) ou zoom à 200 %** : l'en-tête passe à la ligne, et un tableau défile dans son propre cadre au lieu d'élargir la page. Test : `test_affichage_etroit` (Tâche 2), puis contrôle au navigateur (Tâche 4).
5. **Titre arabe** dans la notice, la recherche et la liseuse : `lang="ar"` et `dir="rtl"` sur le titre seulement, la page restant `lang="fr"`. Test : `test_titre_dans_sa_langue` (Tâche 3).

---

### Task 1: Vérificateur, parcours de toutes les pages, corrections de structure (E1 à E7)

**Files :**
- Create : `apps/common/tests_accessibilite.py`.
- Modify :
  - `templates/base.html` (lien d'évitement `<a class="evitement" href="#contenu">Aller au contenu</a>`, premier élément du `body` ; `<main id="contenu" tabindex="-1">` ; `nav aria-label="Menu principal"` ; `aria-current="page"` sur l'entrée courante ; messages `role="alert"` si `error`, sinon `role="status"`) ;
  - les gabarits à `<th>` (`scope="col"`, ou `scope="row"` pour un en-tête de ligne) ;
  - les gabarits à `as_p` (passage à `as_div`) ;
  - les blocs `.erreurs` (`role="alert"`) ;
  - `apps/common/forms.py` (create : `class FormulaireUDDM(forms.Form)` avec `required_css_class = "requis"`, et le `ModelForm` correspondant s'il y en a), dont héritent tous les formulaires web ;
  - `templates/_obligatoires.html` (create : la phrase des champs obligatoires, à inclure avant un formulaire qui a un champ requis) ;
  - `liseuse.html` (sa propre `nav` a déjà un nom).

**Interfaces — Produces :**
- `apps.common.tests_accessibilite.Verificateur(html: str)` : sous-classe de `HTMLParser` ; `.ecarts() -> list[str]`. Contrôles :
  - `html[lang]` ; `<title>` non vide ;
  - un seul `h1` ; pas de saut de niveau de titre ; un seul `main` ;
  - identifiants uniques ; chaque champ (hors `hidden`, `submit`, `button`) a une étiquette (`label for`, `label` englobant, `aria-label`, `aria-labelledby`) ;
  - chaque lien et chaque bouton a un nom ; chaque `img` a un `alt` ; chaque `th` a un `scope` ;
  - aucun élément de bloc (`div`, `form`, `table`, `ul`, `fieldset`, `h1`…`h6`) dans un `p` ;
  - lien d'évitement : premier lien de la page, il vise `#contenu`, qui existe ;
  - un groupe de cases ou de boutons radio du même `name` est dans un `fieldset` qui a une `legend`.
- `apps.common.tests_accessibilite.PAGES` : liste de `(profil, nom_d_url, args)` ; une page nouvelle doit y entrer (voir le test de couverture).

- [ ] **Step 1 : Tests** (dans `tests_accessibilite.py`) :
  - `test_verificateur` : sur des fragments HTML écrits dans le test, chaque contrôle détecte son écart (par exemple `<th>x</th>` → un écart contenant « scope ») et une page correcte n'en donne aucun.
  - `test_toutes_les_pages` : données créées par les fabriques existantes (notice avec auteurs et exemplaires, revue avec abonnement, campagne de récolement, suggestion, dépôt d'un étudiant, ressource PDF `COMMUNAUTE`). Les pages de `PAGES` sont rendues pour chaque profil, avec `subTest(url=…)` ; chaque réponse 200 a `Verificateur(...).ecarts() == []`.
  - `test_formulaires_invalides` : POST invalide sur `gestion:notice_nouvelle` (titre vide), `acquisitions:suggerer` (ISBN « 123 »), `depots:nouveau` (vide), `periodiques:liste` (vide) et `comptes:connexion_locale` (mot de passe faux). Pour chacun : aucun écart, et la page contient `role="alert"` ou un champ `aria-invalid="true"`.
  - `test_messages_annonces` : au guichet, un prêt suivi de la redirection affiche son message dans `role="status"` ; un code inconnu l'affiche dans `role="alert"`.
  - `test_th_ont_un_scope` : lit tous les `.html` des dossiers de gabarits et refuse tout `<th` sans `scope=`.
  - `test_aucun_as_p` : lit les gabarits et refuse `as_p`, `as_table` et `as_ul`.
  - `test_champs_obligatoires_signales` : sur `gestion:notice_nouvelle`, l'étiquette du titre est dans un conteneur `class="requis"`, et la page contient « Les champs marqués d'un astérisque (*) sont obligatoires. ».
  - `test_pages_couvertes` : toute route de `bibliotheque_uddm.urls` qui rend du HTML, hors API, OAI, fichiers, PDF, xlsx, connexion OIDC, déconnexion et admin Django, figure dans `PAGES`. La liste d'exclusion est écrite dans le test, chaque entrée avec sa raison.
- [ ] **Step 2 :** constater le RED (E1 à E7 sortent comme écarts).
- [ ] **Step 3 :** corrections listées dans « Files » ; CSS du lien d'évitement (hors écran, visible au focus) et de l'astérisque (`.requis > label::after { content: " *"; }`).
- [ ] **Step 4 :** GREEN, puis la suite complète.
- [ ] **Step 5 : Commit** — `feat(accessibilite): vérificateur RGAA, parcours des pages et corrections de structure`

### Task 2: Feuille de style — composants, focus, affichage étroit (E8 à E10)

**Files :**
- Modify : `static/css/bibliotheque.css`, et `templates/base.html` si un conteneur de tableau est nécessaire.
- Create : `apps/common/tests_styles.py`.

**Choix fixés :**
- `.en-ligne button` hors de l'en-tête : texte et bordure `#0b4f6c` ; dans l'en-tête, `.entete .en-ligne button` garde le blanc.
- Focus : `:focus-visible { outline: 3px solid #b77d00; outline-offset: 2px; }` partout. Dans l'en-tête et la liseuse, le contour est `#fff3cd`.
- Affichage étroit :
  - `.entete` et `.compte` en `flex-wrap: wrap` ;
  - les tableaux enveloppés dans `.tableau-defilant { overflow-x: auto; }` : un filtre de gabarit n'est pas utile, on enveloppe chaque `<table>` à la main ;
  - `.scan input` en `min-width: min(18rem, 100%)`.
- Bordure de tableau `#dde3e8` (1,29:1) : un décor, laissée telle quelle (le critère 3.3 ne s'applique pas aux séparateurs).

- [ ] **Step 1 : Tests** (`tests_styles.py`, lecture du fichier CSS par expression régulière ; une fonction `contraste(a, b) -> float` selon la formule WCAG) :
  - `test_contraste` : la fonction donne 21,0 pour noir sur blanc et 1,0 pour blanc sur blanc.
  - `test_boutons_en_ligne_visibles` : la couleur de bordure de `.en-ligne button` hors de l'en-tête a un contraste ≥ 3 sur `#ffffff`.
  - `test_textes_contrastes` : chaque paire (couleur, fond) du dictionnaire `PAIRES` du test (`.meta`, `.refus`, `.errorlist`, `.raison`, `.message.*`, en-tête) a un contraste ≥ 4,5. Les valeurs sont lues dans le CSS, pas recopiées.
  - `test_focus_visible` : une règle `:focus-visible` porte un `outline` d'au moins 2px.
  - `test_affichage_etroit` : `.entete` et `.compte` ont `flex-wrap: wrap`, `.tableau-defilant` a `overflow-x: auto`, et aucun gabarit n'a de `<table` hors d'un `.tableau-defilant` (lecture des fichiers).
- [ ] **Step 2–4** (RED, corrections, GREEN et suite complète).
- [ ] **Step 5 : Commit** — `feat(accessibilite): contrastes des boutons, focus visible et affichage étroit`

### Task 3: Langue des titres et texte de la liseuse (E11, E12)

**Files :**
- Create : `apps/catalogue/templatetags/langues.py`.
- Modify :
  - `templates/catalogue/notice.html`, `templates/catalogue/recherche.html`, `templates/catalogue/liseuse.html` ;
  - `static/js/liseuse.js` ;
  - `static/css/bibliotheque.css` (couche de texte) ;
  - `apps/catalogue/views_lecture.py`, si `json_script` doit transmettre `lecture_seule`.

**Interfaces — Produces :**
- Filtre `code_langue(langue: str) -> str` : `"Arabe"` → `"ar"`, etc. (décision 5), sans tenir compte de la casse ni des espaces ; sinon `""`.
- Filtre `sens_ecriture(langue: str) -> str` : `"rtl"` pour l'arabe, sinon `""`.
- Liseuse :
  - `<canvas id="page" aria-hidden="true">` ;
  - `<div id="texte" class="couche-texte" aria-label="Texte de la page" role="document">`, posé sur le canvas, que remplit `new pdfjs.TextLayer({textContentSource: page.streamTextContent(), container, viewport}).render()` à chaque page ;
  - `#etat` annonce « Page N sur M » après chaque rendu (`role="status"`).

- [ ] **Step 1 : Tests** (`apps/catalogue/tests/test_accessibilite.py`) :
  - `test_code_langue` : « Arabe » → « ar », «  anglais » → « en », « Français » → « », « Peul » → « ».
  - `test_titre_dans_sa_langue` : pour une notice de langue « Arabe » au titre « الماء في الساحل », le `h1` de la notice, l'élément de titre des résultats de recherche et le titre de la liseuse portent `lang="ar" dir="rtl"`, et `<html lang="fr">` reste inchangé. Une notice française n'a aucun `lang` sur son titre.
  - `test_liseuse_couche_texte` : la liseuse contient `aria-hidden="true"` sur le canvas, un `#texte` et `role="status"` ; ses données `json_script` portent `"lecture_seule": true` pour une ressource `LECTURE_SEULE`, `false` sinon.
- [ ] **Step 2–4** (RED, puis code ; dans `liseuse.js`, `user-select: none` sur la couche si `lecture_seule` ; GREEN et suite complète).
- [ ] **Step 5 :** contrôle au navigateur (Playwright de la session) d'un PDF à texte : la couche est alignée sur l'image et passe à la page suivante sans erreur dans la console.
- [ ] **Step 6 : Commit** — `feat(accessibilite): langue des titres et texte de la liseuse lisible par les lecteurs d'écran`

### Task 4: Déclaration d'accessibilité, grille d'audit, contrôle au navigateur (E13)

**Files :**
- Create :
  - `templates/accessibilite.html` ;
  - la vue `common.views.accessibilite` et la route `accessibilite` (`/accessibilite/`) ;
  - `docs/accessibilite/audit-rgaa-2026-12.md`.
- Modify :
  - `templates/base.html` (pied : « Accessibilité : partiellement conforme » vers `/accessibilite/`) ;
  - `settings/base.py` (`CONTACT_BIBLIOTHEQUE = config("CONTACT_BIBLIOTHEQUE", default="bibliotheque@uddm.edu.ne")`) ;
  - `CLAUDE.md` (section « Accessibilité » : vérificateur, `PAGES`, `as_div`, `FormulaireUDDM`, tableaux défilants, `lang` des titres) ;
  - `PAGES` de la Tâche 1 (ajouter la page).

**Contenu de la page** (rédaction libre, en français) :
- état de conformité « partiellement conforme » au RGAA 4.1.2, avec la date ;
- ce qui a été vérifié (tests automatiques et contrôle manuel) ;
- contenus non accessibles :
  - documents PDF déposés ou numérisés sans texte ;
  - PDF de bilan et d'étiquettes (usage interne du personnel) ;
  - texte arabe du PDF de récolement ;
- dérogation pour les documents tiers ;
- contact `CONTACT_BIBLIOTHEQUE` pour signaler un défaut ou demander un document sous une autre forme ;
- voie de recours rédigée sans référence à une autorité française.

**Grille :** les 13 thématiques RGAA, et pour chacune les critères applicables, leur état (C, NC, NA) et le moyen de vérification (test automatique, ou contrôle manuel du 06/12/2026).

- [ ] **Step 1 : Tests** :
  - `test_declaration` : `/accessibilite/` répond 200 aux anonymes et contient « partiellement conforme » et la valeur de `CONTACT_BIBLIOTHEQUE` (vérifiée sous `override_settings`) ;
  - `test_lien_dans_le_pied` : le lien est sur l'accueil, la notice et la page de gestion.
- [ ] **Step 2–4** (RED, puis page, réglage et pied de page ; GREEN et suite complète).
- [ ] **Step 5 : Contrôle manuel au navigateur** (Playwright, `runserver` avec des données de démonstration) ; noter chaque résultat dans la grille :
  - parcours au clavier seul, sans souris : recherche → notice → réserver ; guichet (prêt, retour) ; nouvelle notice avec erreur ;
  - focus visible à chaque étape ;
  - affichage à 320 px et zoom à 200 % (en-tête, tableaux, guichet) ;
  - lecture de l'arbre d'accessibilité (`browser_snapshot`) sur la notice et la liseuse.
- [ ] **Step 6 : Commit** — `docs(accessibilite): déclaration d'accessibilité et grille d'audit RGAA`

---

## Hors de ce plan

- Un audit humain complet des 106 critères avec un lecteur d'écran (NVDA, VoiceOver), par un auditeur.
- L'accessibilité des PDF produits (étiquettes, bilan de récolement) et des PDF déposés.
- Le contrôle de l'accessibilité des PDF déposés à la validation.
- L'application mobile (lot 7) : elle suivra les règles d'accessibilité de Flutter.
