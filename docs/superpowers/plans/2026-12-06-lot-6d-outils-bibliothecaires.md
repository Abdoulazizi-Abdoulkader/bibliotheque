# Bibliothèque UDDM — lot 6d (ISBN, UNIMARC, récolement, suggestions d'achat, périodiques) — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Donner à la BU les outils métier qui manquent encore à un SIGB d'université publique :
- catalogage rapide par ISBN ;
- export UNIMARC, pour l'échange et une migration future ;
- récolement (inventaire) ;
- suggestions d'achat des lecteurs ;
- bulletinage des périodiques.

**Architecture:**
- ISBN, UNIMARC et récolement restent dans `apps.catalogue` : ce sont des modules par fonction (`isbn_distant.py`, `unimarc.py`, `recolement.py`), avec les écritures dans les services.
- Deux nouvelles apps :
  - `apps.acquisitions` : les suggestions ;
  - `apps.periodiques` : abonnements et numéros.
- Elles écrivent dans le catalogue **par ses services** (`creer_notice`, `ajouter_exemplaires`, `changer_statut`).

**Tech Stack:** Django 5.2, `requests` (déjà présent) pour la BnF et Open Library, `xml.etree.ElementTree`. Écriture ISO 2709 faite maison, sans `pymarc` : une soixantaine de lignes, contre une dépendance de plus.

**Spec:**
- Analyse d'écarts du 06/12/2026, choix de l'utilisateur : traiter tous les écarts ; ordre 6b, 6c, 6d, 6e.
- La conception (`docs/superpowers/specs/2026-12-06-bibliotheque-design.md`) prévoit la saisie rapide et la circulation ; ce lot les complète.
- `CLAUDE.md` pour les règles des lots 1-6c.

## Global Constraints

- Les règles des lots 1-6c restent inchangées :
  - texte en français ;
  - logique dans les services, violation d'une règle → `ServiceError(message, code=…)` ;
  - journal qui ne lève jamais ; toute action journalisée est classée dans `conservation.ACTIONS_NOMINATIVES` ou `ACTIONS_NON_NOMINATIVES` ;
  - `{# #}` sur une ligne, jamais `|safe` ;
  - longueurs contrôlées dans les services ;
  - un exemplaire qui redevient `DISPONIBLE` hors du guichet émet `signaux.exemplaires_en_rayon` ;
  - `PRETE` et `RESERVE` restent à la circulation.
- **Aucun appel réseau dans les tests** : on simule `requests.Session.get`. Les données envoyées à la BnF et à Open Library ne sont **que l'ISBN**.
- Écrans de gestion : `bibliothecaire` et `admin_bu` ; les décisions de clôture (récolement) : `admin_bu`.

### Décisions de ce plan (à valider)

1. **ISBN** :
   - sur « Nouvelle notice », un champ ISBN et un bouton « Pré-remplir » interrogent d'abord la **BnF** (SRU, format `unimarcxchange`), puis **Open Library** si la BnF ne trouve rien ;
   - le formulaire revient pré-rempli (titre, sous-titre, auteurs, éditeur, année, langue, sujets, résumé), et le bibliothécaire relit puis enregistre ;
   - délai de 8 s par source, réponse gardée 24 h en cache Django ;
   - source muette ou en panne → message « Aucune notice trouvée, saisissez-la » ; jamais d'erreur 500 ;
   - ISBN déjà au catalogue → lien vers la notice existante, pas de pré-remplissage.
2. **UNIMARC** :
   - export ISO 2709 (`.mrc`, UTF-8, `100$a` position 26-29 `50  `) depuis `/gestion/export/`, de tout le catalogue ou d'un type de document ;
   - zones : `001`, `010$a`, `100$a`, `101$a`, `200$a$e$f`, `210$c$d`, `330$a`, `606$a`, `676$a`, `700$a$b` (1ᵉʳ auteur), `701$a$b` (suivants) et `995` (exemplaires : `$b` site, `$f` code-barres, `$k` cote, `$o` statut), soit la convention Koha française ;
   - les exemplaires perdus ou retirés ne sont pas exportés.
