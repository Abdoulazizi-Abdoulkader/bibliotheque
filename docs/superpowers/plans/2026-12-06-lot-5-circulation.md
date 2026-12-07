# Bibliothèque UDDM — lot 5 (circulation) — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prêter, rendre, renouveler et réserver les exemplaires papier, au guichet (douchette) et depuis l'espace lecteur, avec règles par catégorie, suspensions pour retard et relances par e-mail.

**Architecture:** Nouvelle app `apps.circulation`. Toute la logique dans `circulation/services.py` (transactions, `select_for_update` sur l'exemplaire puis sur le lecteur), `ServiceError(code=…)`, journal. Les statuts `PRETE` et `RESERVE` de `Exemplaire` ne sont posés **que** par ce module (le catalogue les refuse déjà). Les crons sont des commandes `manage.py` idempotentes.

**Tech Stack:** Django 5.2, envoi d'e-mails par `django.core.mail` (SMTP O2switch en prod, console en dev, `locmem` en test).

**Spec:** `docs/superpowers/specs/2026-12-06-bibliotheque-design.md` (section *Circulation*). `CLAUDE.md` pour les règles des lots 1-4.

## Global Constraints

- Règles des lots 1-4 inchangées (français, gabarits, `services.py`, `ServiceError`, journal qui ne lève jamais, habilitations, `json_script` jamais `|safe`).
- Règles par défaut (spec) : **étudiant 3 documents / 14 j / 1 renouvellement ; personnel (`ENSEIGNANT`, `PAT`) 5 / 30 j / 2**, réglables par l'`admin_bu`.
- Réservation : file **FIFO** par notice, mise de côté au retour d'un exemplaire, **expire 3 j** après la mise de côté.
- **Retard → suspension** : jours de suspension = jours de retard ; pas d'amende en argent.
- Guichet : douchette = clavier ; prêt et retour en deux gestes.
- Crons : `relancer_retards` (e-mail J-2 et retard), `expirer_reservations`.
- Dates en **jours calendaires**, fuseau `Africa/Niamey` (`TIME_ZONE`), `timezone.localdate()`.

### Décisions de ce plan (à valider)

1. **Identifier le lecteur au guichet** : la douchette lit le matricule de la carte (`UDDM…`). Il est cherché parmi les `sub` des lecteurs eScolarité **et** ENT ; si les deux existent (même matricule chez les deux fournisseurs), le guichet fait choisir. Recherche aussi par nom. **Un lecteur qui ne s'est jamais connecté n'existe pas ici** : le guichet le dit (« qu'il se connecte une fois, sur un poste de la BU ou son téléphone ») — aucune création de compte au guichet en v1.
2. **Données périmées** : l'inscription et l'état du compte ne sont connus qu'à la connexion. Un **étudiant** n'emprunte, ne renouvelle et ne réserve que si sa dernière connexion (`derniere_synchro`) date de **moins de 120 jours** (réglable `CIRCULATION_FRAICHEUR_JOURS`) ; sinon « reconnectez-vous une fois pour mettre à jour votre inscription ». Le personnel n'a pas cette condition. C'est la réponse, au lot 5, au compte fermé chez le fournisseur (laissé ouvert au lot 2).
3. **Quota** : le nombre maximal de prêts compte **tous** les prêts en cours du lecteur, tous types confondus (règle générale de sa catégorie). La **durée** et le nombre de renouvellements peuvent varier par type de document (règle spécifique `categorie` + `type_document`, sinon règle générale).
4. **Blocages** : un lecteur **suspendu** ou ayant **un prêt en retard** ne peut ni emprunter, ni renouveler, ni réserver. Il peut toujours rendre.
5. **Suspension** : au retour d'un prêt en retard de N jours, suspension de N jours **à la suite** de celle en cours (cumul). L'`admin_bu` peut lever une suspension (motif obligatoire, journalisé).
6. **Renouvellement** : nouvelle échéance = **aujourd'hui + durée** ; refusé si une réservation attend sur la notice, si le prêt est en retard, ou si le nombre de renouvellements est atteint. Possible par le lecteur (« mon compte ») et au guichet.
7. **Réservation** : seulement si **aucun exemplaire n'est disponible** (tous sites) ; au plus **3 réservations actives** par lecteur ; pas deux sur la même notice ; pas sur une notice déjà empruntée par lui. Retrait au **site de l'exemplaire mis de côté**. Le lecteur peut annuler.
8. **E-mails** (adresse reçue du fournisseur ; sans adresse, rien n'est envoyé) : rappel **J-2**, retard **J+1 puis tous les 7 jours**, réservation **mise de côté**. Un e-mail qui échoue ne bloque rien (consigné).
9. **Exemplaire perdu** pendant un prêt : le guichet le déclare perdu → prêt clos, exemplaire `PERDU`, journal ; pas de suspension ni d'amende en v1.
10. **Jours de fermeture** (fériés, vacances) non gérés en v1 : une échéance peut tomber un dimanche.

## Review Focus

1. **Double scan / deux guichets** sur le même exemplaire au même moment → un seul prêt (`select_for_update` sur l'exemplaire, contrainte « un prêt en cours par exemplaire »). → `test_un_seul_pret_en_cours_par_exemplaire` (Task 2).
2. **Retour d'un exemplaire réservé par un autre** : le retour le met de côté pour le premier de la file, pas en rayon ; le prêt de cet exemplaire à un autre lecteur est refusé. → `test_retour_met_de_cote_pour_le_premier`, `test_exemplaire_mis_de_cote_reserve_a_son_lecteur` (Task 3).
3. **Code scanné inconnu ou mauvais champ** (carte scannée dans le champ exemplaire, code `EX` dans le champ lecteur, espaces, minuscules) → message clair, rien n'est écrit. → `test_guichet_codes_croises` (Task 4).
4. **Cron relancé deux fois le même jour** → pas de second e-mail, pas de double expiration. → `test_relances_idempotentes`, `test_expiration_idempotente` (Task 5).
5. **Étudiant non inscrit ou données de plus de 120 jours** → refus avec la raison, au guichet comme dans « mon compte ». → `test_etudiant_perime_refuse` (Task 1).

---

## Structure des fichiers

```
backend/apps/circulation/
  models.py         # RegleCirculation, Pret, Reservation, Suspension
  regles.py         # regle_pour, motif_refus, quota
  services.py       # preter, rendre, renouveler, declarer_perdu, reserver, annuler_reservation,
                    # expirer_reservations, lever_suspension
  notifications.py  # e-mails (ne lèvent jamais)
  guichet.py        # identifier_lecteur, identifier_exemplaire (lecture des codes scannés)
  views_guichet.py  views_compte.py  views_regles.py  urls.py  forms.py
  management/commands/{relancer_retards,expirer_reservations}.py
  migrations/0001_initial.py 0002_regles_par_defaut.py
  tests/{fabriques,test_regles,test_prets,test_reservations,test_guichet,test_compte,test_crons}.py
backend/templates/circulation/{guichet,compte,regles}.html  emails/*.txt
```

---

### Task 1: Modèles, règles de circulation, droit d'emprunter

**Files:** create `apps/circulation/{__init__,apps,models,regles,admin}.py`, migrations `0001`, `0002_regles_par_defaut` (données), `views_regles.py`, `templates/circulation/regles.html`, `tests/{fabriques,test_regles}.py` ; modify `settings/base.py` (`INSTALLED_APPS`, `CIRCULATION_FRAICHEUR_JOURS = config(..., default=120, cast=int)`, e-mail par environnement : `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_SSL`, `DEFAULT_FROM_EMAIL` lus par `config`, console en dev), `bibliotheque_uddm/urls.py` (`/circulation/`).

**Interfaces — Produces:**
- `RegleCirculation(categorie, type_document blank="" = règle générale, max_prets PositiveSmallInteger, duree_jours PositiveSmallInteger, renouvellements PositiveSmallInteger)`, unicité `(categorie, type_document)`. Migration de données : `ETUDIANT` 3/14/1, `ENSEIGNANT` 5/30/2, `PAT` 5/30/2 (générales).
- `Pret(exemplaire FK PROTECT, lecteur FK PROTECT, date_pret DateTime, echeance Date, date_retour DateTime null, renouvellements PositiveSmallInteger 0, perdu bool, derniere_relance Date null, prete_par / rendu_par FK null)`. Contrainte : **un seul prêt en cours par exemplaire** (`UniqueConstraint(fields=["exemplaire"], condition=Q(date_retour__isnull=True), name="pret_en_cours_unique")`). Propriétés `en_cours`, `jours_de_retard(jour=None) -> int`.
- `Reservation(notice FK, lecteur FK, creee_le, statut ∈ {EN_ATTENTE, MISE_DE_COTE, HONOREE, ANNULEE, EXPIREE}, exemplaire FK null, mise_de_cote_le DateTime null, expire_le Date null)`, contrainte « une réservation active (`EN_ATTENTE`/`MISE_DE_COTE`) par lecteur et notice ».
- `Suspension(lecteur FK, debut Date, fin Date, motif, pret FK null, levee_le DateTime null, levee_par FK null, motif_levee)`.
- `regles.py` :
  - `regle_pour(lecteur, type_document) -> RegleCirculation | None` (spécifique, sinon générale, sinon None).
  - `suspendu_jusqua(lecteur, jour=None) -> date | None` (plus grande `fin` ≥ jour parmi les suspensions non levées).
  - `motif_refus(lecteur, *, pour: str) -> str | None` — `pour` ∈ `"emprunter"`, `"renouveler"`, `"reserver"` ; dans l'ordre : compte inactif ; catégorie sans règle (`TECHNIQUE`, `EXTERIEUR`) ; étudiant non inscrit (« Inscription à l'année courante requise. ») ; étudiant périmé (« Reconnectez-vous une fois pour mettre à jour votre inscription. ») ; suspendu (« Suspendu jusqu'au JJ/MM/AAAA. ») ; prêt en retard (« Rendez d'abord les documents en retard. »).
- Écran `circulation:regles` (`admin_bu`) : tableau éditable des règles générales + ajout d'une règle par type ; service `enregistrer_regle(...)` dans `services.py` (valeurs 1..50 prêts, 1..365 jours, 0..10 renouvellements), journalisé.

- [ ] **Step 1: Tests** (`test_regles.py`) — `test_regles_par_defaut_de_la_spec` (les trois lignes exactes) ; `test_regle_specifique_avant_generale` ; `test_motifs_de_refus` (un sous-test par motif, ordre ci-dessus) ; `test_etudiant_perime_refuse` (`derniere_synchro` à J-121 → refus, à J-119 → accepté ; personnel à J-400 → accepté) ; `test_suspension_levee_ne_compte_plus` ; `test_regles_editables_par_admin_bu_seulement` (bibliothécaire → 403) ; `test_valeurs_de_regle_bornees`.
- [ ] **Step 2–4:** échec, implémentation, `python manage.py test apps.circulation` → OK.
- [ ] **Step 5: Commit** — `feat(circulation): modèles, règles par catégorie et droit d'emprunter`

### Task 2: Prêt, retour, renouvellement, perte, suspensions

**Files:** create `apps/circulation/services.py`, `tests/test_prets.py`.

**Interfaces — Consumes:** Task 1. **Produces** (tous exigent `bibliothecaire`/`admin_bu` sauf mention, journalisent, verrouillent l'exemplaire puis le lecteur) :
- `preter(exemplaire, lecteur, *, par) -> Pret` — exemplaire `DISPONIBLE`, ou `RESERVE` **pour ce lecteur** (réservation `MISE_DE_COTE` → `HONOREE`) ; site actif ; `motif_refus(lecteur, pour="emprunter")` ; quota. Codes : `exemplaire_indisponible`, `exemplaire_reserve_pour_un_autre`, `lecteur_refuse` (message = motif), `quota_atteint` (« 3 prêts en cours sur 3 »). Échéance = aujourd'hui + `duree_jours`. Exemplaire → `PRETE`.
- `rendre(exemplaire, *, par) -> dict` — `{"pret", "jours_de_retard", "suspension": Suspension|None, "reservation": Reservation|None}` ; code `pas_de_pret_en_cours`. Retard N > 0 → `Suspension(debut = max(aujourd'hui, fin en cours + 1 j), fin = debut + N - 1)`. Puis `reservations.mettre_de_cote(exemplaire)` (Task 3 ; en Task 2 : exemplaire → `DISPONIBLE`, crochet appelé ensuite).
- `renouveler(pret, *, par) -> Pret` — **le lecteur lui-même ou le personnel** ; codes `renouvellements_epuises`, `pret_en_retard`, `reservation_en_attente`, `lecteur_refuse`. `echeance = aujourd'hui + duree_jours`.
- `declarer_perdu(pret, *, par, motif)` — prêt clos (`perdu=True`, `date_retour`), exemplaire `PERDU`.
- `lever_suspension(suspension, *, par, motif)` — `admin_bu` seulement, motif obligatoire.

- [ ] **Step 1: Tests** — `test_preter_pose_echeance_et_statut` (étudiant : +14 j, `PRETE`) ; `test_quota_atteint` ; `test_exemplaire_deja_prete` ; `test_un_seul_pret_en_cours_par_exemplaire` (deux `preter` successifs → le second `exemplaire_indisponible` ; insertion directe d'un second prêt en cours → `IntegrityError`) ; `test_site_ferme_refuse` ; `test_lecteur_suspendu_ou_en_retard_refuse` ; `test_rendre_a_l_heure` ; `test_rendre_en_retard_suspend_n_jours` (5 j de retard → 5 j) ; `test_suspensions_cumulees` ; `test_renouveler` (lecteur lui-même, nouvelle échéance aujourd'hui + durée, compteur) ; `test_renouvellements_epuises` ; `test_renouveler_le_pret_d_un_autre_refuse` (`interdit`) ; `test_declarer_perdu` ; `test_lever_suspension_admin_bu_seulement` ; `test_journal` (`pret`, `retour`, `renouvellement`, `perte`, `suspension_levee`).
- [ ] **Step 2–4**, **Step 5: Commit** — `feat(circulation): prêts, retours, renouvellements et suspensions`

### Task 3: Réservations

**Files:** create `apps/circulation/reservations.py` (ou section de `services.py`), `notifications.py`, `templates/circulation/emails/{rappel,retard,reservation_prete}.txt`, `tests/test_reservations.py`.

**Interfaces — Produces:**
- `reserver(notice, lecteur, *, par) -> Reservation` — `par` = le lecteur ou le personnel ; codes `exemplaire_disponible` (« Un exemplaire est en rayon : empruntez-le au guichet. »), `deja_reservee`, `deja_empruntee`, `trop_de_reservations` (3), `aucun_exemplaire` (notice sans exemplaire au fonds), `lecteur_refuse`.
- `annuler_reservation(reservation, *, par)` — le lecteur ou le personnel ; si `MISE_DE_COTE`, l'exemplaire passe au suivant de la file (ou `DISPONIBLE`).
- `mettre_de_cote(exemplaire) -> Reservation | None` — appelé par `rendre` : premier `EN_ATTENTE` de la notice (ordre `creee_le`, `pk`) → `MISE_DE_COTE`, `exemplaire`, `expire_le = aujourd'hui + 3`, exemplaire `RESERVE`, e-mail ; sinon `DISPONIBLE`.
- `expirer_reservations(jour=None) -> int` — `MISE_DE_COTE` avec `expire_le < jour` → `EXPIREE`, exemplaire → `mettre_de_cote` (suivant) ; idempotent.
- `notifications.envoyer(lecteur, modele, contexte) -> bool` — ne lève jamais ; `False` sans adresse ; consigné sur `bibliotheque.notifications`.
- `rang_dans_la_file(reservation) -> int`.

- [ ] **Step 1: Tests** — `test_reserver_si_rien_en_rayon` ; `test_refus_si_disponible` ; `test_limites` (déjà réservée, déjà empruntée, 3 max, lecteur refusé) ; `test_retour_met_de_cote_pour_le_premier` (FIFO sur deux lecteurs, e-mail dans `mail.outbox`, exemplaire `RESERVE`) ; `test_exemplaire_mis_de_cote_reserve_a_son_lecteur` (`preter` à un autre → `exemplaire_reserve_pour_un_autre` ; à lui → réservation `HONOREE`) ; `test_renouvellement_refuse_si_file` ; `test_annuler_mise_de_cote_passe_au_suivant` ; `test_expiration_passe_au_suivant_puis_en_rayon` ; `test_expiration_idempotente` ; `test_email_sans_adresse_ou_en_echec_ne_bloque_rien`.
- [ ] **Step 2–4**, **Step 5: Commit** — `feat(circulation): réservations en file d'attente et mise de côté`

### Task 4: Guichet web et espace lecteur

**Files:** create `guichet.py`, `views_guichet.py`, `views_compte.py`, `forms.py`, `urls.py`, `templates/circulation/{guichet,compte}.html`, `static/js/guichet.js`, `tests/{test_guichet,test_compte}.py` ; modify `templates/base.html` (liens « Guichet » si `droits.gestion`, « Mon compte » si connecté), `templates/catalogue/notice.html` (bouton « Réserver » si `motif_refus` est vide et rien en rayon), `CLAUDE.md`.

**Interfaces — Produces:**
- `guichet.normaliser_code(texte) -> str` (espaces retirés, majuscules).
- `guichet.identifier_lecteur(code) -> list[Lecteur]` — matricule exact parmi `sub` des fournisseurs `ESCOLARITE`/`ENT` ; sinon recherche par nom (≥ 3 caractères, 10 résultats). Un code `EX…` → `ServiceError("C'est un code d'exemplaire : scannez la carte du lecteur.", code="code_exemplaire")`.
- `guichet.identifier_exemplaire(code) -> Exemplaire` — `EX` + 7 chiffres ; code `UDDM…` → `code_lecteur` ; inconnu → `exemplaire_inconnu`.
- Page `circulation:guichet` (personnel) — deux onglets :
  - **Prêt** : champ lecteur (autofocus) → fiche (nom, catégorie, entité, prêts en cours avec échéances, suspension, réservations mises de côté, motif de refus en rouge) ; puis champ exemplaire → prêt ; le champ exemplaire reprend le focus pour enchaîner. Lecteur gardé en session (`guichet_lecteur`) jusqu'à « Lecteur suivant ».
  - **Retour** : champ exemplaire seul → retour ; affiche le retard, la suspension créée, et **en évidence** « Mettre de côté pour <nom> » si une réservation l'a pris.
  - Actions secondaires sur un prêt de la fiche : renouveler, déclarer perdu (motif).
  - POST classiques (pas d'API) ; `guichet.js` seulement pour le focus et l'envoi sur « Entrée » de la douchette.
- Page `circulation:compte` (connecté) : prêts en cours (échéance, retard en rouge, bouton Renouveler si possible), réservations (rang, mise de côté jusqu'au …, site, Annuler), suspension en cours, historique des 50 derniers prêts. Notice : bouton « Réserver ».

- [ ] **Step 1: Tests** — `test_guichet_reserve_au_personnel` ; `test_parcours_pret_en_deux_gestes` ; `test_parcours_retour_en_un_geste` ; `test_guichet_codes_croises` (EX dans lecteur, UDDM dans exemplaire, `" ex0000001 "` accepté, inconnu → message, rien d'écrit) ; `test_matricule_chez_deux_fournisseurs_fait_choisir` ; `test_lecteur_jamais_connecte` (message « se connecte une fois ») ; `test_retour_annonce_la_mise_de_cote` ; `test_compte_affiche_prets_et_reservations` ; `test_compte_renouveler_et_annuler` ; `test_reserver_depuis_la_notice` ; `test_compte_n_affiche_que_ses_prets`.
- [ ] **Step 2–4** ; **Step 5: essai manuel** (`runserver`, Playwright : prêt et retour au clavier, comme une douchette) ; **Step 6: `CLAUDE.md`** (section *Circulation*) ; **Step 7: Commit** — `feat(circulation): guichet de prêt et de retour, espace lecteur`

### Task 5: Crons et relances

**Files:** create `management/commands/{relancer_retards,expirer_reservations}.py`, `tests/test_crons.py` ; modify `notifications.py`, `README.md` (lignes crontab O2switch).

**Interfaces — Produces:**
- `services.relancer(jour=None) -> dict` (`{"rappels": n, "retards": n}`) : rappel aux prêts en cours dont `echeance == jour + 2` ; retard aux prêts en cours dont `echeance < jour` et (`derniere_relance` nulle **ou** `derniere_relance <= jour - 7`) ; pose `derniere_relance = jour` (rappel compris) — idempotent dans la journée.
- `relancer_retards` et `expirer_reservations` : `--jour AAAA-MM-JJ` (essais), affichent le bilan, sortie 0 même si des e-mails échouent.
- Crontab documentée : `relancer_retards` à 7 h, `expirer_reservations` à 0 h 30.

- [ ] **Step 1: Tests** — `test_rappel_j_moins_2` ; `test_retard_j_plus_1_puis_hebdomadaire` (J+1 envoyé, J+3 non, J+8 envoyé) ; `test_relances_idempotentes` ; `test_commande_relancer_retards` (`call_command`, sortie) ; `test_commande_expirer_reservations`.
- [ ] **Step 2–4**, **Step 5: Commit** — `feat(circulation): relances de retard et expiration des réservations (cron)`

---

## Hors de ce plan
API et mobile (lot 6) ; statistiques (prêts par mois, par entité) ; jours de fermeture ; amendes ; impression de reçus de prêt ; inscription de lecteurs au guichet (extérieurs) ; SMS.
