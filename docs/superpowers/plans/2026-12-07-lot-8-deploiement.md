# Lot 8 — Déploiement o2switch Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rendre la bibliothèque déployable sur l'hébergement mutualisé o2switch : adresses absolues sûres derrière le
proxy, couvertures servies, réglages de production durcis, déclaration des clients OIDC outillée, archive, sauvegardes,
guide ; puis publier le dépôt sur GitHub pour que les deux apps dépendent du paquet par git.

**Architecture:** Même cible que SysUDDM (`../SysUDDM/docs/deploiement-o2switch.md`) : Passenger (`passenger_wsgi.py`),
MariaDB par PyMySQL, TLS terminé par LiteSpeed et redirection HTTPS en `.htaccess`, crons cPanel, WhiteNoise pour
`/static/`. Le lot produit le code, les scripts et la procédure ; **l'installation sur le serveur, l'exécution des
commandes chez l'eScolarité et l'ENT restent des gestes humains** (aucun accès serveur depuis ce poste).

**Tech Stack:** Django 5.2, PyMySQL 1.2, WhiteNoise, bash, Flutter (dépendance git).

**Spec:** `docs/superpowers/specs/2026-12-06-bibliotheque-design.md` (lot 8 : « Déploiement o2switch et déclaration des
clients chez l'eScolarité (`client_oidc.php creer bibliotheque`) et l'ENT (`manage.py client_sso creer`) — dépend du
déploiement du lot 18 »).

## Global Constraints

- Tout texte, message, docstring, commit en **français** avec accents ; `{# #}` sur une ligne ; jamais `|safe`.
- Base de production **MariaDB ≥ 10.5** (Django 5.2), pilote PyMySQL 1.2.0 ; Python 3.12 dans *Setup Python App*.
- `DJANGO_ENV=prod` posé **à la fois** par `passenger_wsgi.py` (`setdefault`) **et** dans `backend/.env` (crons, SSH).
- `PROTEGE_ROOT` (documents) et `MEDIA_ROOT` (couvertures) **hors du code déployé** : la mise à jour se fait par
  renommage du dossier du code, tout ce qui est dedans est remplacé.
- Sessions : 4 h, expirées à la fermeture du navigateur — ne pas allonger.
- Aucun secret dans l'archive ni dans le dépôt poussé (`.env`, `*.sqlite3`, `fichiers_proteges/`, `media/`,
  `demo_fichiers/`).
- Dépôt distant : `git@github.com:Abdoulazizi-Abdoulkader/bibliotheque.git` (poussée autorisée par l'utilisateur pour ce
  dépôt seulement ; les branches `lot-7b-bibliotheque` de `Apps/mobile` et `SysUDDM` ne sont **pas** poussées).
- Adresse de la bibliothèque : `SITE_URL` (ex. `https://bibliotheque.uddm.edu.ne`, https obligatoire en production).

## Review Focus

1. **Proxy qui ne transmet pas le schéma** (`X-Forwarded-Proto` absent) : l'adresse de retour OIDC partirait en `http://`
   et ne correspondrait plus à celle déclarée ; les POST seraient refusés (CSRF 403). Attendu : adresses absolues tirées
   de `SITE_URL`, `CSRF_TRUSTED_ORIGINS` posé. → Task 1, Task 3.
2. **Mise à jour par renommage** : un `PROTEGE_ROOT` ou un `MEDIA_ROOT` laissé dans `backend/` disparaît avec l'ancien
   code. Attendu : la production refuse de démarrer. → Task 3.
3. **Secret qui part** dans l'archive ou dans l'historique poussé. Attendu : l'archive est sur liste blanche et vérifiée ;
   l'historique est balayé avant la poussée. → Task 6, Task 8.
4. **Chemin forgé** vers `/media/` (`../`, autre dossier que `couvertures/`). Attendu : 404. → Task 2.
5. **Cron lancé sans `DJANGO_ENV`** : retomberait sur `dev` (`DEBUG=True`, SQLite). Attendu : `.env.prod.example` porte
   `DJANGO_ENV=prod`, et chaque variable lue en production y figure. → Task 3.

---

### Task 1: Adresses absolues sous `SITE_URL`

