# Bibliothèque UDDM — lot 6c (dépôt des mémoires et thèses, OAI-PMH, recherche de doublons) — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Faire de la bibliothèque le dépôt institutionnel de l'UDDM. L'étudiant dépose son mémoire ou sa thèse. La BU le valide. Le travail entre alors au catalogue, est moissonnable en OAI-PMH, et SysUDDM peut y chercher des sujets déjà traités.

**Architecture:**
- Nouvelle app `apps.depots`. Le modèle `Depot` porte le dossier de l'étudiant : métadonnées, PDF dans le stockage protégé, consentement, licence, embargo et statut.
- Toute écriture passe par `depots/services.py`. La validation crée la `Notice` et la `RessourceNumerique` **par les services du catalogue** (`creer_notice`, `ajouter_ressource`), pour que la recherche, le journal et `texte_recherche` restent justes.
- L'embargo devient un champ de `RessourceNumerique`, appliqué par `peut_lire`, qui reste la seule règle de lecture.
- OAI-PMH (`depots/oai.py`) et l'API de doublons (`apps/api`) ne font que lire.

**Tech Stack:** Django 5.2, DRF (déjà là), `xml.etree.ElementTree` pour l'OAI-PMH. Aucune dépendance nouvelle.

**Spec:**
- La conception `docs/superpowers/specs/2026-12-06-bibliotheque-design.md` classait « moissonnage OAI-PMH » parmi les non-objectifs de la v1. L'analyse d'écarts du 06/12/2026 l'a réintégré à la demande de l'utilisateur (« traite tous les écarts »).
- Choix de l'utilisateur : **l'étudiant dépose, la BU valide** ; diffusion par défaut **Communauté UDDM**.
- Module « sujets de recherche » de SysUDDM (plus tard, dans ce dépôt-là) : il interrogera la recherche de doublons de ce lot.
- `CLAUDE.md` pour les règles des lots 1-6b.

## Global Constraints

- Les règles des lots 1-6b restent inchangées :
  - texte en français ;
  - logique dans les services, violation d'une règle → `ServiceError(message, code=…)` ;
  - journal qui ne lève jamais ; toute nouvelle action journalisée va dans `conservation.ACTIONS_NOMINATIVES` ou `ACTIONS_NON_NOMINATIVES` ;
  - `peut_lire` est la seule règle de lecture ; absent, refusé ou retiré → même 404 ;
  - `{# #}` sur une ligne, jamais `|safe` ;
  - longueurs contrôlées dans les services (`champ_trop_long`) ;
  - le contrat `docs/api-v1.md` documente toute route de `apps/api`.
- Fichiers : PDF seulement (contrôlé **sur le contenu** par `stockage.valider_fichier`), dans `PROTEGE_ROOT`, sous un nom aléatoire, jamais servis hors d'une vue qui vérifie le droit.
- Diffusion par défaut : `COMMUNAUTE`.

### Décisions de ce plan (à valider)

1. **Qui dépose** : un lecteur `ETUDIANT` connecté, **inscrit ou non** à l'année courante. Un diplômé de l'an passé doit pouvoir déposer, puisque la soutenance précède souvent le dépôt. Le personnel ne dépose pas pour un étudiant.
2. **Dossier** :
   - type `MEMOIRE` ou `THESE` ;
   - titre (300), sous-titre ;
   - résumé, 50 caractères au moins ;
   - mots-clés, de 1 à 10 ;
   - langue ;
   - date de soutenance, ni future ni antérieure à 1990 ;
   - directeur (200) et co-auteurs, 0 à 3 noms ;
   - entité, section et cycle **copiés du lecteur** au dépôt ;
   - PDF de `RESSOURCE_TAILLE_MAX` au plus.
3. **Consentement**. L'étudiant coche deux attestations obligatoires :
   - être l'auteur, et le texte est la version validée par le jury ;
   - autoriser l'UDDM à conserver et diffuser le texte selon ses choix.

   Le texte exact des attestations (`CONSENTEMENT_VERSION = "2026-12"`) et l'horodatage sont enregistrés.

   Ses choix :
   - **diffusion** : `PUBLIC` (accès libre sur Internet), `COMMUNAUTE` (Communauté UDDM, par défaut) ou `SIGNALEMENT` (notice seule, texte non diffusé en ligne) ;
   - **licence** : `TOUS_DROITS` (tous droits réservés, par défaut), `CC_BY`, `CC_BY_SA`, `CC_BY_NC`, `CC_BY_NC_ND`. Une licence Creative Commons rend le texte **téléchargeable**, sinon il est en lecture seule ;
   - **embargo** : 0, 6, 12, 24 ou 60 mois, avec un motif obligatoire au-delà de 0 (brevet, publication en cours, confidentialité).