3. **Récolement** :
   - une campagne par site (`Recolement` : site, ouverte le, close le, ouverte par) ; une seule campagne ouverte par site ;
   - écran de pointage à la douchette : un code-barres scanné marque l'exemplaire **vu** ;
   - code inconnu, exemplaire d'un autre site, ou perdu/retiré retrouvé : message, et le retrouvé est remis `DISPONIBLE` par `changer_statut`, ce qui émet le signal ;
   - bilan :
     - vus ;
     - prêtés ou réservés, comptés présents ;
     - en réparation ;
     - **manquants** = `DISPONIBLE` sur le site et non vus.
   - La clôture, par l'`admin_bu`, passe au choix les manquants en `PERDU` (motif « Récolement du JJ/MM/AAAA ») ou les laisse en l'état, avec un bilan PDF imprimable.
4. **Suggestions d'achat** :
   - tout lecteur connecté propose un titre (titre, auteur, éditeur, ISBN facultatif, motif), avec **5 suggestions ouvertes au plus** ;
   - statuts `NOUVELLE` → `ACCEPTEE` (commandée) | `REFUSEE` (motif obligatoire) → `ARRIVEE` (liée à une notice) ;
   - e-mail au lecteur à chaque décision ; il les suit dans « Mon compte » ;
   - anonymisées 12 mois après leur clôture (cron `anonymiser`) ;
   - une suggestion d'un ISBN déjà au catalogue est refusée d'emblée, avec le lien vers la notice.
5. **Périodiques** :
   - un `Abonnement` porte sur une notice de type `REVUE` : périodicité (hebdomadaire, mensuelle, bimestrielle, trimestrielle, semestrielle, annuelle), fournisseur, site de réception, actif ;
   - **prévision** des numéros attendus (`Numero` : libellé, date prévue) sur 12 mois ;
   - **bulletinage** : réception d'un numéro (date, et au choix création d'un exemplaire empruntable au site, rattaché au numéro) ;
   - un numéro non reçu 30 jours après sa date prévue est **en retard** et apparaît dans la liste des réclamations ;
   - on peut aussi ajouter un numéro hors série.

## Review Focus

1. **Réponse BnF ou Open Library inattendue** (XML tronqué, JSON sans titre, HTTP 500, délai dépassé, ISBN-10 contre 13) : le formulaire s'affiche avec « Aucune notice trouvée », jamais une 500. Test : `test_sources_en_panne_ou_bizarres` (Task 1).
2. **Caractères non ASCII dans l'export UNIMARC** (Aïcha, œ, arabe) : les longueurs du répertoire ISO 2709 se comptent en **octets UTF-8**, sinon le fichier est illisible par Koha. Test : `test_longueurs_en_octets` (Task 2).
3. **Exemplaire prêté pendant le récolement** : il ne doit jamais être déclaré manquant ni passé `PERDU` à la clôture, même s'il n'a pas été scanné. Test : `test_prete_jamais_manquant` (Task 3).
4. **Double clic sur « Clôturer »**, ou un scan arrivé après la clôture : clôture une seule fois ; un scan sur campagne close est refusé (`recolement_clos`). Test : `test_cloture_unique` (Task 3).
5. **Périodicité et fins de mois** (mensuel au 31 janvier, bimestriel au 31 décembre) : des dates valides, sans doublon ni saut. Test : `test_prevision_fins_de_mois` (Task 5).

---

### Task 1: Pré-remplissage par ISBN (BnF puis Open Library)

**Files:**
- Create : `apps/catalogue/isbn_distant.py`, `apps/catalogue/tests/test_isbn_distant.py`, `apps/catalogue/tests/donnees_isbn/` (une réponse BnF réelle en UNIMARC XML, une réponse Open Library, une BnF vide).
- Modify : `views_gestion.notice_nouvelle` (bouton `action=prefill`), `templates/gestion/notice_form.html` (bouton affiché seulement pour une nouvelle notice), `settings/base.py` (`ISBN_SOURCES_DELAI = 8`).

**Interfaces — Produces:**
- `isbn_distant.chercher(isbn: str) -> dict | None` : ne lève jamais.
  - Clés renvoyées : `titre`, `sous_titre`, `auteurs` (liste « Nom, Prénom »), `editeur`, `annee` (int | None), `langue`, `sujets` (liste), `resume`, `source` (`"BnF"` | `"Open Library"`).
  - Cache : `isbn:<isbn13>`, 24 h, y compris pour une réponse vide.
