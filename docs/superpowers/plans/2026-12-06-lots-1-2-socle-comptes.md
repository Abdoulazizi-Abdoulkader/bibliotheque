# Bibliothèque UDDM — lots 1 (socle) et 2 (comptes + OIDC) — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un projet Django qui démarre, teste et se déploie comme SysUDDM, où un étudiant (eScolarité) ou un agent (ENT SysUDDM) se connecte par OIDC sans second mot de passe, et où les droits de bibliothécaire s'octroient localement.

**Architecture:** Projet `bibliotheque_uddm` sous `backend/`, réglages en paquet `base/dev/prod/test` choisis par `DJANGO_ENV` (patron SysUDDM). App `common` (erreur métier, journal, invariants de gabarits), app `comptes` (modèle `Lecteur`, `Habilitation`, client OIDC Authlib à deux fournisseurs). La logique vit dans `services.py`, les vues ne font qu'appeler.

**Tech Stack:** Python 3.12+, Django 5.2.17, DRF 3.18.0 (installé, servi au lot 6), python-decouple 3.8, Authlib `>=1.6,<2` + requests 2.34.2, PyMySQL 1.2.0 (MariaDB), SQLite en dev par défaut et en test.

**Spec:** `docs/superpowers/specs/2026-12-06-bibliotheque-design.md`

## Global Constraints

- Tout le texte visible (gabarits, messages, docstrings, commits) est en **français** avec accents.
- `{# … #}` sur **une seule ligne** ; multi-ligne → `{% comment %}`. Jamais `|safe` (test du Task 2).
- Un lecteur est identifié par **(`fournisseur`, `sub`)**, jamais par le matricule seul.
- Un rôle ou une fonction SysUDDM **ne confère jamais** `bibliothecaire` ni `admin_bu` : seuls les octrois locaux (`Habilitation`) comptent ; un superutilisateur n'en a pas d'office.
- PKCE S256 obligatoire ; portées demandées : `openid profile email uddm` aux deux fournisseurs.
- Étudiant non inscrit à l'année courante : se connecte, ne peut ni emprunter ni réserver (`peut_emprunter` faux).
- Le journal **ne lève jamais**.
- Fuseau `Africa/Niamey`, `LANGUAGE_CODE = "fr"`.
- Commits terminés par `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Poste partagé de la BU** : un étudiant se déconnecte puis un autre clique « Étudiant » → il ne doit pas retrouver le compte du précédent. La déconnexion termine aussi la session du fournisseur (`end_session_endpoint`). → test `test_deconnexion_renvoie_vers_la_fin_de_session_du_fournisseur` (Task 6).
2. **Fournisseur injoignable** (eScolarité ou ENT en panne, réseau lent) → page de connexion avec « Service de connexion indisponible, réessayez plus tard », jamais une 500. → `test_fournisseur_injoignable_affiche_un_message` (Task 6).
3. **Retour annulé ou rejoué** (`error=access_denied`, `state` absent ou faux, code déjà utilisé) → retour à la page de connexion avec message, aucun compte créé. → `test_retour_avec_erreur_du_fournisseur`, `test_retour_sans_etat_valide` (Task 6).
4. **Compte fermé chez le fournisseur** (`actif: false`, ou `sub` vide) → connexion refusée ; un lecteur existant est désactivé. → `test_actif_faux_refuse_et_desactive` (Task 4).
5. **Même matricule chez les deux fournisseurs** → deux lecteurs distincts, aucun ne voit l'autre. → `test_meme_sub_deux_fournisseurs_deux_lecteurs` (Task 4).

---

## Structure des fichiers

```
bibliotheque/
  .gitignore  README.md  CLAUDE.md  docker-compose.yml
  backend/
    manage.py  requirements/{base,o2switch,dev}.txt  requirements.txt  .env.example
    bibliotheque_uddm/{__init__,urls,wsgi}.py
    bibliotheque_uddm/settings/{__init__,base,dev,prod,test}.py
    apps/__init__.py
    apps/common/{apps,models,services,journal,views,urls}.py  tests_gabarits.py  tests.py
    apps/comptes/{apps,models,services,habilitations,oidc,views,urls,forms,admin}.py
    apps/comptes/management/commands/amorcer_admin.py
    apps/comptes/tests/{__init__,donnees,test_modeles,test_services,test_habilitations,test_oidc}.py
    templates/{base.html, accueil.html}
    templates/comptes/{connexion.html, connexion_locale.html, habilitations.html}
    static/css/bibliotheque.css