4. **Statuts** :
   - le dépôt part en `SOUMIS` ;
   - la BU peut le passer à `A_CORRIGER` (motif obligatoire) ; l'étudiant le corrige, et il repasse en `SOUMIS` ;
   - la BU le passe enfin à `VALIDE` ou `REFUSE` (motif obligatoire) ;
   - l'étudiant peut le retirer tant qu'il n'est pas validé (`RETIRE`) ;
   - un dépôt validé ne se modifie plus que par la gestion du catalogue ;
   - un e-mail part à chaque décision.
5. **Validation**, dans une seule transaction :
   - `creer_notice` (type, titre, sous-titre, auteurs = étudiant puis co-auteurs, sujets = mots-clés, année de soutenance, résumé, langue, éditeur « Université Dan Dicko Dankoulodo de Maradi ») ;
   - puis, sauf `SIGNALEMENT`, `ajouter_ressource` avec le PDF du dépôt :
     - visibilité = la diffusion choisie ;
     - mode selon la licence ;
     - `embargo_jusqua` = jour de validation + durée.
   - L'agent peut corriger les métadonnées avant de valider. Il ne peut **pas élargir la diffusion** choisie par l'étudiant.
6. **Embargo** : nouveau champ `RessourceNumerique.embargo_jusqua` (date, nullable). `peut_lire` refuse avant cette date à tout autre que le personnel de la BU, et `raison_refus` répond « Sous embargo jusqu'au JJ/MM/AAAA. ». La notice reste visible.
7. **OAI-PMH 2.0** sur `/oai/` (GET et POST) :
   - verbes `Identify`, `ListMetadataFormats`, `ListSets`, `ListIdentifiers`, `ListRecords`, `GetRecord` ;
   - format `oai_dc` seul ; sets `memoires` et `theses` ;
   - granularité `YYYY-MM-DD` ; 100 enregistrements par page ;
   - `resumptionToken` = curseur signé (`TimestampSigner`, 24 h) ;
   - `deletedRecord` `no` : aucun service ne supprime une notice (l'admin du catalogue est en lecture seule) ;
   - identifiants `oai:<OAI_DOMAINE>:depot/<pk>`.
   - Les enregistrements sont les dépôts `VALIDE`. Les métadonnées sont publiques même sous embargo ou en `SIGNALEMENT` ; seul le texte est protégé, et `dc:rights` le dit (`info:eu-repo/semantics/openAccess`, `restrictedAccess`, `embargoedAccess`, `closedAccess`).
8. **Doublons** : `GET /api/v1/doublons/?q=<sujet>` réservé aux services (en-tête `X-Cle-Service`, empreintes SHA-256 dans `SERVICES_CLES`, comparaison à temps constant ; 401 sinon). Recherche parmi :
   - les notices `MEMOIRE` et `THESE` du catalogue, papier compris ;
   - les dépôts `SOUMIS` et `A_CORRIGER`, signalés « en cours », **sans nom d'auteur**.

   Score de Dice sur les mots normalisés, mots vides retirés ; 10 résultats au plus, score ≥ 0,3.

## Review Focus

1. **Diffusion élargie à la validation**. Un agent qui passe un dépôt `COMMUNAUTE` en `PUBLIC`, ou un dépôt `SIGNALEMENT` vers une ressource en ligne, doit être refusé avec `diffusion_elargie`. Test : `test_validation_ne_peut_pas_elargir_la_diffusion` (Task 2).
2. **PDF du dépôt lu par un autre étudiant**, par l'adresse du fichier du dépôt avant validation : même 404 que pour un dépôt absent. Le personnel de la BU le lit. Test : `test_fichier_du_depot_reserve_au_deposant_et_a_la_bu` (Task 1).
3. **Embargo** : un anonyme ou un membre ne lit pas le texte avant la date. Le personnel le lit. Le jour même de la fin, le texte est lisible. Test : `test_embargo_bloque_puis_libere` (Task 2).
4. **Arguments OAI-PMH hostiles** (verbe inconnu, argument répété ou en trop, `from` mal formé ou postérieur à `until`, jeton falsifié ou expiré, `metadataPrefix=marc`) : un XML d'erreur OAI valide, en statut HTTP 200, jamais une 500. Test : `test_erreurs_oai` (Task 3).
5. **Double clic sur « Valider »**, ou deux agents qui valident en même temps : une seule notice est créée. Le dépôt est verrouillé (`select_for_update`) et son statut relu sous verrou. Test : `test_validation_idempotente` (Task 2).

---

### Task 1: Dépôt par l'étudiant

**Files:**
- Create : `apps/depots/{__init__,apps,models,services,forms,views,urls,admin}.py`, `apps/depots/tests/{__init__,fabriques,test_depot}.py`, `templates/depots/{mes_depots,formulaire,depot}.html`.
- Modify : `settings/base.py` (INSTALLED_APPS, `CONSENTEMENT_VERSION`), `bibliotheque_uddm/urls.py` (`/depots/`), `templates/base.html` (lien « Déposer mon mémoire » pour un étudiant), `apps/circulation/conservation.py` (actions).

**Interfaces — Produces:**
- Choix :
  - `TypeDepot(MEMOIRE, THESE)`, valeurs égales à celles de `TypeDocument` ;
  - `Diffusion(PUBLIC, COMMUNAUTE, SIGNALEMENT)` ;
  - `Licence(TOUS_DROITS, CC_BY, CC_BY_SA, CC_BY_NC, CC_BY_NC_ND)` ;
  - `StatutDepot(SOUMIS, A_CORRIGER, VALIDE, REFUSE, RETIRE)`, avec `MODIFIABLES = (SOUMIS, A_CORRIGER)` ;
  - `EMBARGOS_MOIS = (0, 6, 12, 24, 60)`.
- `Depot` :
  - auteur : `deposant` FK Lecteur, PROTECT ;
  - travail : `type_document`, `titre`, `sous_titre`, `resume`, `mots_cles` JSON, `langue`, `date_soutenance`, `directeur`, `co_auteurs` JSON ;
  - copié du lecteur : `entite_code`, `entite_libelle`, `section_libelle`, `cycle` ;
  - fichier : `fichier` (stockage protégé), `taille` ;
  - choix et consentement : `diffusion`, `licence`, `embargo_mois`, `motif_embargo`, `consentement_version`, `consenti_le` ;
  - suivi : `statut`, `motif_decision`, `cree_le`, `modifie_le` (auto_now), `traite_par` FK nullable, `notice` FK nullable (SET_NULL).
- `services.deposer(lecteur, donnees: dict, fichier, *, attestations: bool) -> Depot` :
  - refus `depot_reserve_aux_etudiants`, `consentement_requis`, `motif_embargo_requis`, `embargo_inconnu`, `date_soutenance_invalide`, `resume_trop_court`, `mots_cles_invalides`, `champ_trop_long` ;
  - type de fichier refusé → codes de `valider_fichier`, plus `pdf_requis` pour un EPUB.
- `services.modifier_depot(depot, donnees, fichier=None, *, par) -> Depot` : seulement par le déposant et si le statut est dans `MODIFIABLES`, sinon `depot_non_modifiable`. Un dépôt `A_CORRIGER` repasse en `SOUMIS`.
- `services.retirer_depot(depot, *, par) -> Depot` : par le déposant, si le statut est dans `MODIFIABLES`.
- `selectors.peut_voir_depot(lecteur, depot) -> bool` : le déposant ou le personnel de la BU.
- Vues :
  - `depots:mes_depots` (`/depots/`), `depots:nouveau`, `depots:depot` (`/depots/<pk>/`, 404 si `peut_voir_depot` est faux) ;
  - `depots:fichier` (`/depots/<pk>/fichier`) : 404 si `peut_voir_depot` est faux, sinon `FileResponse` du PDF `inline` passée par `catalogue.views_lecture._proteger` (`nosniff`, `no-store`).
- Journal : `depot_soumis`, `depot_modifie`, `depot_retire` → `ACTIONS_NON_NOMINATIVES`. L'auteur d'un mémoire est une information publique ; le `details` ne porte que le titre.

- [ ] **Step 1: Tests** (`apps/depots/tests/test_depot.py`) :
  - `test_etudiant_depose_un_memoire` : statut `SOUMIS`, champs copiés du lecteur, `consentement_version == "2026-12"`, diffusion par défaut `COMMUNAUTE` ;
  - `test_etudiant_non_inscrit_peut_deposer` ;
  - `test_personnel_ne_depose_pas` → `depot_reserve_aux_etudiants` ;
  - `test_consentement_obligatoire` ;
  - `test_embargo_sans_motif_refuse` ;
  - `test_seul_un_pdf_est_accepte` : EPUB → `pdf_requis`, texte → `type_non_accepte` ;
  - `test_controles_des_champs` : `subTest` sur la date future, le résumé de 49 caractères, 0 et 11 mots-clés, un titre de 301 caractères ;
  - `test_correction_repasse_en_soumis` ;
  - `test_depot_valide_non_modifiable` ;
  - `test_retrait_par_l_etudiant` ;
  - `test_fichier_du_depot_reserve_au_deposant_et_a_la_bu` : un autre étudiant obtient la même 404 qu'avec un pk absent ;
  - `test_formulaire_web_de_bout_en_bout` : POST multipart, redirection vers `/depots/<pk>/`, message de confirmation.
- [ ] **Step 2–4** : RED, implémentation, GREEN. Tout le dépôt passe par `services.deposer` ; la vue ne fait que le formulaire.
- [ ] **Step 5: Commit** — `feat(depots): dépôt des mémoires et thèses par l'étudiant, consentement et licence`

### Task 2: Validation par la BU et embargo

**Files:**
- Create : `apps/depots/tests/test_validation.py`, `templates/depots/gestion_liste.html`, `templates/depots/gestion_depot.html`, `templates/depots/emails/{a_corriger,valide,refuse}.txt`.
- Modify :
  - `apps/depots/services.py`, `views.py`, `urls.py` (`/gestion/depots/`) ;
  - `apps/catalogue/models.py` (`RessourceNumerique.embargo_jusqua`) + migration ;
  - `apps/catalogue/selectors.py` (`peut_lire`, `raison_refus`) ;
  - `apps/circulation/notifications.py` (`envoyer(..., dossier="circulation")`) ;
  - `templates/gestion/accueil.html` (lien « Dépôts à traiter (N) ») ;
  - `apps/circulation/conservation.py` ;
  - `docs/api-v1.md` (`raison` d'embargo).

**Interfaces — Consumes:** Task 1 (`Depot`, statuts, `peut_voir_depot`).

**Produces:**
- `services.demander_correction(depot, motif: str, *, par) -> Depot` et `services.refuser(depot, motif: str, *, par) -> Depot` :
  - `bibliothecaire` ou `admin_bu` (`exiger_droit` du catalogue) ;
  - motif obligatoire (`motif_requis`) ;
  - statut dans `MODIFIABLES`, sinon `depot_deja_traite`.
- `services.valider(depot, *, par, corrections: dict | None = None) -> Notice` :
  - verrouille le dépôt et relit son statut ; s'il n'est plus `SOUMIS` → `depot_deja_traite` ;
  - `corrections` peut changer titre, sous-titre, résumé, mots-clés, `cote` et `diffusion`, mais pas vers une diffusion plus large (ordre `SIGNALEMENT` < `COMMUNAUTE` < `PUBLIC`, sinon `diffusion_elargie`) ;
  - pose `notice`, `traite_par`, `statut=VALIDE`.
- `notifications.envoyer(lecteur, modele, contexte, *, dossier="circulation")`. Les dépôts passent `dossier="depots"`.
- `peut_lire` : avant `embargo_jusqua` (date strictement postérieure au jour), refus à tout autre que le personnel de la BU. `raison_refus` → `"Sous embargo jusqu'au JJ/MM/AAAA."`.
- Journal : `depot_a_corriger`, `depot_valide`, `depot_refuse` → `ACTIONS_NON_NOMINATIVES`.
- Conservation : un dépôt `REFUSE` ou `RETIRE` depuis plus de `DONNEES_HISTORIQUE_MOIS` est supprimé avec son fichier (`fichier.delete(save=False)`), et compté dans le bilan sous la clé `depots`. Un dépôt validé est gardé : son PDF est celui de la ressource.

- [ ] **Step 1: Tests** (`test_validation.py`) :
  - `test_valider_cree_notice_et_ressource` :
    - notice : type, auteurs `[étudiant, co-auteurs…]`, sujets = mots-clés, `annee` = année de soutenance, éditeur UDDM, `texte_recherche` contient un mot-clé normalisé ;
    - ressource : visibilité `COMMUNAUTE`, mode `LECTURE_SEULE` ;
    - le dépôt est `VALIDE` et e-mail « valide » envoyé (`captureOnCommitCallbacks(execute=True)`) ;
  - `test_licence_cc_rend_telechargeable` ;
  - `test_signalement_sans_ressource` ;
  - `test_validation_ne_peut_pas_elargir_la_diffusion` ; restreindre (`PUBLIC` → `COMMUNAUTE`) est accepté ;
  - `test_embargo_bloque_puis_libere` : 12 mois ; avant la date → anonyme et membre refusés avec la raison d'embargo, bibliothécaire admis ; à la date → lisible ;
  - `test_corriger_et_refuser_exigent_un_motif` ;
  - `test_validation_idempotente` : deux `valider` successifs → une notice, le second lève `depot_deja_traite` ;
  - `test_ecran_gestion_reserve_au_personnel` : un étudiant reçoit 403 ; la liste montre les dépôts `SOUMIS` ;
  - `test_etudiant_voit_le_motif_de_correction` ;
  - `test_depots_refuses_purges_apres_12_mois` : la ligne et le fichier disparaissent, un dépôt validé reste ;
  - `test_api_notice_raison_embargo` : `ressources[0].raison` vaut le texte d'embargo.
- [ ] **Step 2–4** ; **Step 5: Commit** — `feat(depots): validation par la BU, entrée au catalogue et embargo`

### Task 3: Dublin Core et OAI-PMH

**Files:**
- Create : `apps/depots/dublin_core.py`, `apps/depots/oai.py`, `apps/depots/tests/test_oai.py`.
- Modify : `bibliotheque_uddm/urls.py` (`/oai/`), `settings/base.py` (`OAI_DOMAINE`, défaut `"bibliotheque.uddm.edu.ne"` ; `OAI_EMAIL_ADMIN`), `README.md` (adresse à déclarer auprès des moissonneurs).

**Interfaces — Consumes:** Task 2 (`Depot.statut == VALIDE`, `Depot.notice`, `embargo_jusqua`).

**Produces:**
- `dublin_core.elements(depot, *, base_url: str) -> list[tuple[str, str]]`, dans l'ordre, couples `(élément, valeur)` :
  - `title` (titre, avec le sous-titre après « : ») ;
  - `creator` (étudiant puis co-auteurs) ;
  - `contributor` (directeur, suffixé « (directeur) ») ;
  - `subject` (un par mot-clé) ;
  - `description` (résumé) ;
  - `publisher` (« Université Dan Dicko Dankoulodo de Maradi ») ;
  - `date` (`AAAA-MM-JJ` de soutenance) ;
  - `type` (`info:eu-repo/semantics/masterThesis` ou `doctoralThesis`, puis `Text`) ;
  - `format` (`application/pdf`, absent en `SIGNALEMENT`) ;
  - `identifier` (URL absolue de la notice) ;
  - `language` (code ISO 639-3 : `fra`, `eng`, `ara`, `hau`, sinon le libellé) ;
  - `rights` (le libellé de la licence, plus l'URI d'accès de la décision 7).
- `oai.point_d_acces(request)` : vue unique, réponses `text/xml; charset=utf-8`, statut 200 même en erreur OAI. `responseDate` est en UTC, `Z`.
- `base_url` = `request.build_absolute_uri("/")`.

- [ ] **Step 1: Tests** (`test_oai.py`) ; le XML est analysé par `ElementTree` avec les espaces de noms OAI et DC :
  - `test_identify` : `repositoryName`, `protocolVersion` `2.0`, `deletedRecord` `no`, `granularity` `YYYY-MM-DD`, `earliestDatestamp` ;
  - `test_list_metadata_formats_et_sets` ;
  - `test_get_record_dublin_core` : chaque élément de `dublin_core.elements` présent, `rights` `embargoedAccess` sous embargo ;
  - `test_list_records_pagination` : 105 dépôts validés → 100 enregistrements + `resumptionToken` avec `completeListSize="105"`, puis 5 et un jeton vide ;
  - `test_filtre_from_until_et_set` ;
  - `test_seuls_les_depots_valides` : un dépôt `SOUMIS` est absent, `GetRecord` répond `idDoesNotExist` ;
  - `test_erreurs_oai` : `subTest` sur `badVerb` (verbe absent ou inconnu), `badArgument` (argument en trop, répété, `from=2026-13-01`, `from` > `until`, granularités différentes), `cannotDisseminateFormat`, `badResumptionToken` (jeton modifié, expiré), `noRecordsMatch` ; toutes les réponses sont en 200 et analysables ;
  - `test_post_accepte`.
- [ ] **Step 2–4** ; **Step 5: Commit** — `feat(depots): moissonnage OAI-PMH en Dublin Core`

Datestamp d'un enregistrement : `Depot.modifie_le` (le jour de la validation). Si un jour un service supprime des notices, il faudra passer à `deletedRecord persistent`.

### Task 4: Recherche de doublons pour SysUDDM

**Files:**
- Create : `apps/depots/doublons.py`, `apps/api/views_services.py`, `apps/depots/tests/test_doublons.py`, `apps/depots/management/commands/cle_service.py`.
- Modify : `apps/api/urls.py` (`doublons/`), `settings/base.py` (`SERVICES_CLES`, dict nom → empreinte SHA-256, lu de `SERVICES_CLES` au format `nom:empreinte,…`), `docs/api-v1.md` (section « Services »), `CLAUDE.md`.

**Interfaces — Consumes:** Task 1 (`Depot`, statuts), catalogue (`Notice`, `normaliser`).

**Produces:**
- `doublons.chercher(texte: str, *, limite: int = 10, seuil: float = 0.3) -> list[dict]`. Chaque élément :
  - `{"titre", "annee", "type_document", "entite", "statut": "CATALOGUE" | "EN_COURS", "auteurs": [...], "score": float à 2 décimales, "url": str | None}` ;
  - `auteurs` et `url` sont vides ou `None` pour `EN_COURS` ;
  - tri par score décroissant ;
  - texte vide ou sans mot significatif → `[]`.
- Candidats :
  - notices `MEMOIRE` et `THESE` dont `texte_recherche` contient au moins un des mots, 500 au plus ;
  - dépôts `SOUMIS` et `A_CORRIGER` filtrés sur le titre ou les mots-clés normalisés en Python.
- Comparaison : on prend l'ensemble des mots du titre, du sous-titre et des sujets ou mots-clés, normalisés par `normaliser`. On retire les mots de moins de 3 lettres et `MOTS_VIDES` (articles, prépositions et liaisons françaises usuels, plus « etude », « cas », « analyse », « contribution »). Score : `2·|A∩B| / (|A|+|B|)`.
- Route `GET /api/v1/doublons/?q=…` :
  - authentification par l'en-tête `X-Cle-Service`, comparée par `hmac.compare_digest` à l'empreinte ; aucun JWT ;
  - 401 `{"detail": "Clé de service invalide.", "code": "cle_invalide"}` ;
  - réponse `{"resultats": [...]}` ; `q` de plus de 500 caractères → 400 `requete_trop_longue`.
- Commande `cle_service --nom sysuddm` : tire une clé de 32 octets aléatoires (urlsafe), affiche la clé **une fois** et la ligne `SERVICES_CLES` à copier dans `.env`.

- [ ] **Step 1: Tests** (`test_doublons.py`) :
  - `test_sujet_proche_trouve` : la thèse « Gestion de l'eau d'irrigation dans la vallée de la Maggia » et la requête « irrigation vallée Maggia gestion eau » donnent un score ≥ 0,6 ;
  - `test_accents_et_mots_vides_ignores` ;
  - `test_livres_exclus` ;
  - `test_depot_en_cours_sans_auteur` ;
  - `test_seuil_et_limite` ;
  - `test_requete_vide` ;
  - `test_api_cle_requise` : sans clé, clé fausse, ou JWT de lecteur → 401 ; bonne clé → 200 ;
  - `test_commande_cle_service` : l'empreinte affichée est celle de la clé affichée ;
  - `test_documentation_couvre_les_routes`, déjà existant, doit passer avec `/api/v1/doublons/`.
- [ ] **Step 2–4** ; **Step 5: Commit** — `feat(api): recherche de sujets déjà traités pour SysUDDM`

---

## Hors de ce plan

- Le module `sujets` de SysUDDM, qui appellera `/api/v1/doublons/`.
- Les balises `citation_*` pour Google Scholar.
- Un identifiant pérenne (Handle ou DOI).
- Le dépôt depuis l'app mobile.
- Le contrôle anti-plagiat.
- L'archivage pérenne (PDF/A).
- Le moissonnage vers une archive nationale ou HAL (l'OAI-PMH le permet, mais l'inscription est une démarche administrative).