**Files:**
- Create: `backend/apps/common/adresses.py`, `backend/apps/common/tests_adresses.py`
- Modify: `backend/bibliotheque_uddm/settings/base.py` (réglage `SITE_URL = config("SITE_URL", default="").rstrip("/")`),
  `backend/apps/comptes/views.py:56,135`, `backend/apps/depots/oai.py:105,113,247`,
  `backend/apps/api/views_catalogue.py:89`, `backend/apps/api/views_services.py:41`, `backend/apps/api/serializers.py:32`

**Interfaces:**
- Produces: `absolue(request: HttpRequest | None, chemin: str) -> str` — `SITE_URL + chemin` si `SITE_URL` est posé
  (le schéma et l'hôte de la requête sont ignorés), sinon `request.build_absolute_uri(chemin)` ; `request=None` sans
  `SITE_URL` → `ImproperlyConfigured("SITE_URL n'est pas réglé.")`.

- [ ] **Step 1: tests** (`tests_adresses.py`, `RequestFactory` en `http://testserver`) :
  - `test_site_url_impose_schema_et_hote` : `@override_settings(SITE_URL="https://bu.test")` →
    `absolue(req, "/comptes/oidc/escolarite/retour/") == "https://bu.test/comptes/oidc/escolarite/retour/"`.
  - `test_sans_site_url_la_requete` : `SITE_URL=""` → `"http://testserver/x/"`.
  - `test_sans_requete_ni_site_url` : lève `ImproperlyConfigured`.
  - `test_retour_oidc_annonce_au_fournisseur` : `SITE_URL="https://bu.test"`, client en http, `oidc.rediriger_vers`
    patché ; GET `comptes:oidc_debut` (escolarite) → 3e argument `== "https://bu.test/comptes/oidc/escolarite/retour/"`.
  - `test_fin_de_session_revient_en_https` : déconnexion d'un lecteur eScolarité → `url_fin_de_session` reçoit
    `"https://bu.test/"`.
  - `test_adresse_signee_et_oai_en_https` : `ressources/<pk>/acces/` → `url` commence par `https://bu.test/api/v1/fichiers/` ;
    `/oai/?verb=Identify` → `<baseURL>https://bu.test/oai/</baseURL>`.
- [ ] **Step 2:** `python manage.py test apps.common.tests_adresses` → ÉCHEC (module absent).
- [ ] **Step 3:** écrire `absolue`, remplacer les 8 appels à `build_absolute_uri` (y compris `couverture` du sérialiseur).
- [ ] **Step 4:** le même test → OK ; `python manage.py test` → OK (578 + nouveaux).
- [ ] **Step 5: Commit** `Lot 8 : adresses absolues tirées de SITE_URL (retour OIDC, API, OAI)`.

### Task 2: Couvertures servies

**Files:**
- Modify: `backend/apps/common/views.py` (vue `couverture`), `backend/apps/common/urls.py`
  (`path("media/couvertures/<str:nom>", views.couverture, name="couverture")`), `backend/apps/common/tests_accessibilite.py`
  (`HORS_PARCOURS["couverture"] = "image, pas une page"`)
- Test: `backend/apps/common/tests_couvertures.py`

**Interfaces:**
- Produces: GET `/media/couvertures/<nom>` → `FileResponse` du fichier `MEDIA_ROOT/couvertures/<nom>`, type deviné par
  `mimetypes` limité à `image/jpeg|png|gif|webp` (sinon 404), `Cache-Control: public, max-age=86400`. Anonymes admis
  (le catalogue est public). `nom` contenant `/`, `\` ou commençant par `.` → 404 ; fichier absent → 404.
  Seules les couvertures : aucun autre dossier de `MEDIA_ROOT` n'est servi. `MEDIA_URL` reste `media/`.

- [ ] **Step 1: tests** (`MEDIA_ROOT` = dossier temporaire par `override_settings`) :
  - `test_couverture_televersee_affichee` : notice créée par `creer_notice` avec une image PNG de 1×1 (Pillow) →
    GET de `notice.couverture.url` → 200, `Content-Type: image/png`, en anonyme ; la page publique de la notice contient
    cette adresse.
  - `test_chemins_forges_refuses` : `/media/couvertures/..%2Fsecret`, `/media/couvertures/.htaccess`,
    `/media/autre/x.png`, `/media/couvertures/absent.png` → 404 chacun.
  - `test_fichier_non_image_refuse` : `couvertures/x.txt` présent → 404.
- [ ] **Step 2:** `python manage.py test apps.common.tests_couvertures` → ÉCHEC (404 sur la couverture valide).
- [ ] **Step 3:** vue et route.
- [ ] **Step 4:** test → OK ; `python manage.py test apps.common` → OK (dont `test_pages_couvertes`).
- [ ] **Step 5: Commit** `Lot 8 : couvertures servies par l'application (jusqu'ici jamais servies)`.

### Task 3: Réglages de production o2switch et point d'entrée Passenger

**Files:**
- Modify: `backend/bibliotheque_uddm/settings/prod.py`
- Create: `backend/passenger_wsgi.py`, `backend/.env.prod.example`, `backend/apps/common/tests_production.py`

**Interfaces:**
- Produces (prod.py) :
  - `SITE_URL` obligatoire, en `https://` (sinon `ImproperlyConfigured`) ; `CSRF_TRUSTED_ORIGINS = [SITE_URL]`.
  - `MEDIA_ROOT = config("MEDIA_ROOT")` obligatoire ; `PROTEGE_ROOT` et `MEDIA_ROOT` résolus **hors de `BASE_DIR`**,
    sinon `ImproperlyConfigured("… doit être hors du code déployé …")`.
  - `SECURE_SSL_REDIRECT = config("SECURE_SSL_REDIRECT", default=False, cast=bool)` (redirection par `.htaccess`, comme
    SysUDDM) ; le reste du durcissement inchangé.
  - `LOGGING` : console à `WARNING` ; si `LOG_DIR` (défaut `~/logs`) existe et est accessible en écriture,
    `RotatingFileHandler` `bibliotheque.log`, 10 Mo × 5, `utf-8`.
  - `passenger_wsgi.py` : `os.environ.setdefault("DJANGO_ENV", "prod")`, `setdefault("DJANGO_SETTINGS_MODULE",
    "bibliotheque_uddm.settings")`, puis `application` de `bibliotheque_uddm.wsgi`.
  - `.env.prod.example` : `DJANGO_ENV=prod`, puis **chaque** variable lue par `config("…")` dans `settings/`, valeurs
    vides ou d'exemple, sans secret ; commentaires en français.