- `isbn_distant.vers_isbn13(isbn: str) -> str`.
- BnF : `https://catalogue.bnf.fr/api/SRU?version=1.2&operation=searchRetrieve&query=bib.isbn%20adj%20"<isbn>"&recordSchema=unimarcxchange&maximumRecords=1`. On lit :
  - `200$a` (titre), `200$e` (sous-titre) ;
  - `700`/`701` `$a, $b` (auteurs) ;
  - `210$c` ou `214$c` (éditeur), `210$d` ou `214$d` (année : 4 chiffres extraits) ;
  - `101$a` (`fre` → Français, `eng` → Anglais, `ara` → Arabe, sinon le code) ;
  - `606$a` (sujets) ; `330$a` (résumé).
- Open Library : `https://openlibrary.org/api/books?bibkeys=ISBN:<isbn>&format=json&jscmd=data`. On lit :
  - `title`, `subtitle` ;
  - `authors[].name`, retourné en « Nom, Prénom » quand il y a deux mots ou plus ;
  - `publishers[0].name`, `publish_date` (année extraite) ;
  - `subjects[].name`, 10 au plus.

- [ ] **Step 1: Tests** :
  - `test_bnf_complet` (fixture réelle) ;
  - `test_repli_open_library_si_bnf_vide` ;
  - `test_isbn10_converti` ;
  - `test_cache_evite_un_second_appel` ;
  - `test_sources_en_panne_ou_bizarres` : `subTest` sur timeout, `ConnectionError`, HTTP 500, XML tronqué, JSON `{}`, JSON sans `title` → `None` ;
  - `test_seul_l_isbn_part` : l'URL appelée ne contient que l'ISBN, sans en-tête d'identification du lecteur ni cookie ;
  - `test_formulaire_prerempli` ;
  - `test_isbn_deja_au_catalogue` : message avec le lien vers la notice ;
  - `test_isbn_invalide_message`.
- [ ] **Step 2–4** ; **Step 5: Commit** — `feat(catalogue): pré-remplissage des notices par ISBN (BnF, Open Library)`

### Task 2: Export UNIMARC

**Files:**
- Create : `apps/catalogue/unimarc.py`, `apps/catalogue/tests/test_unimarc.py`, `templates/gestion/export.html`.
- Modify : `views_gestion.py` (`export`), `urls_gestion.py` (`export/`), `templates/gestion/accueil.html`.

**Interfaces — Produces:**
- `unimarc.enregistrement(notice) -> bytes` : un enregistrement ISO 2709.
  - Guide de 24 octets : longueur, `nam`, `22`, adresse de base, `   `, `450 ` ;
  - répertoire de 12 octets par zone, puis `\x1e` ;
  - champs séparés par `\x1e`, sous-zones introduites par `\x1f`, fin par `\x1d`.
- `unimarc.exporter(notices) -> Iterator[bytes]` : flux d'enregistrements, notices chargées par lots de 200 avec auteurs, sujets et exemplaires préchargés.
- Vue `gestion:export` : GET → formulaire (type de document ou tout) ; `?format=mrc&type=…` → `StreamingHttpResponse`, `catalogue-uddm-AAAA-MM-JJ.mrc`.

- [ ] **Step 1: Tests** :
  - `test_structure_iso2709` : relire l'enregistrement par un petit lecteur écrit dans le test (guide, répertoire) et retrouver chaque zone ;
  - `test_zones_et_sous_zones` : `200$a`, `$f`, `700`/`701`, `606`, `676`, `995$f` ;
  - `test_longueurs_en_octets` : un titre « Œuvres d'Aïcha — الماء » ; les longueurs du répertoire égalent `len(champ.encode())` ;
  - `test_hors_fonds_exclus` ;
  - `test_export_filtre_et_telechargement` ;
  - `test_reserve_au_personnel`.
- [ ] **Step 2–4** ; **Step 5: Commit** — `feat(catalogue): export UNIMARC ISO 2709`

### Task 3: Récolement

**Files:**
- Create : `apps/catalogue/recolement.py` (services et bilan), `apps/catalogue/tests/test_recolement.py`, `templates/gestion/recolement_liste.html`, `templates/gestion/recolement.html`, `static/js/recolement.js` (focus et Entrée, comme le guichet).
- Modify : `models.py` (`Recolement`, `PointageRecolement`) + migration, `views_gestion.py`, `urls_gestion.py`, `conservation.py` (actions).

