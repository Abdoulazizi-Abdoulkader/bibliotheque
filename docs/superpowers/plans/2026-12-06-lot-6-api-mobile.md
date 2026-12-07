# Bibliothèque UDDM — lot 6 (API et courtier mobile) — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Une API REST `/api/v1/` (catalogue, notice, accès aux documents numériques, compte du lecteur, réserver, renouveler) et un courtier de connexion qui donne aux deux apps mobiles un jeton bibliothèque sans déclarer d'app chez l'eScolarité ni chez l'ENT.

**Architecture:** Nouvelle app `apps.api` (DRF, sérialiseurs en lecture, vues fines qui appellent les services et sélecteurs existants). Le courtier vit dans `apps.comptes` (`courtier.py`) et **réutilise le retour OIDC web existant** (`comptes:oidc_retour`) : un marqueur de session aiguille le retour vers l'app. L'app échange un code à usage unique (60 s, lié à un défi PKCE de l'app) contre un couple JWT SimpleJWT. Aucune règle métier nouvelle : `peut_lire`, `motif_refus` et les services de circulation restent les seules règles.

**Tech Stack:** Django 5.2, djangorestframework 3.18, djangorestframework-simplejwt 5.5.1 (déjà dans `requirements/base.txt`, + `rest_framework_simplejwt.token_blacklist`), `django.core.signing` pour les adresses de fichier.

**Spec:** `docs/superpowers/specs/2026-12-06-bibliotheque-design.md` (sections *Identité et comptes — Mobile*, *Espace lecteur — API DRF*). `CLAUDE.md` pour les règles des lots 1-5.

## Global Constraints

- Règles des lots 1-5 inchangées (français, `services.py`, `ServiceError`, journal qui ne lève jamais, habilitations, `peut_lire` seule règle de lecture, `motif_refus` seule règle de circulation, même 404 pour absent/retiré/refusé).
- Courtier : `/auth/mobile/<fournisseur>/?app=<hote>` ; schéma de retour pris dans la liste blanche `APPS_MOBILES`, **comparé à l'identique** ; code **60 s à usage unique** ; échange sur **`/api/v1/auth/echange/`** contre un couple JWT (SimpleJWT).
- Aucune app publique déclarée chez l'eScolarité ni chez l'ENT.
- Ressource : **adresse signée de courte durée** pour le fichier.
- Pas de nouvelle route à déclarer chez les fournisseurs : le retour reste `<site>/comptes/oidc/<fournisseur>/retour/`.

### Décisions de ce plan (à valider)

1. **PKCE entre l'app et le courtier** : l'app envoie `code_challenge` (S256) au départ et `code_verifier` à l'échange. Un schéma `uddm…://` peut être revendiqué par une autre app installée ; sans ce défi, elle intercepterait le code et obtiendrait le compte (RFC 8252 §8.1).
2. **Retour OIDC partagé** avec le web (marqueur `courtier_mobile` en session) : aucune adresse de retour supplémentaire à déclarer chez les fournisseurs. Le flux mobile **n'ouvre pas** de session web dans le navigateur du téléphone.
3. **Schémas** (réglage `APPS_MOBILES`, à confirmer au lot 7b, où chaque app les déclarera) : `etudiant` → `uddmescolarite://bibliotheque/connexion`, `agent` → `sysuddm://bibliotheque/connexion`. Fournisseur imposé par app : `etudiant` ↔ `escolarite`, `agent` ↔ `ent`.
4. **Durées des jetons** : accès **15 min**, rafraîchissement **30 jours, sans rotation** → reconnexion par le courtier tous les 30 jours au plus (sans mot de passe côté étudiant grâce au lien eScolarité du lot 18). `POST /api/v1/auth/deconnexion/` met le jeton de rafraîchissement en liste noire. Un compte désactivé est refusé dès la requête suivante.
5. **Fichiers** : `GET …/ressources/<id>/acces/` rend une adresse signée valable **5 min**, liée au lecteur ; la règle `peut_lire` est **revérifiée** au téléchargement. EPUB seulement si `TELECHARGEABLE` (aucune liseuse EPUB, comme sur le web) ; LIEN → l'adresse externe.
6. **API réservée aux lecteurs** : pas de guichet ni de gestion par l'API (le personnel travaille sur le web). Comptes `LOCAL` : pas de courtier mobile.
7. **Erreurs** : `ServiceError` → 400 `{"detail": message, "code": code}` ; objet d'un autre lecteur → 404 ; non authentifié → 401. Échec d'échange → 400 `{"code": "code_invalide"}` **identique** quelle que soit la cause (inconnu, expiré, déjà servi, vérificateur faux).
8. **Pas de limitation de débit** en v1 : code de 256 bits, 60 s, usage unique ; cache par processus sur O2switch, donc une limite serait illusoire.
9. **Contrat JSON figé** dans `docs/api-v1.md` : le paquet Flutter (lot 7) s'écrit contre ce document.

## Review Focus

1. **Code rejoué ou intercepté** (même code échangé deux fois, deux requêtes simultanées, vérificateur PKCE faux, code d'un autre fournisseur) → un seul échange réussit, les autres `code_invalide`. → `test_code_a_usage_unique`, `test_double_echange_simultane_un_seul_gagne`, `test_verificateur_faux` (Task 2).
2. **App ou schéma non déclaré** (`?app=inconnue`, `?app=etudiant` avec le fournisseur `ent`, défi absent ou mal formé) → 400 sans aucune redirection vers un schéma. → `test_app_inconnue_ou_mal_appariee_refusee` (Task 1).
3. **Adresse signée détournée** (jeton d'un autre lecteur, expiré, ressource retirée ou droit perdu depuis la signature) → 404. → `test_adresse_signee_revérifie_la_regle` (Task 3).
4. **Compte désactivé ou fermé chez le fournisseur pendant la validité d'un jeton** → 401 à la requête suivante, rafraîchissement refusé. → `test_compte_desactive_refuse` (Task 2).
5. **Données d'autrui par l'API** (renouveler le prêt d'un autre, annuler sa réservation, deviner un identifiant) → 404, rien d'écrit. → `test_objets_d_autrui_404` (Task 4).

---

## Structure des fichiers

```
backend/apps/comptes/
  courtier.py              # apps_mobiles, demarrer, emettre_code, echanger_code
  models.py                # + CodeEchange
  views_mobile.py          # /auth/mobile/<fournisseur>/ ; aiguillage dans oidc_retour
  tests/test_courtier.py
backend/apps/api/
  __init__.py apps.py urls.py
  auth.py                  # vues echange, rafraichir, deconnexion
  serializers.py           # NoticeResumeSerializer, NoticeSerializer, CompteSerializer…
  views_catalogue.py       # recherche, notice, acces ressource, fichier signé
  views_compte.py          # moi, renouveler, reserver, annuler
  erreurs.py               # gestionnaire d'exceptions DRF (ServiceError → 400)
  tests/{test_auth,test_catalogue,test_compte}.py
docs/api-v1.md
```

---

### Task 1: Courtier mobile — départ, retour, code à usage unique

**Files:** create `apps/comptes/courtier.py`, `apps/comptes/views_mobile.py`, migration `comptes/0003_code_echange` (numéro réel selon l'existant), `tests/test_courtier.py` ; modify `apps/comptes/models.py`, `apps/comptes/views.py` (`oidc_retour`), `bibliotheque_uddm/urls.py` (`auth/mobile/<str:fournisseur>/`), `settings/base.py`.

**Interfaces — Produces:**
- Réglage `APPS_MOBILES = {"etudiant": {"retour": "uddmescolarite://bibliotheque/connexion", "fournisseur": "escolarite"}, "agent": {"retour": "sysuddm://bibliotheque/connexion", "fournisseur": "ent"}}`.
- `CodeEchange(empreinte CharField(64) unique — sha256 hex du code, lecteur FK CASCADE, app CharField(20), fournisseur, defi CharField(43), cree_le, expire_le DateTime, utilise_le DateTime null)`. Le code en clair n'est jamais stocké.
- `courtier.demarrer(request, fournisseur, app, defi, methode) -> None` — vérifie : `app` dans `APPS_MOBILES`, fournisseur apparié et actif, `methode == "S256"`, `defi` = 43 caractères base64url ; sinon `ServiceError(code="demande_invalide")`. Pose en session `courtier_mobile = {"app", "defi", "fournisseur"}`.
- `courtier.emettre_code(lecteur, *, app, fournisseur, defi) -> str` — `secrets.token_urlsafe(32)`, ligne `CodeEchange` (expire dans 60 s), journal `connexion_mobile`.
- `courtier.url_de_retour(app, **params) -> str` — `APPS_MOBILES[app]["retour"] + "?" + urlencode(params)`.
- Vue `comptes:mobile_debut` (`GET /auth/mobile/<fournisseur>/?app=…&code_challenge=…&code_challenge_method=S256`) : `demarrer` puis `oidc.rediriger_vers(…, retour=comptes:oidc_retour)` ; demande invalide → **400** (page simple, aucune redirection) ; `ErreurConnexion` → retour vers l'app avec `erreur=<code>&message=<texte>`.
- `oidc_retour` : si `courtier_mobile` en session (retiré aussitôt) → `synchroniser_lecteur` puis redirection vers `url_de_retour(app, code=…)` **sans `login()`** ; erreurs (`ErreurConnexion`, `ServiceError` comme `compte_ferme`) → `url_de_retour(app, erreur=code, message=texte)`.

- [ ] **Step 1: Tests** (`test_courtier.py`, `oidc.rediriger_vers` et `oidc.terminer` patchés comme dans `test_oidc.py`) — `test_depart_redirige_vers_le_fournisseur_et_retient_l_app` ; `test_app_inconnue_ou_mal_appariee_refusee` (`app=inconnue`, `app=etudiant` sur `/auth/mobile/ent/`, défi absent, défi de 10 caractères, `code_challenge_method=plain` → 400, réponse sans en-tête `Location`) ; `test_retour_renvoie_un_code_vers_l_app` (`Location` commence par `uddmescolarite://bibliotheque/connexion?code=` ; aucune session web ouverte : `"_auth_user_id" not in client.session`) ; `test_code_stocke_en_empreinte_seulement` (le code de l'URL n'apparaît dans aucune colonne) ; `test_erreur_fournisseur_renvoyee_a_l_app` (`ErreurConnexion("…","annule")` → `erreur=annule`) ; `test_compte_ferme_renvoye_a_l_app` ; `test_retour_web_inchange` (sans marqueur, le parcours web du lot 2 ouvre la session comme avant).
- [ ] **Step 2–4:** échec, implémentation, `python manage.py test apps.comptes` → OK.
- [ ] **Step 5: Commit** — `feat(comptes): courtier de connexion pour les apps mobiles`

### Task 2: Jetons — échange, rafraîchissement, déconnexion

**Files:** create `apps/api/{__init__,apps,urls,auth,erreurs}.py`, `apps/api/tests/test_auth.py` ; modify `settings/base.py` (`INSTALLED_APPS` : `apps.api`, `rest_framework_simplejwt.token_blacklist` ; `REST_FRAMEWORK` ; `SIMPLE_JWT`), `bibliotheque_uddm/urls.py` (`api/v1/`).

**Interfaces — Consumes:** Task 1 (`CodeEchange`). **Produces:**
- `REST_FRAMEWORK = {"DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"], "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"], "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"], "EXCEPTION_HANDLER": "apps.api.erreurs.gestionnaire", "PAGE_SIZE": 20}`.
- `SIMPLE_JWT = {"ACCESS_TOKEN_LIFETIME": 15 min, "REFRESH_TOKEN_LIFETIME": 30 j, "ROTATE_REFRESH_TOKENS": False, "UPDATE_LAST_LOGIN": False}`.
- `courtier.echanger_code(code, verificateur) -> Lecteur` — sous `select_for_update` sur l'empreinte : inconnu, expiré, déjà utilisé, `base64url(sha256(verificateur)) != defi`, lecteur inactif → `ServiceError("Code de connexion invalide ou expiré.", code="code_invalide")` ; sinon pose `utilise_le`. Purge des codes de plus d'une heure à chaque appel.
- `POST /api/v1/auth/echange/` `{code, code_verifier}` → 200 `{"access", "refresh", "lecteur": {…compte réduit : nom, categorie, matricule}}`.
- `POST /api/v1/auth/rafraichir/` `{refresh}` → 200 `{"access"}` (vue SimpleJWT, refus si lecteur inactif).
- `POST /api/v1/auth/deconnexion/` `{refresh}` (authentifié) → 204, jeton en liste noire.
- `erreurs.gestionnaire(exc, context)` : `ServiceError` → 400 `{"detail", "code"}` ; le reste → gestionnaire DRF.

- [ ] **Step 1: Tests** (`test_auth.py`) — `test_echange_rend_un_couple_de_jetons` (puis `POST /api/v1/auth/deconnexion/` avec `Authorization: Bearer <access>` → 204, preuve que le jeton d'accès authentifie) ; `test_code_a_usage_unique` ; `test_code_expire` (61 s) ; `test_verificateur_faux` ; `test_double_echange_simultane_un_seul_gagne` (deux `echanger_code` successifs sur la même empreinte : le second `code_invalide`) ; `test_erreurs_identiques` (mêmes corps JSON pour inconnu, expiré, rejoué, vérificateur faux) ; `test_rafraichir` ; `test_deconnexion_invalide_le_rafraichissement` ; `test_compte_desactive_refuse` (`is_active=False` → 401 sur l'accès, refus au rafraîchissement) ; `test_sans_jeton_401`.
- [ ] **Step 2–4**, **Step 5: Commit** — `feat(api): échange du code mobile contre des jetons, rafraîchissement, déconnexion`

### Task 3: API catalogue et accès aux documents

**Files:** create `apps/api/serializers.py`, `apps/api/views_catalogue.py`, `apps/api/tests/test_catalogue.py` ; modify `apps/api/urls.py`, `apps/catalogue/views_lecture.py` (extraire `servir_fichier(ressource, *, telechargement=False) -> FileResponse` partagé, sans changer le web).

**Interfaces — Consumes:** `recherche.rechercher`, `recherche.disponibilite`, `selectors.peut_lire` / `raison_refus` / `ressources_listees`, `services.compter_consultation`, `circulation.selectors.etat_reservation`. **Produces** (toutes `AllowAny` ; le lecteur connecté est reconnu s'il envoie son jeton) :
- `GET /api/v1/catalogue/?q=&type=&site=&disponible=1&numerique=1&page=` → pagination DRF `{"count","next","previous","results":[NoticeResume]}` ; `NoticeResume = {id, titre, sous_titre, auteurs:[str], annee, type_document, type_libelle, couverture:url|null, exemplaires_disponibles:int, exemplaires:int, numerique:bool}` — comptes par annotation (pas de requête par notice).
- `GET /api/v1/notices/<id>/` → `NoticeResume` + `{editeur, isbn, langue, cote, resume, sujets:[str], disponibilite:[{site_code, site, disponibles, total}], ressources:[{id, libelle, nature, taille, mode, lisible, raison}], reservation:{reservee:bool, statut, rang, expire_le, site, peut_reserver:bool, motif}|null (null si anonyme)}`.
- `GET /api/v1/ressources/<id>/acces/` → `{"nature", "url", "expire_dans": 300|null, "telechargeable": bool}` ; `url` = adresse absolue de `api:fichier` avec jeton `TimestampSigner(salt="bibliotheque.api.fichier")` sur `{"r": id, "l": lecteur_pk|None}` ; LIEN → `ressource.url`, `expire_dans: null`. Absent, retiré, refusé, EPUB non téléchargeable → **404**. `compter_consultation`.
- `GET /api/v1/fichiers/<jeton>/` → fichier `inline` (PDF) ou `attachment` (EPUB) ; jeton invalide ou expiré (300 s), ressource retirée, `peut_lire(lecteur_du_jeton)` faux → 404.

- [ ] **Step 1: Tests** (`test_catalogue.py`) — `test_recherche_paginee_et_filtres` (q sans accents, type, disponible) ; `test_recherche_nombre_de_requetes_constant` (`assertNumQueries` identique pour 2 et 10 notices) ; `test_notice_detail_et_disponibilite` ; `test_notice_reservation_selon_le_lecteur` (anonyme → `null` ; connecté, rien en rayon → `peut_reserver: true`) ; `test_acces_pdf_public_puis_fichier` ; `test_acces_communaute_refuse_a_l_anonyme_404` ; `test_adresse_signee_revérifie_la_regle` (sous-tests : jeton modifié, expiré via `TimestampSigner` daté, ressource retirée après signature, lecteur devenu non inscrit → 404) ; `test_epub_lecture_seule_404` ; `test_lien_rend_l_adresse_externe` ; `test_web_inchange` (les tests de `test_lecture.py` passent toujours).
- [ ] **Step 2–4**, **Step 5: Commit** — `feat(api): catalogue, notice et accès signé aux documents numériques`

### Task 4: API compte, réserver, renouveler ; contrat documenté

**Files:** create `apps/api/views_compte.py`, `apps/api/tests/test_compte.py`, `docs/api-v1.md` ; modify `apps/api/urls.py`, `apps/api/serializers.py`, `CLAUDE.md` (section *API et mobile*).

**Interfaces — Consumes:** `circulation.selectors.fiche`, `circulation.services.{renouveler, reserver, annuler_reservation}`. **Produces** (authentifié) :
- `GET /api/v1/moi/` → `{nom, matricule, fournisseur, categorie, categorie_libelle, entite, section, email, motif_refus, suspendu_jusqua, max_prets, prets:[{id, notice_id, titre, code_barres, site, echeance, jours_de_retard, renouvellements, renouvelable}], reservations:[{id, notice_id, titre, statut, rang, site, expire_le}], historique:[{notice_id, titre, date_pret, date_retour, perdu}] (50)}`. Dates ISO `AAAA-MM-JJ`.
- `POST /api/v1/prets/<id>/renouveler/` → 200 prêt ; prêt d'un autre ou clos → 404.
- `POST /api/v1/notices/<id>/reserver/` → 201 réservation.
- `POST /api/v1/reservations/<id>/annuler/` → 200 ; réservation d'un autre → 404.
- `docs/api-v1.md` : chaque route, méthode, authentification, corps et réponses JSON ci-dessus, codes d'erreur (`code_invalide`, `lecteur_refuse`, `quota_atteint`, `exemplaire_disponible`, `deja_reservee`, `trop_de_reservations`, `renouvellements_epuises`, `reservation_en_attente`, `pret_en_retard`…), parcours du courtier pas à pas (PKCE, schémas, `erreur`/`message` au retour).

- [ ] **Step 1: Tests** (`test_compte.py`) — `test_moi` (prêt, réservation avec rang, retard, motif de refus) ; `test_renouveler` ; `test_reserver_et_erreurs_metier` (400 `{"code": "exemplaire_disponible"}`, `lecteur_refuse` avec le motif) ; `test_annuler` ; `test_objets_d_autrui_404` (renouveler et annuler chez un autre → 404, rien d'écrit) ; `test_documentation_couvre_les_routes` (chaque chemin de `apps/api/urls.py` figure dans `docs/api-v1.md`).
- [ ] **Step 2–4** ; **Step 5: essai manuel** — `runserver` (le courtier réel attend les fournisseurs du lot 8 ; il est couvert par les tests de la Task 1) : `curl` sur `/api/v1/catalogue/`, `/notices/<id>/`, `/ressources/<id>/acces/` puis l'adresse signée (PDF reçu), et sur `/moi/` avec un jeton obtenu par `manage.py shell` (`RefreshToken.for_user`) ; **Step 6: `CLAUDE.md`** ; **Step 7: Commit** — `feat(api): compte du lecteur, réserver, renouveler ; contrat de l'API v1`

---

## Hors de ce plan
Paquet Flutter et intégration (lots 7 et 7b) ; déclaration réelle des schémas dans les apps ; lien de connexion à usage unique côté SysUDDM (optionnel, petit lot SysUDDM) ; API du guichet et de la gestion ; notifications push ; limitation de débit.