- [ ] **Step 1: tests** (`tests_production.py`, chaque cas dans un **sous-processus** `python -c` avec un environnement
  construit de zéro — les réglages ne se rechargent pas dans le processus de test ; `PROTEGE_ROOT`/`MEDIA_ROOT`/`LOG_DIR`
  dans un dossier temporaire hors `backend/`) :
  - `test_production_valide_passe_check_deploy` : `DJANGO_ENV=prod`, `SECRET_KEY` de 50 caractères, `ALLOWED_HOSTS`,
    `SITE_URL=https://bu.test` → `manage.py check --deploy --fail-level WARNING` sort en 0.
  - `test_sans_site_url_refuse`, `test_site_url_http_refuse` : sortie non nulle, message cité.
  - `test_documents_dans_le_code_refuses` : `PROTEGE_ROOT=<backend>/fichiers_proteges` → non nul, « hors du code ».
  - `test_couvertures_dans_le_code_refusees` : même chose pour `MEDIA_ROOT`.
  - `test_csrf_et_redirection` : réglages imprimés → `CSRF_TRUSTED_ORIGINS == ['https://bu.test']`,
    `SECURE_SSL_REDIRECT is False`.
  - `test_passenger_charge_la_production` : `import passenger_wsgi` sans `DJANGO_ENV` → `settings.DEBUG is False` et
    `callable(passenger_wsgi.application)`.
  - `test_modele_env_couvre_les_reglages` : chaque nom `config("X"` trouvé par regex dans `settings/*.py` figure en
    `X=` dans `.env.prod.example`, et la première ligne active est `DJANGO_ENV=prod`.
- [ ] **Step 2:** `python manage.py test apps.common.tests_production` → ÉCHECS attendus.
- [ ] **Step 3:** prod.py, `passenger_wsgi.py`, `.env.prod.example`.
- [ ] **Step 4:** test → OK ; `python manage.py test` → OK.
- [ ] **Step 5: Commit** `Lot 8 : réglages de production o2switch, point d'entrée Passenger, modèle .env`.

### Task 4: Déclaration des clients OIDC (`clients_oidc`)

**Files:**
- Create: `backend/apps/comptes/management/commands/clients_oidc.py`, `backend/apps/comptes/tests/test_clients_oidc.py`