**Interfaces — Produces:**
- `Recolement(site FK, ouvert_le, ouvert_par, clos_le null, clos_par null, manquants_declares_perdus bool)`. L'unicité « une campagne ouverte par site » passe par une colonne générée `ouvert_cle` (1 si `clos_le` est NULL), comme `Pret.en_cours_cle` : MariaDB ignore les contraintes conditionnelles.
- `PointageRecolement(recolement FK, exemplaire FK, vu_le, par)`, unique `(recolement, exemplaire)`.
- `recolement.ouvrir(site, *, par) -> Recolement` : `admin_bu` ; `recolement_deja_ouvert`.
- `recolement.pointer(recolement, code: str, *, par) -> dict` :
  - retour `{"statut": "vu" | "deja_vu" | "autre_site" | "inconnu" | "retrouve", "exemplaire": Exemplaire | None, "message": str}` ;
  - campagne close → `recolement_clos` ;
  - le code est lu par `circulation.guichet.normaliser_code`.
- `recolement.bilan(recolement) -> dict` : `vus`, `presents_en_circulation`, `en_reparation`, `manquants` (liste d'exemplaires), `total`.
- `recolement.cloturer(recolement, *, par, declarer_perdus: bool) -> dict` : `admin_bu` ; verrou et relecture de `clos_le` ; les manquants passent `PERDU` par `changer_statut` si demandé ; renvoie le bilan.
- `recolement.bilan_pdf(recolement) -> bytes` (reportlab).
- Journal : `recolement_ouvert`, `recolement_clos` → non nominatives.

- [ ] **Step 1: Tests** :
  - `test_ouvrir_une_seule_campagne_par_site` ;
  - `test_pointage` : vu, puis déjà vu, autre site, inconnu, code avec espaces ;
  - `test_perdu_retrouve_remis_en_rayon` : le statut passe `DISPONIBLE` et le signal est émis ;
  - `test_bilan_et_manquants` ;
  - `test_prete_jamais_manquant` ;
  - `test_cloture_declare_perdus` ;
  - `test_cloture_sans_declarer` ;
  - `test_cloture_unique` ;
  - `test_ecran_pointage_douchette` (POST et message) ;
  - `test_bilan_pdf` (en-tête `%PDF`) ;
  - `test_droits` : un bibliothécaire pointe, seul l'`admin_bu` ouvre et clôture.
- [ ] **Step 2–4** ; **Step 5: Commit** — `feat(catalogue): récolement par site, pointage à la douchette et bilan`

### Task 4: Suggestions d'achat

**Files:**
- Create : `apps/acquisitions/{__init__,apps,models,services,forms,views,urls,admin}.py`, `apps/acquisitions/tests.py`, `templates/acquisitions/{suggerer,gestion_liste,gestion_suggestion}.html`, `templates/acquisitions/emails/{acceptee,refusee,arrivee}.txt` (tous avec `{% autoescape off %}`).
- Modify : `settings/base.py`, `bibliotheque_uddm/urls.py` (`/suggestions/`, `/gestion/suggestions/`), `templates/circulation/compte.html` (bloc « Mes suggestions »), `conservation.py` (anonymisation et actions), `templates/confidentialite.html`.

**Interfaces — Produces:**
- `StatutSuggestion(NOUVELLE, ACCEPTEE, REFUSEE, ARRIVEE)`, avec `OUVERTES = (NOUVELLE, ACCEPTEE)`.
- `Suggestion(lecteur FK null SET_NULL, titre 300, auteur 200, editeur 200, isbn 13, motif 500, statut, reponse 500, notice FK null, creee_le, traitee_le null, traitee_par)`.
- `services.suggerer(lecteur, *, titre, auteur="", editeur="", isbn="", motif="") -> Suggestion`. Refus :
  - `titre_requis` ;
  - `isbn_invalide` ;
  - `deja_au_catalogue`, dont le message contient le titre de la notice ;
  - `trop_de_suggestions` (5 ouvertes) ;
  - `champ_trop_long`.
- `services.accepter(s, *, par, reponse="")`, `services.refuser(s, motif, *, par)` (`motif_requis`), `services.marquer_arrivee(s, notice, *, par)`. Toutes passent par `exiger_droit`, prennent un verrou et refusent avec `suggestion_deja_traitee` un statut incompatible. L'e-mail part en `on_commit`.
- Conservation : une suggestion `REFUSEE` ou `ARRIVEE` dont `traitee_le` est plus vieux que `DONNEES_HISTORIQUE_MOIS` passe à `lecteur = NULL`, sous la clé `suggestions` du bilan. Journal : `suggestion_creee` → nominative ; `suggestion_acceptee`, `suggestion_refusee`, `suggestion_arrivee` → nominatives (le détail nomme le lecteur).

- [ ] **Step 1: Tests** :
  - `test_suggerer` ;
  - `test_limite_de_cinq` ;
  - `test_isbn_deja_au_catalogue` ;
  - `test_accepter_refuser_arrivee_et_emails` (apostrophe non échappée dans le corps) ;
  - `test_refus_exige_un_motif` ;
  - `test_transition_interdite` ;
  - `test_compte_montre_mes_suggestions` ;
  - `test_gestion_reservee_au_personnel` ;
  - `test_anonymisees_apres_12_mois` ;
  - `test_anonyme_redirige_vers_connexion`.
- [ ] **Step 2–4** ; **Step 5: Commit** — `feat(acquisitions): suggestions d'achat des lecteurs`

### Task 5: Périodiques — abonnements et bulletinage

**Files:**
- Create : `apps/periodiques/{__init__,apps,models,services,forms,views,urls,admin}.py`, `apps/periodiques/tests.py`, `templates/periodiques/{liste,abonnement,retards}.html`.
- Modify : `settings/base.py`, `bibliotheque_uddm/urls.py` (`/gestion/periodiques/`), `templates/gestion/accueil.html`, `templates/catalogue/notice.html` (numéros reçus d'une revue, avec leurs exemplaires), `conservation.py` (actions).

**Interfaces — Produces:**
- `Periodicite` (`HEBDOMADAIRE`, `MENSUELLE`, `BIMESTRIELLE`, `TRIMESTRIELLE`, `SEMESTRIELLE`, `ANNUELLE`). L'intervalle est de 7 jours pour l'hebdomadaire, de 1, 2, 3, 6 ou 12 **mois** pour les autres.
- `Abonnement(notice FK REVUE, periodicite, debut date, fournisseur 200, site FK, actif, cree_par)`.
- `Numero(abonnement FK, libelle 100, date_prevue, recu_le null, exemplaire OneToOne Exemplaire null, hors_serie bool)`, unique `(abonnement, libelle)`.
- `services.creer_abonnement(notice, *, periodicite, debut, site, fournisseur="", par) -> Abonnement`. Refus `notice_pas_une_revue`.
- `services.prevoir(abonnement, jusqua: date) -> int` : idempotent. Il crée les numéros attendus de `debut` (ou du dernier prévu) à `jusqua`, avec le libellé « JJ/MM/AAAA » de la date prévue. En mensuel, les dates suivent `debut` en conservant le quantième, ramené au dernier jour du mois quand il le faut, **depuis `debut`** (jamais depuis la date précédente), ce qui évite la dérive 31 → 28 → 28.
- `services.recevoir(numero, *, par, le=None, creer_exemplaire: bool) -> Numero`. Refus `deja_recu`. Avec exemplaire : `ajouter_exemplaires(notice, 1, site=abonnement.site, cote=numero.libelle, par=par)`, puis lien. Le signal est émis par `ajouter_exemplaires`.
- `services.ajouter_hors_serie(abonnement, libelle, *, par) -> Numero`.
- `selectors.en_retard(jour=None) -> QuerySet[Numero]` : non reçus, abonnement actif, `date_prevue + 30 j < jour`.
- Journal : `abonnement_cree`, `numero_recu`, `numeros_prevus` → non nominatives.

- [ ] **Step 1: Tests** :
  - `test_abonnement_seulement_sur_une_revue` ;
  - `test_prevision_mensuelle_idempotente` ;
  - `test_prevision_fins_de_mois` : mensuel depuis le 31/01 donne 31/01, 28/02, 31/03, 30/04 ; bimestriel depuis le 31/12 ;
  - `test_hebdomadaire` ;
  - `test_recevoir_avec_exemplaire_empruntable` : `DISPONIBLE`, cote = libellé, empruntable au guichet ;
  - `test_recevoir_deux_fois_refuse` ;
  - `test_retards_et_reclamations` (abonnement inactif exclu) ;
  - `test_hors_serie` ;
  - `test_notice_affiche_les_numeros` ;
  - `test_ecrans_reserves_au_personnel`.
- [ ] **Step 2–4** ; **Step 5: Commit** — `feat(periodiques): abonnements, prévision et bulletinage des revues`

---

## Hors de ce plan

- Les commandes et le budget d'acquisition (bons de commande, fournisseurs, factures).
- L'import UNIMARC (seul l'export est prévu).
- Z39.50.
- Les réclamations envoyées automatiquement aux fournisseurs : la liste est imprimée par la BU.
- La reliure des périodiques.
- Le prêt entre bibliothèques.
