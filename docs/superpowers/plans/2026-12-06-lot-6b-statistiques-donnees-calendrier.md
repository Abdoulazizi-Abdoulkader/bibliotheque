# Bibliothèque UDDM — lot 6b (statistiques, données personnelles, calendrier, PDF progressif) — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Combler quatre écarts relevés à l'analyse : statistiques de la BU, conservation limitée des données personnelles, jours de fermeture dans la circulation, ouverture progressive des PDF sur connexion lente.

**Architecture:** Nouvelle app `apps.statistiques` (lecture seule, aucun modèle). La catégorie et l'entité du lecteur sont **copiées sur le prêt** au moment du prêt, pour que les statistiques survivent à l'anonymisation. `apps.circulation.calendrier` devient la seule source des jours ouverts. `catalogue.views_lecture.servir_fichier` (partagé avec l'API) apprend les requêtes partielles HTTP.

**Tech Stack:** Django 5.2, openpyxl (déjà présent) pour l'export, pdf.js embarqué.

**Spec:** `docs/superpowers/specs/2026-12-06-bibliotheque-design.md` (*Espace lecteur — statistiques simples*) et l'analyse d'écarts du 06/12/2026 (choix de l'utilisateur : historique nominatif **12 mois après retour**). `CLAUDE.md` pour les règles des lots 1-6.

## Global Constraints

- Règles des lots 1-6 inchangées (français, services, `ServiceError`, journal qui ne lève jamais, habilitations, `peut_lire`, `motif_refus`, même 404, contrat `docs/api-v1.md` tenu à jour).
- Historique nominatif des prêts : **12 mois après le retour**, puis anonymisé (choix de l'utilisateur).
- Statistiques demandées par la conception : **prêts par mois, documents les plus consultés, par entité**.
- Dates en jours calendaires de `Africa/Niamey` (`timezone.localdate`).

### Décisions de ce plan (à valider)

1. **Anonymiser = détacher** : `Pret.lecteur` devient nullable ; après 12 mois, `lecteur = NULL`, `prete_par`/`rendu_par` gardés (actes du personnel). Les champs copiés `categorie_lecteur`, `entite_code`, `entite_libelle`, `cycle` restent pour les statistiques. Réservations closes et suspensions terminées depuis 12 mois : **supprimées**.
2. **Journal** : actions de circulation (`pret`, `retour`, `renouvellement`, `perte`, `reservation*`, `mise_de_cote`, `suspension*`, `connexion*`, `jetons_mobiles`) **supprimées après 12 mois** (leurs `details` nomment le lecteur) ; adresse IP effacée de toute ligne après **12 mois** ; le reste du journal (catalogue, droits, règles) conservé **36 mois**. Réglables : `DONNEES_HISTORIQUE_MOIS=12`, `JOURNAL_CONSERVATION_MOIS=36`.
3. **Page publique `/confidentialite/`** : ce qui est conservé, combien de temps, pourquoi, à qui s'adresser — lien en pied de page. Texte à faire relire par le service juridique (loi nigérienne sur les données personnelles).
4. **Jours de fermeture** : dimanche fermé par défaut (`CIRCULATION_JOURS_FERMES = [6]`, réglable), plus des périodes `Fermeture(debut, fin, motif)` saisies par l'`admin_bu` (fériés, vacances). Effets : une échéance qui tombe un jour fermé passe au **prochain jour ouvert** ; les **jours de retard ne comptent que les jours ouverts** (une BU fermée ne crée pas de retard) ; le délai de retrait d'une réservation est de **3 jours ouverts** ; les relances J-2 visent l'échéance réelle. Les prêts déjà en cours gardent leur échéance.
5. **Statistiques** réservées au personnel de la BU, sur une période (par défaut l'année académique en cours, 1er octobre → 30 septembre), export Excel d'une feuille par tableau.
6. **PDF progressif** : requêtes `Range` à **une seule plage** (206, `Content-Range`), plage invalide → 416 ; plusieurs plages → fichier entier (200). `disableRange: false` dans la liseuse.

## Review Focus

1. **Lecteur anonymisé partout** : « Mon compte », l'API `/moi/`, le guichet, les relances ne cassent pas sur un prêt sans lecteur, et ne montrent plus les prêts anonymisés. → `test_compte_et_api_apres_anonymisation` (Task 2).
2. **Prêt en cours ou litige récent jamais anonymisé** (prêt non rendu, prêt perdu depuis moins de 12 mois, suspension en cours) → intact. → `test_ce_qui_n_est_pas_anonymise` (Task 2).
3. **Fermeture saisie après des prêts** (vacances ajoutées en cours d'année) → les échéances existantes ne bougent pas, mais le retard ne compte pas les jours fermés. → `test_fermeture_ajoutee_apres_le_pret` (Task 3).
4. **Plage HTTP mal formée ou hors fichier** (`bytes=999999-`, `bytes=abc`, `bytes=5-2`, plusieurs plages) → 416 ou fichier entier, jamais 500, droit de lecture vérifié avant. → `test_plages_invalides` (Task 4).
5. **Statistiques d'une période vide ou à cheval sur l'anonymisation** → zéros, pas d'erreur ; les prêts anonymisés comptent toujours. → `test_statistiques_survivent_a_l_anonymisation` (Task 2).

---

### Task 1: Statistiques et export

**Files:** create `apps/statistiques/{__init__,apps,calculs,export,views,urls}.py`, `templates/statistiques/tableau.html`, `apps/statistiques/tests.py` ; modify `apps/circulation/models.py` (`Pret.categorie_lecteur`, `entite_code`, `entite_libelle`, `cycle`, copiés par `services.preter`), migration circulation + migration de données (copie depuis le lecteur pour les prêts existants), `settings/base.py`, `bibliotheque_uddm/urls.py` (`/gestion/statistiques/`), `templates/gestion/accueil.html` (lien).

**Interfaces — Produces:**
- `calculs.periode_par_defaut(jour=None) -> tuple[date, date]` (1er octobre → 30 septembre contenant `jour`).
- `calculs.calculer(debut: date, fin: date) -> dict` avec les clés : `prets_par_mois` `[{"mois": "2026-10", "prets": n, "retours": n}]` (tous les mois de la période, zéros compris) ; `prets_par_categorie` ; `prets_par_entite` (`entite_libelle`, « Non renseignée » si vide) ; `plus_empruntes` (10 notices : titre, n) ; `plus_consultes` (10 ressources, somme de `ConsultationJournaliere`) ; `retards` (`{"rendus_en_retard": n, "taux": float}`) ; `reservations` (`creees`, `honorees`, `expirees`, `annulees`) ; `fonds` (notices, exemplaires par statut, par site, ressources numériques) ; `lecteurs_actifs` (lecteurs distincts ayant emprunté, **non anonymisés seulement**, à titre indicatif).
- `export.classeur(stats: dict) -> bytes` (une feuille par clé, en-têtes en français).
- Vue `statistiques:tableau` (`bibliothecaire`/`admin_bu`), paramètres `debut`, `fin` (AAAA-MM-JJ, invalides → période par défaut), `?format=xlsx` → téléchargement `statistiques-AAAA-MM-JJ-AAAA-MM-JJ.xlsx`.

- [ ] **Step 1: Tests** — `test_periode_academique` (5 déc. 2026 → 1/10/2026–30/9/2027 ; 15 sept. 2026 → 1/10/2025–30/9/2026) ; `test_prets_par_mois_avec_zeros` ; `test_par_categorie_et_entite_depuis_le_pret` (l'entité changée sur le lecteur après le prêt ne change pas la statistique) ; `test_plus_empruntes_et_plus_consultes` ; `test_taux_de_retard` ; `test_periode_vide` ; `test_export_excel` (feuilles et en-têtes) ; `test_reserve_au_personnel` (étudiant → 403) ; `test_parametres_invalides`.
- [ ] **Step 2–4**, **Step 5: Commit** — `feat(statistiques): tableau de bord de la BU et export Excel`

### Task 2: Données personnelles — anonymisation et conservation

**Files:** create `apps/circulation/conservation.py`, `management/commands/anonymiser.py`, `templates/confidentialite.html`, `apps/circulation/tests/test_conservation.py` ; modify `Pret.lecteur` (nullable, `SET_NULL`), `apps/common/urls.py` + `views.py` (`/confidentialite/`), `templates/base.html` (pied de page), `settings/base.py`, `README.md` (crontab), `CLAUDE.md`.

**Interfaces — Consumes:** Task 1 (champs copiés). **Produces:**
- `conservation.anonymiser(jour=None) -> dict` (`{"prets": n, "reservations": n, "suspensions": n, "journal_supprime": n, "ip_effacees": n}`) — idempotent ; seuils selon la décision 2.
- Commande `anonymiser [--jour AAAA-MM-JJ]`, crontab quotidienne 1 h.
- Partout où un prêt est affiché ou relancé : `lecteur` peut être `None` (le guichet ne montre que les prêts en cours ; « Mon compte » et l'API filtrent déjà par lecteur).

- [ ] **Step 1: Tests** — `test_pret_rendu_depuis_plus_de_12_mois_anonymise` ; `test_ce_qui_n_est_pas_anonymise` (en cours, rendu il y a 11 mois, suspension en cours) ; `test_reservations_et_suspensions_anciennes_supprimees` ; `test_journal_circulation_supprime_ip_effacee_reste_conserve` ; `test_idempotent` ; `test_compte_et_api_apres_anonymisation` ; `test_statistiques_survivent_a_l_anonymisation` ; `test_page_confidentialite_publique` (durées affichées depuis les réglages) ; `test_commande`.
- [ ] **Step 2–4**, **Step 5: Commit** — `feat(circulation): anonymisation des prêts après 12 mois, conservation du journal, page de confidentialité`

### Task 3: Jours de fermeture

**Files:** create `apps/circulation/calendrier.py`, `apps/circulation/tests/test_calendrier.py`, `templates/circulation/fermetures.html` ; modify `models.py` (`Fermeture`), `services.py` (`preter`, `renouveler`, `mettre_de_cote`, `rendre`, `relancer`), `selectors.py`, `apps/api/serializers.py`, `views_regles.py`/`urls.py` (écran `circulation:fermetures`, `admin_bu`), `settings/base.py`.

**Interfaces — Produces:**
- `Fermeture(debut Date, fin Date ≥ debut, motif CharField(150))` ; service `enregistrer_fermeture(debut, fin, motif, *, par)`, `supprimer_fermeture(f, *, par)` (`admin_bu`, journalisé ; `fin < debut` → `dates_invalides`).
- `calendrier.est_ouvert(jour) -> bool`, `calendrier.prochain_jour_ouvert(jour) -> date` (jour lui-même s'il est ouvert ; borne de recherche 400 jours → `ServiceError("Aucun jour d'ouverture…", code="calendrier_ferme")`), `calendrier.jours_ouverts_entre(debut, fin) -> int` (jours ouverts dans `]debut, fin]`), `calendrier.ajouter_jours_ouverts(jour, n) -> date`.
- Échéance = `prochain_jour_ouvert(aujourd'hui + durée)` ; retard = `jours_ouverts_entre(echeance, jour)` (remplace `Pret.jours_de_retard` partout ; la méthode du modèle délègue au calendrier) ; `expire_le = ajouter_jours_ouverts(aujourd'hui, 3)`.

- [ ] **Step 1: Tests** — `test_dimanche_ferme_par_defaut` ; `test_echeance_reportee_au_prochain_jour_ouvert` ; `test_retard_ne_compte_que_les_jours_ouverts` (vacances de 10 jours après l'échéance) ; `test_suspension_suit_les_jours_ouverts_de_retard` ; `test_retrait_de_reservation_en_jours_ouverts` ; `test_fermeture_ajoutee_apres_le_pret` ; `test_ecran_fermetures_admin_bu_seulement` ; `test_calendrier_entierement_ferme` ; `test_api_jours_de_retard`.
- [ ] **Step 2–4**, **Step 5: Commit** — `feat(circulation): jours de fermeture — échéances, retards et retraits en jours ouverts`

### Task 4: Ouverture progressive des PDF

**Files:** modify `apps/catalogue/views_lecture.py` (`servir_fichier`), `static/js/liseuse.js` (`disableRange: false`), `apps/catalogue/tests/test_lecture.py`, `apps/api/tests/test_catalogue.py`, `docs/api-v1.md`.

**Interfaces — Produces:** `servir_fichier(ressource, *, telechargement=False, plage: str | None = None)` — lit `HTTP_RANGE` passé par l'appelant ; `Accept-Ranges: bytes` toujours ; une plage valide → 206 + `Content-Range: bytes a-b/taille` + `Content-Length` ; plage hors fichier → 416 + `Content-Range: bytes */taille` ; syntaxe invalide ou plusieurs plages → 200 entier. Les en-têtes de protection (`nosniff`, `no-store`) restent.

- [ ] **Step 1: Tests** — `test_plage_simple_206` (octets exacts), `test_plage_ouverte` (`bytes=100-`), `test_plage_suffixe` (`bytes=-50`), `test_plages_invalides` (`bytes=999999-` → 416 ; `bytes=abc`, `bytes=5-2`, `bytes=0-1,4-5` → 200), `test_plage_refusee_sans_droit` (404 avant toute lecture), `test_api_fichier_signe_accepte_les_plages`.
- [ ] **Step 2–4** ; **Step 5: essai manuel** — liseuse sur un PDF de plusieurs Mo, onglet réseau : des 206 ; **Step 6: Commit** — `feat(lecture): requêtes partielles HTTP pour ouvrir les PDF progressivement`

---

## Hors de ce plan
Lot 6c (dépôt des mémoires et thèses, moissonnage, API de doublons pour SysUDDM), lot 6d (ISBN, UNIMARC, récolement, suggestions, périodiques), lot 6e (accessibilité) ; export des données d'un lecteur à sa demande ; compression des PDF déposés.