**Interfaces:**
- Consumes: `adresses.absolue(None, chemin)` (Task 1).
- Produces: `manage.py clients_oidc` imprime, à partir de `SITE_URL` et des routes réelles :
  - **eScolarité** (serveur de l'eScolarité, racine du site) :
    `php outils/client_oidc.php creer bibliotheque "Bibliothèque numérique" --retour=<SITE_URL>/comptes/oidc/escolarite/retour/ --deconnexion=<SITE_URL>/`
  - **ENT** (serveur SysUDDM, `backend/`, dans le virtualenv) :
    `python manage.py client_sso creer bibliotheque "Bibliothèque numérique" --redirect=<SITE_URL>/comptes/oidc/ent/retour/ --deconnexion=<SITE_URL>/`
  - les lignes `.env` à compléter avec les secrets affichés une seule fois par ces commandes
    (`ESCOLARITE_OIDC_CLIENT_ID=bibliotheque`, `ESCOLARITE_OIDC_CLIENT_SECRET=`, `ENT_OIDC_CLIENT_ID=bibliotheque`,
    `ENT_OIDC_CLIENT_SECRET=`) et le rappel « Activer “Connexion des étudiants aux services” (eScolarité, Paramètres →
    Sécurité) ».
  - `SITE_URL` vide ou en `http://` → `CommandError`.

- [ ] **Step 1: tests** (`call_command` avec `StringIO`) :
  - `test_commandes_exactes` : `SITE_URL="https://bu.test"` → les deux commandes ci-dessus figurent mot pour mot.
  - `test_meme_adresse_que_la_connexion` : l'adresse `--retour=` imprimée pour l'eScolarité est **égale** à celle que
    `oidc_debut` passe à `oidc.rediriger_vers` (patché) dans les mêmes réglages ; idem pour l'ENT.
  - `test_site_url_absent_ou_http` : `CommandError` dans les deux cas.
- [ ] **Step 2:** `python manage.py test apps.comptes.tests.test_clients_oidc` → ÉCHEC (commande inconnue).
- [ ] **Step 3:** commande.
- [ ] **Step 4:** test → OK.
- [ ] **Step 5: Commit** `Lot 8 : commande clients_oidc (déclaration chez l'eScolarité et l'ENT)`.

### Task 5: Contrôle après déploiement (`controle_deploiement`)

**Files:**
- Create: `backend/apps/common/management/commands/controle_deploiement.py`, `backend/apps/common/tests_controle_deploiement.py`

**Interfaces:**
- Produces: `manage.py controle_deploiement` — une ligne `  ok  <contrôle>` ou `ÉCHEC <contrôle> : <cause>` par point,
  code de sortie 1 (`CommandError`) s'il y a au moins un échec :
  1. `DJANGO_ENV` vaut `prod` et `DEBUG` est faux ;
  2. moteur de base `django.db.backends.mysql` ;
  3. aucune migration en attente (`MigrationExecutor.migration_plan`) ;
  4. `PROTEGE_ROOT` et `MEDIA_ROOT` existent et sont accessibles en écriture (fichier témoin créé puis supprimé) ;
  5. chaque fournisseur de `OIDC_FOURNISSEURS` qui a un `client_id` : son document `metadata` répond en 200 en moins de
     10 s (`requests.get`, `trust_env=False`) ;
  6. au moins un lecteur actif détient l'habilitation `admin_bu` ;
  7. `EMAIL_HOST` différent de `localhost` et `DEFAULT_FROM_EMAIL` posé.
  `--sans-reseau` saute le point 5.

- [ ] **Step 1: tests** : en réglages de test (SQLite, `DEBUG` faux, sans `admin_bu`) → sortie non nulle, `ÉCHEC` sur les
  points 1, 2, 6 et 7, `ok` sur 3 et 4 ; `requests.get` patché en 200 puis en `ConnectionError` → `ok` puis `ÉCHEC` au
  point 5 ; avec `@override_settings(DJANGO_ENV="prod", EMAIL_HOST="smtp.test", DEFAULT_FROM_EMAIL="bu@test")` et un
  `admin_bu` habilité → **une seule** ligne `ÉCHEC`, celle du moteur (SQLite en test).
- [ ] **Step 2:** test → ÉCHEC (commande inconnue).
- [ ] **Step 3:** commande.
- [ ] **Step 4:** test → OK ; `python manage.py test` → OK.
- [ ] **Step 5: Commit** `Lot 8 : commande controle_deploiement`.

### Task 6: Archive, `.htaccess`, sauvegarde et restauration

**Files:**
- Create: `deploy/o2switch/faire_archive.sh`, `deploy/o2switch/htaccess.example`, `deploy/o2switch/sauvegarde.sh`,
  `deploy/o2switch/restauration.sh`, `backend/apps/common/tests_archive.py`

**Interfaces:**
- `faire_archive.sh [dossier de sortie]` → `bibliotheque-AAAAMMJJ-HHMM.zip`, **liste blanche** : `backend/apps/`,
  `backend/bibliotheque_uddm/`, `backend/templates/`, `backend/static/`, `backend/requirements/`, `backend/manage.py`,
  `backend/passenger_wsgi.py`, `backend/requirements.txt`, `backend/.env.prod.example`, `deploy/o2switch/`,
  `docs/deploiement-o2switch.md`, `README.md`. Exclut `__pycache__/` et `*.pyc` ; les tests restent (légers, et
  `manage.py test` doit pouvoir tourner sur le serveur). **Refuse** (sortie 1, archive supprimée) si la liste
  contient `.env` (hors `.env*.example`), `*.sqlite3`, `fichiers_proteges/`, `media/`, `demo_fichiers/`, `staticfiles/`.
- `htaccess.example` : redirection HTTPS (`RewriteCond %{HTTPS} off` → 301), rappel du bloc Passenger de cPanel à ne
  pas toucher (texte repris de `../SysUDDM/deploy/o2switch/htaccess.example`).
- `sauvegarde.sh` : même structure que `../SysUDDM/deploy/o2switch/sauvegarde.sh` (lire ce script en premier et en
  reprendre le chiffrement, la rotation et la copie hors site) appliquée à : `mysqldump` de la base (identifiants lus
  dans `backend/.env` par un fichier `--defaults-extra-file` temporaire en `chmod 600`), archive de `PROTEGE_ROOT` et de
  `MEDIA_ROOT`. `restauration.sh` : l'inverse, refuse sans confirmation `--oui`.

- [ ] **Step 1: tests** (`tests_archive.py`, `subprocess`) :
  - `test_archive_sur_liste_blanche` : script lancé vers un dossier temporaire → le zip contient
    `backend/passenger_wsgi.py`, `backend/apps/catalogue/models.py`, `backend/.env.prod.example`,
    `docs/deploiement-o2switch.md`, et aucun chemin correspondant à `(^|/)\.env$`, `\.sqlite3$`, `fichiers_proteges/`,
    `(^|/)media/`, `demo_fichiers/`, `staticfiles/`, `mobile_module/`, `venv/`.
  - `test_scripts_bash_valides` : `bash -n` sur les quatre scripts → 0.
  - `test_restauration_exige_confirmation` : `restauration.sh` sans `--oui` → sortie non nulle, rien d'écrit.
- [ ] **Step 2:** test → ÉCHEC (scripts absents).
- [ ] **Step 3:** scripts.
- [ ] **Step 4:** test → OK.
- [ ] **Step 5: Commit** `Lot 8 : archive sur liste blanche, .htaccess, sauvegarde et restauration`.

### Task 7: Guide de déploiement

**Files:**
- Create: `docs/deploiement-o2switch.md`, `backend/apps/common/tests_guide_deploiement.py`
- Modify: `README.md` (la section des crons renvoie au guide), `CLAUDE.md` (section « Déploiement », 4 lignes)

**Contenu du guide**, dans cet ordre : prérequis (MariaDB ≥ 10.5 et utilisateur, sous-domaine, SSH, compte e-mail,
**lots 18 et 21 de l'eScolarité déployés**) ; fabrication de l'archive ; première installation (`~/bibliotheque`, jamais
`public_html`, *Setup Python App* Python 3.12 / *Application root* `bibliotheque/backend` / *Startup file*
`passenger_wsgi.py` / *Entry point* `application` / variable `DJANGO_ENV=prod`) ; `.env` depuis `.env.prod.example`
(`chmod 600`, dossiers `~/bibliotheque_donnees/documents` et `~/bibliotheque_donnees/couvertures` hors du code) ;
`migrate`, `collectstatic`, `amorcer_admin` ; `.htaccess` ; clients OIDC (`clients_oidc`, exécution chez l'eScolarité et
l'ENT, secrets reportés dans `.env`, interrupteur `oidc_etudiants`) ; crons ; mise à jour par renommage (sauvegarde,
extraction à côté, reprise de `.env`, bascule, `migrate`, `collectstatic`, `touch tmp/restart.txt`) ; contrôle
(`controle_deploiement`, puis parcours manuel : connexion étudiant, connexion agent, prêt au guichet, lecture d'un PDF,
anonyme refusé en 404) ; apps mobiles (eScolarité : réglage `bibliotheque_url` ; app agent :
`--dart-define=BIBLIOTHEQUE_URL=<SITE_URL>`) ; sauvegardes et restauration d'essai.

Crons (chemin du virtualenv cPanel noté `$PY`) : `expirer_reservations` 00:30, `anonymiser` 01:00, `relancer_retards`
07:00, `clearsessions` 03:00, `flushexpiredtokens` 03:15 (SimpleJWT), `sauvegarde.sh` 02:00.

- [ ] **Step 1: test** `test_commandes_du_guide_existent` : chaque `manage.py <nom>` du guide est dans
  `django.core.management.get_commands()` (exceptions admises : aucune) ; `test_variables_du_guide` : chaque
  `NOM=` cité dans le guide figure dans `.env.prod.example`.
- [ ] **Step 2:** test → ÉCHEC (guide absent).
- [ ] **Step 3:** guide, README, CLAUDE.md.
- [ ] **Step 4:** test → OK ; `python manage.py test` → OK.
- [ ] **Step 5: Commit** `Lot 8 : guide de déploiement o2switch`.

### Task 8: Suite sur MariaDB, publication du dépôt et dépendance git des apps

**Files:**
- Modify: `mobile_module/pubspec.yaml` (`version: 1.0.0`), `../Apps/mobile/pubspec.yaml`,
  `../SysUDDM/mobile_agent/pubspec.yaml`, leurs `pubspec.lock`
- Test: `../Apps/mobile/test/features/services_numeriques/bibliotheque_native_test.dart`,
  `../SysUDDM/mobile_agent/test/bibliotheque_test.dart` (un cas chacun)

**Interfaces:**
- Dépendance des deux apps :
  ```yaml
  bibliotheque_uddm:
    git:
      url: git@github.com:Abdoulazizi-Abdoulkader/bibliotheque.git
      path: mobile_module
      ref: bibliotheque_uddm-v1.0.0
  ```

- [ ] **Step 1: MariaDB** : `docker compose up -d`, suite complète par un module de réglages hors dépôt (méthode du
  CLAUDE.md). Attendu : OK. Un échec propre à MariaDB se corrige ici, test d'abord, puis commit.
- [ ] **Step 2: balayage des secrets** de tout l'historique :
  `git log -p --all | grep -nE '(SECRET_KEY|CLIENT_SECRET|PASSWORD|EMAIL_HOST_PASSWORD)=[^ <"]{8,}'` → aucune ligne hors
  `docker-compose.yml` (`racine-dev`, base de développement) ; `git ls-files | grep -E '\.env$|\.sqlite3$'` → vide.
  Toute trouvée arrête la tâche (secret à changer, pas seulement à retirer).
- [ ] **Step 3: tests des apps** (RED) : `test('le paquet vient du dépôt git, à une étiquette')` lit `pubspec.yaml` et
  attend `git:`, l'url ci-dessus, `path: mobile_module`, `ref: bibliotheque_uddm-v1.0.0`, et aucun `path: ../`.
- [ ] **Step 4: publication** : `version: 1.0.0` dans `mobile_module/pubspec.yaml` (commit), étiquette annotée
  `bibliotheque_uddm-v1.0.0`, `git remote add origin git@github.com:Abdoulazizi-Abdoulkader/bibliotheque.git`,
  `git push -u origin lots-1-2-socle-comptes main` puis `git push origin bibliotheque_uddm-v1.0.0`.
- [ ] **Step 5:** pubspec des deux apps, `flutter pub get` (réseau et clé SSH requis), tests du Step 3 → OK, suites
  complètes des deux apps → vertes ; commits sur les branches `lot-7b-bibliotheque` de chaque app (non poussées).