```

---

## LOT 1 — SOCLE

### Task 1: Projet Django, réglages par environnement, documentation de démarrage

**Files:**
- Create: `.gitignore` (venv/, `__pycache__/`, `*.sqlite3`, `backend/.env`, `media/`, `staticfiles/`), `backend/manage.py`, `backend/bibliotheque_uddm/{__init__,urls,wsgi}.py`, `backend/bibliotheque_uddm/settings/{__init__,base,dev,prod,test}.py`, `backend/requirements/{base,o2switch,dev}.txt`, `backend/requirements.txt` (`-r requirements/o2switch.txt`), `backend/.env.example`, `docker-compose.yml` (service `mariadb:11`, base `bibliotheque`, port 3307), `README.md`, `CLAUDE.md`
- Test: `backend/apps/common/tests.py`

**Interfaces:**
- Produces: `DJANGO_SETTINGS_MODULE=bibliotheque_uddm.settings` ; `settings.DB_EST_MYSQL: bool` ; URL nommée `accueil` (`/`) ; gabarit `templates/base.html` avec blocs `title`, `contenu` ; app `apps.common` installée.

- [ ] **Step 1: Créer l'environnement**

Run: `cd /home/aaaky/Bureau/UDDM/bibliotheque && python3 -m venv venv && source venv/bin/activate`
`requirements/base.txt` : Django==5.2.17, djangorestframework==3.18.0, djangorestframework-simplejwt==5.5.1, python-decouple==3.8, requests==2.34.2, Authlib>=1.6,<2, Pillow==12.3.0, openpyxl==3.1.5, reportlab==4.5.1, whitenoise==6.12.0. `o2switch.txt` : `-r base.txt` + PyMySQL==1.2.0. `dev.txt` : `-r o2switch.txt`.
Run: `pip install -r backend/requirements/dev.txt` — Expected: installation sans erreur.

- [ ] **Step 2: Écrire le test de fumée**

```python
# backend/apps/common/tests.py
class FumeeTests(TestCase):
    def test_accueil_repond(self):
        r = self.client.get(reverse("accueil"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Bibliothèque numérique")

    def test_reglages_de_test_actifs(self):
        self.assertEqual(settings.DJANGO_ENV, "test")
        self.assertEqual(settings.TIME_ZONE, "Africa/Niamey")
```

- [ ] **Step 3: Vérifier l'échec**

Run: `cd backend && python manage.py test apps.common` — Expected: échec (projet absent / `accueil` introuvable).

- [ ] **Step 4: Implémenter le projet**

- `settings/__init__.py` : lit `DJANGO_ENV` par `decouple.config` ; **si absent et que `"test"` figure dans `sys.argv`, vaut `test`** ; sinon `dev`. Importe `base` puis la surcouche ; expose `DJANGO_ENV`. Valeur inconnue → `ImproperlyConfigured`.
- `base.py` : `INSTALLED_APPS` (contrib + `rest_framework` + `apps.common`), `TEMPLATES.DIRS = [BASE_DIR / "templates"]`, `STATICFILES_DIRS`, whitenoise, `LANGUAGE_CODE="fr"`, `TIME_ZONE="Africa/Niamey"`, `USE_TZ=True`. Base : `DB_ENGINE` ∈ `sqlite` (défaut) | `mysql` ; en `mysql`, reprendre `_activer_pilote_pymysql()` et `OPTIONS={"charset": "utf8mb4", "connect_timeout": 10}` de `SysUDDM/backend/uddm_pointage/settings/base.py:239-275` (même commentaire sur la version de PyMySQL).
- `dev.py` : `DEBUG=True`, `SECRET_KEY` par défaut de dev. `prod.py` : `DEBUG=False`, `SECRET_KEY` et `ALLOWED_HOSTS` obligatoires (`decouple` sans défaut), cookies `Secure`, HSTS, `SECURE_PROXY_SSL_HEADER`. `test.py` : SQLite en mémoire, `PASSWORD_HASHERS=[MD5]`.
- `urls.py` : `path("", include("apps.common.urls"))` ; `apps/common/views.py:accueil` rend `accueil.html` (titre « Bibliothèque numérique — UDDM »).
- `README.md` : objet du projet (3 lignes), commandes d'installation, de test, de lancement. `CLAUDE.md` : préambule imposé par `/init`, commandes (`python manage.py test apps.comptes`, une classe, `DJANGO_ENV=prod python manage.py check --deploy`), renvoi à la conception, et les contraintes globales ci-dessus.

- [ ] **Step 5: Vérifier**

Run: `python manage.py test apps.common && python manage.py check && DJANGO_ENV=prod SECRET_KEY=x ALLOWED_HOSTS=bibliotheque.uddm.edu.ne python manage.py check --deploy`
Expected: tests OK ; `check` sans problème ; `--deploy` sans avertissement de sécurité (W004/W008/W012/W016 réglés).

- [ ] **Step 6: Commit** — `git add -A && git commit -m "feat: socle Django de la bibliothèque (réglages par environnement)"`

### Task 2: App `common` — erreur métier, journal, invariants de gabarits

**Files:**
- Create: `backend/apps/common/{services,journal,models}.py`, `backend/apps/common/tests_gabarits.py`, migration `common/0001`
- Modify: `backend/apps/common/tests.py`

**Interfaces:**
- Produces:
  - `ServiceError(message: str, *, code: str = "invalid")` — attributs `message`, `code` (copie de `SysUDDM/backend/apps/common/services.py:47-57`).
  - Modèle `JournalActivite(horodatage auto, acteur FK AUTH_USER_MODEL null SET_NULL, action CharField(50), objet_type CharField(100, blank), objet_id CharField(64, blank), details CharField(500, blank), ip GenericIPAddressField null)`.
  - `journaliser(action: str, *, acteur=None, objet=None, details: str = "", request=None) -> None` — **ne lève jamais** (toute exception attrapée et envoyée à `logging.getLogger("bibliotheque.journal").exception`), écrit dans un `transaction.atomic()` savepoint ; `objet` → `objet_type = objet._meta.label`, `objet_id = str(objet.pk)` ; `ip` depuis `REMOTE_ADDR`.

- [ ] **Step 1: Écrire les tests**

```python
class JournalTests(TestCase):
    def test_journaliser_ecrit_une_ligne(self):
        journaliser("essai", details="bonjour")
        self.assertEqual(JournalActivite.objects.get().action, "essai")

    def test_journaliser_ne_leve_jamais(self):
        with mock.patch.object(JournalActivite.objects, "create", side_effect=RuntimeError):
            journaliser("essai")  # aucune exception

class ServiceErrorTests(SimpleTestCase):
    def test_code_et_message(self):
        e = ServiceError("Refusé", code="refuse")
        self.assertEqual((e.message, e.code), ("Refusé", "refuse"))
```
`tests_gabarits.py` : reprendre `SysUDDM/backend/apps/common/tests_gabarits.py` classes `CommentairesTests` et `FiltreSafeTests` (lecture de tous les `.html` de `TEMPLATES[*].DIRS`).

- [ ] **Step 2: Vérifier l'échec** — `python manage.py test apps.common` → ImportError.
- [ ] **Step 3: Implémenter** `services.py`, `models.py`, `journal.py` ; `python manage.py makemigrations common`.
- [ ] **Step 4: Vérifier** — `python manage.py test apps.common` → OK ; ajouter temporairement `{# ouvert` sur une ligne de `base.html`, constater l'échec de `CommentairesTests`, retirer.
- [ ] **Step 5: Commit** — `feat(common): erreur métier, journal d'activité, invariants de gabarits`

---

## LOT 2 — COMPTES ET CONNEXION

### Task 3: Modèle `Lecteur`

**Files:**
- Create: `backend/apps/comptes/{__init__,apps,models,admin}.py`, `backend/apps/comptes/tests/{__init__,test_modeles}.py`, migration `comptes/0001`
- Modify: `settings/base.py` (`INSTALLED_APPS += ["apps.comptes"]`, `AUTH_USER_MODEL = "comptes.Lecteur"`)

**Interfaces:**
- Produces:
  - `Fournisseur(TextChoices)`: `ESCOLARITE="escolarite","eScolarité"`, `ENT="ent","ENT (SysUDDM)"`, `LOCAL="local","Compte local"`.
  - `Categorie(TextChoices)`: `ETUDIANT`, `ENSEIGNANT`, `PAT` (« Personnel administratif et technique »), `EXTERIEUR`, `TECHNIQUE` (comptes locaux d'administration).
  - `Lecteur(AbstractUser)` : `fournisseur`, `sub` (CharField 64), `nom_complet` (200), `categorie`, `entite_code`/`entite_libelle`, `section_code`/`section_libelle`, `cycle` (50), `annee_academique` (9), `inscrit_annee_courante` (bool, défaut False), `derniere_synchro` (DateTimeField null) ; tous blank sauf `fournisseur`, `sub`, `categorie`. `username` = `f"{fournisseur}:{sub}"` posé par `save()`. `UniqueConstraint(fields=["fournisseur","sub"], name="lecteur_fournisseur_sub_unique")`.
  - Propriété `peut_emprunter -> bool` : `is_active` et (`categorie != ETUDIANT` ou `inscrit_annee_courante`) et `categorie != TECHNIQUE`.
  - `__str__` → `nom_complet or username`.

- [ ] **Step 1: Tests**

```python
def test_username_derive_du_fournisseur_et_du_sub(self):
    l = Lecteur.objects.create(fournisseur="escolarite", sub="UDDM26001", categorie="ETUDIANT")
    self.assertEqual(l.username, "escolarite:UDDM26001")

def test_unicite_fournisseur_sub(self):  # IntegrityError au second create identique

def test_etudiant_non_inscrit_ne_peut_emprunter(self):
    # ETUDIANT, inscrit_annee_courante=False → False ; True → True
def test_personnel_peut_emprunter_sans_inscription(self):  # PAT → True
def test_compte_technique_ne_peut_emprunter(self):  # TECHNIQUE → False
def test_compte_inactif_ne_peut_emprunter(self):
```
- [ ] **Step 2: Échec** — `python manage.py test apps.comptes`.
- [ ] **Step 3: Implémenter**, `makemigrations comptes` (supprimer `db.sqlite3` de dev s'il existe : le modèle utilisateur change avant toute donnée), `admin.py` enregistre `Lecteur` (lecture seule de `fournisseur`/`sub`).
- [ ] **Step 4: Vérifier** — `python manage.py test` → tout OK.
- [ ] **Step 5: Commit** — `feat(comptes): modèle Lecteur identifié par (fournisseur, sub)`

### Task 4: Synchronisation d'un lecteur depuis `userinfo`

**Files:**
- Create: `backend/apps/comptes/services.py`, `backend/apps/comptes/tests/{donnees,test_services}.py`

**Interfaces:**
- Consumes: `Lecteur`, `Fournisseur`, `Categorie` (Task 3) ; `ServiceError`, `journaliser` (Task 2).
- Produces: `synchroniser_lecteur(fournisseur: str, infos: dict) -> Lecteur` — crée ou met à jour, puis renvoie ; lève `ServiceError(code="identite_incomplete")` si `sub` vide, `ServiceError(code="compte_ferme")` si `infos.get("actif") is False` (après avoir passé `is_active=False` à un lecteur existant). Mot de passe inutilisable à la création. `derniere_synchro=now()`. Journalise `connexion_sso_creation` ou `connexion_sso_maj`.

Correspondance (spec + `userinfo` réels) :
- **eScolarité** : `categorie=ETUDIANT` ; `nom_complet=name` ; `email` ; `uddm.entite.{code,nom}` → `entite_code/entite_libelle` ; `uddm.section.{code,nom}` → `section_*` ; `uddm.cycle` ; `uddm.annee` → `annee_academique` ; `uddm.inscrit_annee_courante` → bool (absent → False). Clés `uddm.entite`/`uddm.section` peuvent valoir `null`.
- **ENT** : `categorie = ENSEIGNANT if est_enseignant else PAT` ; `nom_complet=name` ; `email` ; `entite.{code,libelle}` ; champs de section vides ; `inscrit_annee_courante=False` (sans objet).
- Fournisseur `LOCAL` → `ServiceError(code="fournisseur_inconnu")`.

- [ ] **Step 1: Données factices** — `donnees.py` : `USERINFO_ETUDIANT` (forme exacte de `OidcEtudiant::revendications`, lot 18, `sub="UDDM26001"`, `uddm.inscrit_annee_courante=True`, `annee="2026-2027"`), `USERINFO_AGENT` (forme de `SysUDDM/backend/apps/sso/revendications.py:126-151`, `sub="UDDM26001"` — **même valeur exprès**, `est_enseignant=True`, `entite={"code":"FSA","sigle":"FSA","libelle":"Faculté des sciences agronomiques","type":"FACULTE"}`).

- [ ] **Step 2: Tests**

```python
def test_etudiant_inscrit(self):
    l = synchroniser_lecteur("escolarite", USERINFO_ETUDIANT)
    self.assertEqual((l.categorie, l.inscrit_annee_courante, l.annee_academique), ("ETUDIANT", True, "2026-2027"))
    self.assertFalse(l.has_usable_password())

def test_agent_enseignant_et_pat(self):  # est_enseignant True → ENSEIGNANT ; False → PAT
def test_meme_sub_deux_fournisseurs_deux_lecteurs(self):
    a = synchroniser_lecteur("escolarite", USERINFO_ETUDIANT)
    b = synchroniser_lecteur("ent", USERINFO_AGENT)
    self.assertNotEqual(a.pk, b.pk); self.assertEqual(Lecteur.objects.count(), 2)
def test_resynchronisation_met_a_jour_sans_dupliquer(self):  # inscrit True puis False → même pk, False
def test_etudiant_sans_inscription(self):  # uddm.entite/section = None, inscrit absent → champs vides, False
def test_actif_faux_refuse_et_desactive(self):
    l = synchroniser_lecteur("escolarite", USERINFO_ETUDIANT)
    with self.assertRaises(ServiceError) as c:
        synchroniser_lecteur("escolarite", {**USERINFO_ETUDIANT, "actif": False})
    self.assertEqual(c.exception.code, "compte_ferme"); l.refresh_from_db(); self.assertFalse(l.is_active)
def test_sub_vide_refuse(self):  # code "identite_incomplete", aucun lecteur créé
def test_journal_ecrit(self):  # une ligne connexion_sso_creation
```
- [ ] **Step 3: Échec**, **Step 4: implémenter** (`transaction.atomic`, `select_for_update` sur la recherche par `(fournisseur, sub)`), **Step 5: `python manage.py test apps.comptes`** → OK.
- [ ] **Step 6: Commit** — `feat(comptes): synchronisation du lecteur depuis userinfo`

### Task 5: Habilitations locales, compte d'amorçage, écran d'octroi

**Files:**
- Create: `backend/apps/comptes/habilitations.py`, `backend/apps/comptes/management/{__init__,commands/__init__,commands/amorcer_admin}.py`, `backend/apps/comptes/forms.py`, `templates/comptes/habilitations.html`, `backend/apps/comptes/tests/test_habilitations.py`, migration
- Modify: `backend/apps/comptes/models.py`, `views.py`, `urls.py`, `bibliotheque_uddm/urls.py` (`path("comptes/", include("apps.comptes.urls"))`)

**Interfaces:**
- Produces:
  - `Module(TextChoices)`: `BIBLIOTHECAIRE="bibliothecaire","Bibliothécaire"`, `ADMIN_BU="admin_bu","Administration de la bibliothèque"`.
  - Modèle `Habilitation(lecteur FK CASCADE related_name="habilitations", module, accorde_par FK null SET_NULL, accorde_le auto)` ; `UniqueConstraint(lecteur, module)`.
  - `a_habilitation(lecteur, *modules: str) -> bool` — vrai si actif et au moins un module octroyé ; **`is_superuser` n'y entre pas**.
  - `octroyer(lecteur, module, *, par) -> Habilitation` / `retirer(lecteur, module, *, par) -> None` — `ServiceError(code="interdit")` si `par` n'a pas `admin_bu` ; `ServiceError(code="dernier_admin")` si l'on retire le dernier `admin_bu` actif ; journalisés.
  - Décorateur `habilitation_requise(*modules)` pour les vues (non connecté → `connexion` ; connecté sans droit → 403).
  - Commande `amorcer_admin --identifiant ID --mot-de-passe MDP` : crée/maj un `Lecteur(fournisseur=LOCAL, sub=ID, categorie=TECHNIQUE, is_staff=True, is_superuser=True)` + `Habilitation(admin_bu)` ; idempotente.
  - Vue `comptes:habilitations` (`/comptes/habilitations/`, `admin_bu` seul) : recherche d'un lecteur par nom/matricule (`?q=`), liste des habilités, formulaires POST octroyer/retirer.

- [ ] **Step 1: Tests**

```python
def test_aucun_role_externe_ne_confere_de_droit(self):
    l = synchroniser_lecteur("ent", {**USERINFO_AGENT, "fonctions": [{"fonction": "recteur", "niveau": "UNIVERSITE"}]})
    self.assertFalse(a_habilitation(l, "bibliothecaire", "admin_bu"))
def test_superutilisateur_sans_octroi_n_a_rien(self):
def test_octroyer_par_admin_bu(self):
def test_octroyer_sans_admin_bu_refuse(self):  # code "interdit"
def test_retirer_dernier_admin_refuse(self):  # code "dernier_admin"
def test_amorcer_admin_idempotent(self):  # call_command deux fois → 1 lecteur, 1 habilitation, mot de passe vérifié
def test_ecran_habilitations_reserve_admin_bu(self):  # anonyme → 302 connexion ; lecteur simple → 403 ; admin → 200
def test_ecran_octroie_par_post(self):
```
- [ ] **Step 2: Échec**, **Step 3: implémenter** (makemigrations), **Step 4: `python manage.py test apps.comptes`** → OK.
- [ ] **Step 5: Commit** — `feat(comptes): habilitations locales et compte d'amorçage`

### Task 6: Connexion OIDC à deux fournisseurs, connexion locale, déconnexion

**Files:**
- Create: `backend/apps/comptes/oidc.py`, `templates/comptes/{connexion,connexion_locale}.html`, `backend/apps/comptes/tests/test_oidc.py`
- Modify: `backend/apps/comptes/{views,urls}.py`, `settings/base.py`, `backend/.env.example`, `templates/base.html` (lien Connexion / nom + Déconnexion)

**Interfaces:**
- Consumes: `synchroniser_lecteur` (Task 4), `journaliser` (Task 2).
- Produces:
  - Réglage `OIDC_FOURNISSEURS: dict[str, dict]` construit depuis le `.env` : `escolarite` ← `ESCOLARITE_OIDC_METADATA` (ex. `https://escolarite.uddm.edu.ne/oidc/configuration`), `ESCOLARITE_OIDC_CLIENT_ID`, `ESCOLARITE_OIDC_CLIENT_SECRET` ; `ent` ← `ENT_OIDC_METADATA` (ex. `https://ent.uddm.edu.ne/.well-known/openid-configuration`), `ENT_OIDC_CLIENT_ID`, `ENT_OIDC_CLIENT_SECRET`. Un fournisseur sans `CLIENT_ID` n'est pas proposé (bouton absent). Chacun : `scope="openid profile email uddm"`, `code_challenge_method="S256"`, `timeout=10`.
  - `oidc.py` (seul module qui parle à Authlib) :
    - `fournisseurs_actifs() -> list[tuple[str, str]]` (code, libellé : « Étudiant — eScolarité », « Personnel — ENT »).
    - `rediriger_vers(request, fournisseur: str, retour: str) -> HttpResponse`.
    - `terminer(request, fournisseur: str) -> dict` — échange le code, appelle `userinfo`, renvoie le dict ; lève `ErreurConnexion(message, code)` pour : erreur renvoyée par le fournisseur (`code="annule"`), état invalide / code rejoué (`"etat_invalide"`), réseau ou HTTP (`"indisponible"`).
    - `url_fin_de_session(fournisseur: str, retour: str) -> str | None` — `end_session_endpoint` des métadonnées + `client_id` et `post_logout_redirect_uri` ; `None` si absent ou injoignable.
  - URLs (`comptes:`) : `connexion` `/comptes/connexion/` (boutons + lien discret « Compte local ») ; `oidc_debut` `/comptes/oidc/<fournisseur>/` ; `oidc_retour` `/comptes/oidc/<fournisseur>/retour/` ; `connexion_locale` `/comptes/connexion/locale/` (`LoginView`, refuse un lecteur non `LOCAL`) ; `deconnexion` `/comptes/deconnexion/` (POST seul). `LOGIN_URL = "comptes:connexion"`.
  - Session : `fournisseur_connexion` posé à la connexion (lu par la déconnexion) ; `next` conservé en session et validé par `url_has_allowed_host_and_scheme`.

- [ ] **Step 1: Tests** (patcher `apps.comptes.oidc.terminer` / `rediriger_vers` / `url_fin_de_session` ; aucun appel réseau)

```python
def test_page_de_connexion_propose_les_fournisseurs_configures(self):  # override_settings avec escolarite seul → un bouton
def test_fournisseur_inconnu_404(self):  # /comptes/oidc/google/ → 404
def test_retour_connecte_et_redirige_vers_next(self):
    # session next=/compte/ ; terminer → USERINFO_ETUDIANT ; GET retour → 302 /compte/, utilisateur connecté = escolarite:UDDM26001
def test_next_externe_ignore(self):  # next=https://exemple.org → redirection vers accueil
def test_retour_avec_erreur_du_fournisseur(self):  # ErreurConnexion("…", "annule") → 302 connexion + message, 0 lecteur
def test_retour_sans_etat_valide(self):  # code "etat_invalide"
def test_fournisseur_injoignable_affiche_un_message(self):
    # rediriger_vers lève ErreurConnexion(code="indisponible") → 302 connexion, message contient "indisponible", jamais 500
def test_compte_ferme_refuse(self):  # actif False → message, non connecté
def test_deconnexion_renvoie_vers_la_fin_de_session_du_fournisseur(self):
    # connecté via escolarite ; url_fin_de_session → "https://escolarite.test/oidc/deconnexion?..." ; POST → 302 vers cette URL, session vide
def test_deconnexion_sans_fin_de_session_revient_a_l_accueil(self):
def test_deconnexion_en_get_refusee(self):  # 405
def test_connexion_locale_refuse_un_compte_sso(self):
```
- [ ] **Step 2: Échec** — `python manage.py test apps.comptes.tests.test_oidc`.
- [ ] **Step 3: Implémenter** `oidc.py` avec `authlib.integrations.django_client.OAuth` (un `register` par fournisseur actif, `server_metadata_url`, `client_kwargs={"scope": …, "code_challenge_method": "S256", "timeout": 10}`) ; `terminer` appelle `authorize_access_token` puis `userinfo(token=token)` ; mapper `OAuthError`/`MismatchingStateError` → `etat_invalide` ou `annule` (paramètre `error` présent), `requests.RequestException` → `indisponible`. La vue de retour appelle `synchroniser_lecteur`, puis `login(request, lecteur, backend="django.contrib.auth.backends.ModelBackend")`, journalise, et convertit `ServiceError`/`ErreurConnexion` en `messages.error` + redirection vers `connexion`.
- [ ] **Step 4: Vérifier** — `python manage.py test` → tout OK ; `grep -rn '{#' templates/ | grep -v '#}'` → vide.
- [ ] **Step 5: Essai manuel** — `python manage.py amorcer_admin --identifiant admin --mot-de-passe …` ; `runserver` ; `/comptes/connexion/locale/` → connecté ; `/comptes/habilitations/` → écran ; déconnexion → accueil. Sans `*_CLIENT_ID` dans `.env`, la page de connexion n'affiche aucun bouton SSO et le dit (« Connexion unique non configurée »).
- [ ] **Step 6: Mettre à jour `CLAUDE.md`** (section Comptes : identité `(fournisseur, sub)`, `oidc.py` seul module Authlib, habilitations locales, `amorcer_admin`) et `.env.example`.
- [ ] **Step 7: Commit** — `feat(comptes): connexion OIDC eScolarité et ENT, connexion locale, déconnexion unique`

---

## Hors de ce plan (lots suivants, plans séparés)
Catalogue (3), numérique (4), circulation (5), API + courtier mobile (6), paquet Flutter (7, 7b), déploiement et déclaration des clients (8). Essai OIDC réel : après déploiement du lot 18 de l'eScolarité, contre son site de test.
