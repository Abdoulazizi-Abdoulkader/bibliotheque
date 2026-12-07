# Lot 7b — Intégration du paquet bibliothèque dans les deux apps — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mettre les écrans du paquet `bibliotheque_uddm` dans l'app étudiante (`Apps/mobile`) et dans l'app agent
(`SysUDDM/mobile_agent`). Un étudiant connecté à l'app se connecte à la bibliothèque **sans ressaisir son mot de passe**.

**Architecture :**
1. Le paquet abandonne Riverpod pour du Flutter pur : un `ChangeNotifier` de session, exposé par un `InheritedNotifier`
   (`BibliothequeScope`). Les deux hôtes (Riverpod 2 et Riverpod 3, flutter_secure_storage 9 et 11) peuvent alors en dépendre.
2. Côté eScolarité, un lot 21 ajoute une suite `bibliotheque_mobile` au lien web à usage unique. L'app envoie son défi
   PKCE à `get_web_login_link`, le lien ouvre la session web de l'étudiant, puis renvoie au courtier de la bibliothèque
   `/auth/mobile/escolarite/?app=etudiant&code_challenge=…`. L'OIDC voit alors la session ouverte et ne demande rien.
3. Les liens de retour du courtier deviennent `<schéma>://uddm/bibliotheque/connexion`. go_router retire l'hôte du
   schéma et reçoit donc `/bibliotheque/connexion` : c'est directement la route du paquet. Aucune redirection n'est
   nécessaire, et il n'y a plus de conflit avec `/connexion`, l'écran de connexion de l'app agent.

**Tech Stack :**
- Flutter 3.44 / Dart 3.12 ; paquets hors ligne dans `~/.pub-cache`.
- App étudiante : go_router 14 et Riverpod 2. App agent : go_router 18 et Riverpod 3.
- Django 5.2 (bibliothèque).
- PHP 7.4 compatible (eScolarité). Tests en scripts `php tests/XTest.php`, PHP 8.5 disponible localement.

**Spec :** `docs/superpowers/specs/2026-12-06-bibliotheque-design.md` (module mobile, courtier), contrat `docs/api-v1.md`,
guide `mobile_module/README.md`.

## Global Constraints

- Textes, commentaires, docstrings et commits en **français avec accents**.
- Messages de commit terminés par `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Paquet :**
  - aucune dépendance `flutter_riverpod` / `riverpod` ;
  - `flutter_secure_storage: ">=9.0.0 <12.0.0"` ;
  - ni go_router, ni url_launcher, ni génération de code ;
  - `flutter analyze` propre.
- **Dépôts :**
  - bibliothèque : branche `lots-1-2-socle-comptes` ;
  - `Apps/mobile` : nouvelle branche `lot-7b-bibliotheque`, tirée de `production-escolarite-criiptic` ;
  - `SysUDDM` : nouvelle branche `lot-7b-bibliotheque`, tirée de `main` ;
  - eScolarité : commit dans `Apps/qualite/travail_lot14/eschool`, sur sa branche courante. Livraison dans
    `Apps/livraison_backend_2026-2027_lot21_bibliotheque_mobile/`, puis report dans le patch unique de
    `Apps/livraison_backend_2026-2027_eschool/`.
  - Aucun push, aucune fusion.
- **Ne jamais committer une modification préexistante :**
  - `SysUDDM/livraisons/` (non suivi) ;
  - `pubspec.lock` d'`Apps/mobile` : voir Task 5, Ruling.
- **Dépendance des apps** au paquet par chemin : `path: ../../bibliotheque/mobile_module`. Le passage en dépendance
  `git` se fera au lot 8.
- **eScolarité :**
  - compatible PHP 7.4, sans `AddHandler` ;
  - migration idempotente (`ADD COLUMN IF NOT EXISTS`) ;
  - README au format des lots : Ce qui change, Appliquer, Contrôle, Retour arrière.
- **Aucune régression :**
  - `flutter analyze` et `flutter test` de chaque app, au même nombre d'échecs qu'avant (le nombre préexistant est noté
    à la première étape de leur tâche) ;
  - `python manage.py test` de la bibliothèque ;
  - tous les `php tests/*Test.php` sans base qui passaient avant.

## Review Focus

1. **Démarrage à froid de l'app agent.** Le lien `sysuddm://uddm/bibliotheque/connexion?code=…` arrive alors que la
   session de l'agent se restaure, ou qu'il n'est pas connecté. Attendu : le code n'est pas perdu (pas de renvoi vers
   `/connexion`) et l'écran du paquet l'échange.
2. **Défi PKCE transporté par l'eScolarité.** Défi absent, mal formé ou trop long, suite inconnue, lien rejoué ou
   expiré. Attendu :
   - réponse 400, ou page « Lien expiré » ;
   - jamais de redirection vers une adresse construite avec une valeur non validée ;
   - le défi stocké est celui de l'appel.
3. **Session de l'hôte et session bibliothèque.** À la déconnexion de l'hôte (ou à la mise en veille de l'agent),
   les clés `bibliotheque_uddm.*` sont effacées. Attendu : le lecteur suivant sur le même téléphone ne voit pas le
   compte du précédent.
4. **Échec de `get_web_login_link`** : réseau, 404 « pas encore ouverte », 400. Attendu : retomber sur l'adresse du
   courtier (l'étudiant saisit alors son mot de passe eScolarité), sans écran figé.
5. **Rechargement après connexion ou déconnexion.** La notice et « Mon compte » doivent refléter le nouveau lecteur
   (état de réservation), sans rester sur la réponse de l'ancien.

---

### Task 1 : Paquet sans Riverpod — état par `BibliothequeScope`

**Files :**
- Modify:
  - `mobile_module/pubspec.yaml`
  - `lib/src/hote.dart`
  - `lib/src/auth/session.dart`
  - `lib/src/fournisseurs.dart` (supprimé, remplacé par `lib/src/etat.dart`)
  - les cinq écrans de `lib/src/ecrans/`
  - `lib/bibliotheque_uddm.dart`
  - `example/lib/main.dart`
  - `README.md`
- Test: `test/session_test.dart`, `test/support/hote_double.dart`, `test/liseuse_ecran_test.dart`,
  `test/revue_finale_test.dart`, `test/dependances_test.dart` (nouveau)

**Interfaces :**
- Produces :
  - `HoteBibliotheque` : mêmes champs, plus trois.
    - `DateTime Function() maintenant` (défaut `DateTime.now`) ;
    - `AfficheurPdf? afficheurPdf` (défaut pdfx) ;
    - `Future<void> Function(Uri courtier, String defi)? ouvrirConnexion` (Task 2 l'utilise ; `null` = `ouvrirNavigateur(courtier)`).
  - `class SessionBibliotheque extends ChangeNotifier` :
    - champs `Lecteur? lecteur`, `bool restauree`, `bool enCours`, `ErreurBibliotheque? erreur` ;
    - `int generation` : incrémenté à chaque changement de lecteur ;
    - `Future<void> restaurer()`, `demarrer()`, `terminer(Map<String, String>)`, `deconnecter()`.
  - `class BibliothequeScope extends StatefulWidget` (hote, child) :
    - crée coffre, client et session une fois ; recrée tout si `hote` change ;
    - `static EtatBibliotheque of(BuildContext)` → `(hote, client, session)` ; s'abonne à la session.
    - Sans scope : `StateError('BibliothequeScope absent : envelopper les écrans du paquet.')`.
  - `class RechercheControleur extends ChangeNotifier`, dans `lib/src/ecrans/recherche_ecran.dart` (privé à l'écran) :
    même contrat que l'actuel `RechercheNotifier`.
  - Exports : `sessionProvider`, `clientProvider` et `SessionNotifier` sont retirés. `BibliothequeScope`,
    `EtatBibliotheque`, `SessionBibliotheque` et `deconnecterBibliotheque(HoteBibliotheque)` sont exportés.

- [ ] **Step 1 : tests en échec.**
  - `test/dependances_test.dart` lit `pubspec.yaml` et vérifie :
    - aucune ligne ne contient `riverpod` ;
    - la contrainte de `flutter_secure_storage` vaut `">=9.0.0 <12.0.0"`.
  - Réécrire `test/session_test.dart` contre `SessionBibliotheque`, avec un `ClientTest` et un coffre en mémoire,
    en gardant **tous** les cas actuels :
    - vérificateur absent ou de plus de 10 min → `verificateur_absent` ;
    - `code_invalide` reformulé ;
    - `erreur=` du courtier ;
    - `deconnecter` efface ;
    - `restaurer` relit le lecteur du coffre ;
    - deux nouveaux cas : `generation` augmente après `terminer` réussi et après `deconnecter`, et listeners notifiés ;
      `demarrer` sans `ouvrirConnexion` appelle `ouvrirNavigateur` avec `…/auth/mobile/<fournisseur>/?app=…&code_challenge=…&code_challenge_method=S256`.
- [ ] **Step 2 :** `cd mobile_module && flutter test test/dependances_test.dart test/session_test.dart`.
  Expected: FAIL (riverpod présent, `SessionBibliotheque` indéfini).
- [ ] **Step 3 : implémenter.**
  - `pubspec.yaml` : retirer `flutter_riverpod`, poser la nouvelle contrainte.
  - `lib/src/etat.dart` : `BibliothequeScope` / `EtatBibliotheque`, dans un `InheritedNotifier<SessionBibliotheque>`.
  - `session.dart` réécrit.
  - Écrans en `StatefulWidget` :
    - `NoticeEcran` et `CompteEcran` rechargent leur `Future` dans `didChangeDependencies` quand
      `session.generation` change ;
    - `ConnexionEcran` appelle `session.terminer` une fois (`initState` + post-frame) ;
    - `LiseuseEcran` prend `hote.afficheurPdf`.
  - Restauration : `BibliothequeScope` appelle `session.restaurer()` à sa création.
  - `HoteTest.app_` et l'exemple sans `ProviderScope`.
  - `README.md` : retirer les mentions de Riverpod et de `dependencies` ; documenter `maintenant` et `afficheurPdf`.
- [ ] **Step 4 :** `cd mobile_module && flutter analyze && flutter test && cd example && flutter test`.
  Expected : analyze sans problème ; tous les tests passent (≥ 77 + 2 nouveaux) ; exemple 2/2.
- [ ] **Step 5 : flutter_secure_storage 11.**
  - Copier `mobile_module` dans le dossier de travail du plan, ajouter
    `dependency_overrides: {flutter_secure_storage: 11.2.0}`, puis `flutter pub get --offline && flutter test`.
  - Expected : tout passe. Si 11.2.0 casse une API utilisée, corriger dans le paquet et rejouer les Steps 4 et 5.
- [ ] **Step 6 : commit.** `git add mobile_module && git commit -m "Lot 7b : paquet bibliothèque sans Riverpod, flutter_secure_storage 9 à 11"`

### Task 2 : Paquet — connexion déléguée à l'hôte (`ouvrirConnexion`)

**Files :** Modify `lib/src/auth/session.dart`, `README.md` (section connexion étudiante) ; Test `test/session_test.dart`

**Interfaces :**
- Consumes : `HoteBibliotheque.ouvrirConnexion` (Task 1).
- Produces : `demarrer()` appelle `hote.ouvrirConnexion!(courtier, defi)` quand il est fourni. `courtier` est l'adresse
  complète, avec `code_challenge` ; `defi` vaut `defiS256(verificateur)`. Sinon, `hote.ouvrirNavigateur(courtier)`.
  Une exception levée par `ouvrirConnexion` → `session.erreur` (`code: 'navigateur'`, message
  « Impossible d'ouvrir la connexion. »), et `enCours` repasse à `false`.

- [ ] **Step 1 :** tests `ouvrirConnexion reçoit le courtier et le défi` et `ouvrirConnexion qui lève → erreur navigateur`.
  - Premier test : le défi reçu est égal au paramètre `code_challenge` de l'URI reçue, et `defiS256` du vérificateur
    stocké lui est aussi égal.
  - Second test : `session.erreur!.code == 'navigateur'` et `session.enCours == false`.
- [ ] **Step 2 :** `flutter test test/session_test.dart`. Expected : FAIL.
- [ ] **Step 3 :** implémenter.
- [ ] **Step 4 :** `flutter analyze && flutter test`. Expected : tout passe.
- [ ] **Step 5 :** `git commit -m "Lot 7b : connexion de la bibliothèque déléguée à l'app hôte (défi PKCE transmis)"`

### Task 3 : Bibliothèque — liens de retour `…://uddm/bibliotheque/connexion`

**Files :**
- Modify :
  - `backend/bibliotheque_uddm/settings/base.py` (`APPS_MOBILES`) ;
  - `docs/api-v1.md` ;
  - `mobile_module/README.md` (section 4, lien profond) ;
  - `docs/superpowers/specs/2026-12-06-bibliotheque-design.md` (l'app agent est `SysUDDM/mobile_agent`, pas
    `SysUDDM/mobile` ; connexion étudiante par le lot 21 de l'eScolarité) ;
  - `CLAUDE.md`, section « Paquet mobile » : plus de Riverpod, `BibliothequeScope` / `SessionBibliotheque`, liens de
    retour, `ouvrirConnexion`.
- Test : `backend/apps/comptes/tests/test_courtier.py`

**Interfaces :**
- Produces :
  - `APPS_MOBILES["etudiant"]["retour"] == "uddmescolarite://uddm/bibliotheque/connexion"` ;
  - `APPS_MOBILES["agent"]["retour"] == "sysuddm://uddm/bibliotheque/connexion"`.

- [ ] **Step 1 :** test `RetourVersAppTests.test_chemin_du_retour_est_la_route_du_paquet`. Pour chaque app de
  `settings.APPS_MOBILES`, `urlparse(retour).path == "/bibliotheque/connexion"` (le chemin que go_router reçoit, hôte
  retiré).
- [ ] **Step 2 :** `python manage.py test apps.comptes.tests.test_courtier`. Expected : FAIL (chemin `/connexion`).
- [ ] **Step 3 :**
  - Changer les deux valeurs.
  - Ajuster les adresses attendues des tests existants.
  - Mettre la doc à jour. Le README remplace la redirection `/connexion` par :
    - « aucune redirection : la route du paquet reçoit le lien » ;
    - la consigne de démarrage à froid : laisser passer `/bibliotheque/connexion` avant toute garde d'authentification ;
    - Android `android:host="uddm" android:pathPrefix="/bibliotheque/connexion"`.
- [ ] **Step 4 :** `cd backend && python manage.py test`. Expected : tout passe (577 + 1).
- [ ] **Step 5 :** `git commit -m "Lot 7b : retour du courtier sur la route du paquet (uddm/bibliotheque/connexion), doc d'intégration"`

### Task 4 : eScolarité lot 21 — suite `bibliotheque_mobile` portant le défi PKCE

**Dépôt :** `Apps/qualite/travail_lot14/eschool` (état lot 20b, commit `686a613`).

**Files :**
- Create :
  - `DB/migration_lot21_2026.sql` : `ALTER TABLE tjeton_web ADD COLUMN IF NOT EXISTS DEFI char(43) NULL AFTER SUITE`
    (+ commentaire : défi PKCE S256 de l'app, suite `bibliotheque_mobile` seulement) ;
  - `tests/BibliothequeMobileTest.php`, sans base.
- Modify :
  - `class/managerObjects/OidcEtudiant.php` ;
  - `Controleur/ControleurMobileapi.php` (`getWebLoginLink`) ;
  - `Controleur/ControleurOidc.php` (`ouvrir`) ;
  - `class/managerObjects/ServicesNumeriques.php`.

**Interfaces :**
- Produces :
  - `OidcEtudiant::SUITES` gagne `'bibliotheque_mobile' => null` (destination calculée, pas une route).
  - `lienWeb($numOrdreEtu, $suite, $defi = null)` :
    - pour `bibliotheque_mobile`, exige `defiValide($defi)`, sinon `InvalidArgumentException('Défi PKCE invalide.')` ;
    - pour les autres suites, refuse tout défi non nul ;
    - stocke `DEFI`.
  - `consommerLienWeb` renvoie aussi `'defi' => $l['DEFI']` et `'cle' => $l['SUITE']`.
  - `ServicesNumeriques::urlCourtierMobile($defi)` :
    - `urlBibliotheque()` sans barre finale, suivie de `/auth/mobile/escolarite/?app=etudiant&code_challenge=<defi>&code_challenge_method=S256` ;
    - `''` si la bibliothèque n'est pas ouverte ou si le défi est invalide.
  - `getWebLoginLink` lit `code_challenge` (corps JSON ou GET). Pour `bibliotheque_mobile`, 404 « pas encore ouverte »
    comme pour `bibliotheque`.
  - `ouvrir()` : pour `cle === 'bibliotheque_mobile'`, redirige vers `urlCourtierMobile($lien['defi'])` après avoir
    ouvert la session ; adresse vide → page « Service indisponible » (404).

- [ ] **Step 1 :** `tests/BibliothequeMobileTest.php`, même style que `OidcEtudiantTest.php`. Cas :
  - `urlCourtierMobile` avec `bibliotheque_url = https://bibliotheque.uddm.edu.ne/` et le défi de la RFC 7636 →
    exactement `https://bibliotheque.uddm.edu.ne/auth/mobile/escolarite/?app=etudiant&code_challenge=E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM&code_challenge_method=S256` ;
  - URL vide ou en `http` → `''` ;
  - défi `abc`, défi de 44 caractères, défi `E9…cM&x=1` → `''` ;
  - `isset(OidcEtudiant::SUITES['bibliotheque_mobile'])` est faux car la valeur est `null`. Tester donc avec
    `array_key_exists`, et vérifier que la colonne `SUITE` (20) contient la clé : `strlen('bibliotheque_mobile') <= 20`.

  Pour fixer la configuration, `Configuration` doit pouvoir être surchargée en test : reprendre le mécanisme qu'emploie
  déjà `OidcEtudiantTest`/`ParametresTest`. S'il n'existe pas, tester `urlCourtierMobile` par une fonction pure
  `adresseCourtier($base, $defi)` qu'elle appelle.
- [ ] **Step 2 :** `cd Apps/qualite/travail_lot14/eschool && php tests/BibliothequeMobileTest.php`. Expected : échec
  (méthode indéfinie).
- [ ] **Step 3 :** implémenter. Le test de `lienWeb` avec base, s'il en existe un dans `Lot18IntegrationTest.php`, gagne
  un cas `bibliotheque_mobile` avec et sans défi ; s'il exige une base absente ici, le noter en Ruling.
- [ ] **Step 4 :** `for t in tests/*Test.php; do php "$t" >/dev/null 2>&1 && echo "ok $t" || echo "ÉCHEC $t"; done`.
  Expected : mêmes échecs qu'avant le lot (les relever au Step 1 avec la même boucle), plus aucun nouveau ; le nouveau
  test passe. `php -l` sur chaque fichier modifié : aucune erreur.
- [ ] **Step 5 : commit**, puis la livraison.
  - Dans `eschool` : `git commit -m "Lot 21 : lien web vers la bibliothèque depuis l'application (défi PKCE), migration 30"`.
  - Livraison `Apps/livraison_backend_2026-2027_lot21_bibliotheque_mobile/` : `lot21.patch` (`git diff 686a613 HEAD`),
    `fichiers/` (copies des fichiers changés), `sql/30_migration_lot21_2026.sql`, `README.md`.
    - Ce qui change : l'étudiant ouvre la bibliothèque depuis l'app sans second mot de passe.
    - Appliquer : `git apply --check` / `git apply --whitespace=nowarn`, puis la migration 30 (`mysql … < sql/30_…`).
    - Contrôle : `php tests/BibliothequeMobileTest.php`, puis un appel `get_web_login_link` avec `suite=bibliotheque_mobile`
      et un défi, dont le lien mène à `…/auth/mobile/escolarite/?…`.
    - Retour arrière : `git apply -R` ; la colonne peut rester.
  - Patch unique de `livraison_backend_2026-2027_eschool` :
    - vérifier d'abord que `git diff d8dc311 686a613` est identique au patch actuel (sinon Ruling, et ne pas le remplacer) ;
    - régénérer `livraison-eschool-2026-2027.patch` par `git diff d8dc311 HEAD` ;
    - copier la migration en `sql/30_migration_lot21_2026.sql` et l'ajouter à la fin de `sql/00_TOUT_2026-2027.sql` ;
    - copier le test dans `tests/` ;
    - ajouter « lot 21 du 06/12/2026 : bibliothèque ouverte depuis l'application » à la liste de l'en-tête du README ;
    - documenter `code_challenge` de `get_web_login_link` dans `CONTRAT_API_MOBILE.md`.
  - Le PDF du guide n'est pas régénéré : le noter dans le README du lot.

### Task 5 : App étudiante `Apps/mobile`

**Dépôt :** `Apps/mobile`, `git switch -c lot-7b-bibliotheque` depuis `production-escolarite-criiptic`.

**Ruling (préalable, à ledger)** : le `pubspec.lock` modifié avant nous n'est qu'un `pub get` (versions de dépendances
transitives).
- Le sauvegarder dans le dossier de travail du plan (`pubspec.lock.avant-7b`), puis repartir du `pubspec.lock` de HEAD
  pour ce lot.
- Le commit du lot ne porte que nos dépendances.
- Le signaler à l'utilisateur, qui peut restaurer sa copie.

**Files :**
- Modify :
  - `pubspec.yaml`, `pubspec.lock` ;
  - `lib/core/storage/secure_storage.dart` (exposer l'instance : `static FlutterSecureStorage get instance`) ;
  - `lib/core/navigation/app_router.dart` ;
  - `lib/main.dart` (`builder` de `MaterialApp.router`) ;
  - `lib/features/services_numeriques/presentation/ouvrir_bibliotheque.dart` ;
  - `lib/features/services_numeriques/data/services_numeriques_repository.dart` ;
  - `lib/features/auth/presentation/providers/*` (les deux `logout()`, lignes 349 et 691) ;
  - `android/app/src/main/AndroidManifest.xml`, `ios/Runner/Info.plist`.
- Create : `lib/features/services_numeriques/presentation/hote_bibliotheque.dart`.
- Test : `test/features/services_numeriques/bibliotheque_native_test.dart`.

**Interfaces :**
- Consumes : `HoteBibliotheque`, `BibliothequeScope`, `routesBibliotheque()`, `deconnecterBibliotheque`,
  `ClientBibliothequeFactice` (Tasks 1–2).
- Produces :
  - `lienConnexionWeb(String suite, {String? defi})` : corps `{'suite': suite, if (defi != null) 'code_challenge': defi}` ;
  - `hoteBibliothequeProvider` (Riverpod de l'hôte) → `HoteBibliotheque`, avec :
    - `site` = `configCouranteProvider.bibliotheque?.url`, sinon `https://bibliotheque.uddm.edu.ne` ;
    - `api` = `site` + `/api/v1/` ;
    - `app: 'etudiant'`, `fournisseur: 'escolarite'` ;
    - `ouvrirNavigateur` = `lanceurUrlProvider` ;
    - `ouvrirConnexion` : `lienConnexionWeb('bibliotheque_mobile', defi:)`, puis l'URL obtenue, ou le courtier en cas
      d'échec ;
    - `naviguer: (c, chemin) => GoRouter.of(c).push(chemin)` ;
    - `stockage: SecureStorage.instance` ;
    - `client` = `ClientBibliothequeFactice()` si `AppConfig.useMockMode || AppConfig.isDevelopmentMode`, sinon `null`.
  - `ouvrirBibliotheque(context, ref)` : bibliothèque pas encore ouverte → même message qu'aujourd'hui ; sinon
    `context.push('/bibliotheque')` (plus de navigateur).
  - Lien profond : Android `intent-filter` `VIEW`/`DEFAULT`/`BROWSABLE` avec
    `<data android:scheme="uddmescolarite" android:host="uddm" android:pathPrefix="/bibliotheque/connexion"/>` ;
    iOS `CFBundleURLTypes` → `uddmescolarite`.

- [ ] **Step 1 :** relever l'état de départ : `flutter analyze | tail -1` et `flutter test 2>&1 | tail -1` → noter au ledger.
- [ ] **Step 2 :** tests en échec (`bibliotheque_native_test.dart`) :
  - `ouvrirBibliotheque pousse /bibliotheque` : un routeur de test reçoit la route, l'écran « Bibliothèque » du paquet
    s'affiche en mode factice ;
  - `ouvrirConnexion passe le défi à get_web_login_link` : dépôt doublé ; il reçoit `('bibliotheque_mobile', defi)`, et le
    lanceur reçoit l'URL renvoyée ;
  - `ouvrirConnexion retombe sur le courtier` : le dépôt renvoie `Left(NetworkFailure)`, le lanceur reçoit l'URI du
    courtier ;
  - `le gardien de session laisse passer /bibliotheque/connexion` : `sessionGateRedirect` avec un utilisateur nul,
    candidat ou étudiant renvoie `null` pour `/bibliotheque/connexion` ;
  - `logout efface la session bibliothèque` : après `logout()`, les clés `bibliotheque_uddm.*` du stockage doublé ont
    disparu.
- [ ] **Step 3 :** `flutter test test/features/services_numeriques/bibliotheque_native_test.dart`. Expected : FAIL.
- [ ] **Step 4 : implémenter.**
  - Ajouter les routes : `for (final r in routesBibliotheque()) GoRoute(path: r.chemin, builder: (c, s) => r.construire(c, s.pathParameters, s.uri.queryParameters))`.
  - Placer `BibliothequeScope` dans le `builder` de `MaterialApp.router`.
  - Dans `sessionGateRedirect`, ajouter en tête : `if (path.startsWith('/bibliotheque')) return null;`. Les écrans du
    paquet gèrent eux-mêmes l'anonyme.
  - Appeler `deconnecterBibliotheque(hote)` dans les deux `logout()`, avant l'effacement de la session de l'hôte, et sans
    bloquer en cas d'erreur.
  - Manifeste et `Info.plist`.
  - Les écrans de profil et d'accueil gardent leur appel à `ouvrirBibliotheque` (libellé inchangé).
- [ ] **Step 5 :** `flutter pub get --offline`, puis `flutter analyze` et `flutter test`. Expected : nouveaux tests
  verts ; nombres d'avertissements et d'échecs ≤ état de départ.
- [ ] **Step 6 :** `git add` des seuls fichiers du lot (jamais `-A`) ;
  `git commit -m "Lot 7b : bibliothèque numérique dans l'application (écrans natifs, connexion sans second mot de passe)"`.

### Task 6 : App agent `SysUDDM/mobile_agent`

**Dépôt :** `SysUDDM`, `git switch -c lot-7b-bibliotheque` depuis `main` (ne pas toucher `livraisons/`).

**Files :**
- Modify :
  - `mobile_agent/pubspec.yaml`, `pubspec.lock` ;
  - `lib/config/app_config.dart` : `bibliothequeUrl` = `String.fromEnvironment('BIBLIOTHEQUE_URL', defaultValue: 'https://bibliotheque.uddm.edu.ne')` ;
  - `lib/config/routes.dart` ;
  - `lib/main.dart` (`builder`) ;
  - `lib/providers/auth_provider.dart` (`deconnecter`) ;
  - `lib/screens/services/services_screen.dart` ;
  - `android/app/src/main/AndroidManifest.xml`, `ios/Runner/Info.plist`.
- Create : `lib/services/bibliotheque.dart` (`hoteBibliothequeProvider`).
- Test : `test/bibliotheque_test.dart`.

**Interfaces :**
- Consumes : comme la Task 5.
- Produces `hoteBibliothequeProvider` :
  - `app: 'agent'`, `fournisseur: 'ent'` ;
  - `ouvrirNavigateur` par `url_launcher` (`LaunchMode.externalApplication`) ;
  - sans `ouvrirConnexion` : l'agent saisit son mot de passe ENT dans le navigateur. Un lien SysUDDM à usage unique est
    hors lot.
  - `stockage: stockageSecurise`.
- Produces aussi : une entrée `_Entree(icone: Icons.local_library_outlined, couleur: theme.marine, titre: 'Bibliothèque', sousTitre: 'Catalogue, prêts, documents numériques', route: '/bibliotheque')`
  sous « Vie de l'université ».
- Lien profond : scheme `sysuddm`, host `uddm`, `pathPrefix="/bibliotheque/connexion"`.

- [ ] **Step 1 :** relever l'état de départ (`flutter analyze`, `flutter test`) → ledger.
- [ ] **Step 2 :** tests en échec (`test/bibliotheque_test.dart`) :
  - `entrée Bibliothèque sous Vie de l'université` : l'écran Services contient « Bibliothèque », et le toucher mène à
    `/bibliotheque` ;
  - `le lien de retour passe pendant la restauration` : la redirection renvoie `null` pour `/bibliotheque/connexion?code=x`
    avec `enChargement`, et `null` aussi avec un agent non connecté. Elle n'envoie **pas** vers `/connexion` ni vers
    `/presentation`.
  - `les autres écrans de la bibliothèque exigent l'agent connecté` : `/bibliotheque` sans session → `/connexion`.
  - `déconnexion et mise en veille effacent la bibliothèque` : `deconnecter()` dans les deux branches (veille et
    révocation) retire les clés `bibliotheque_uddm.*`.

  Extraire la fonction de redirection en `String? redirectionAgent(AuthState auth, String chemin, {required bool presentationVue})`
  si elle n'est pas testable telle quelle.
- [ ] **Step 3 :** `cd mobile_agent && flutter test test/bibliotheque_test.dart`. Expected : FAIL.
- [ ] **Step 4 : implémenter.**
  - Dépendances : `bibliotheque_uddm` (chemin), `url_launcher: ^6.3.2`.
  - Ajouter les routes du paquet.
  - Dans la redirection, ajouter en tête : `if (state.matchedLocation == '/bibliotheque/connexion') return null;`.
  - Appeler `deconnecterBibliotheque` dans `deconnecter` (les deux branches), sans bloquer.
  - Ajouter l'entrée de menu, puis le manifeste et `Info.plist`.
- [ ] **Step 5 :** `flutter pub get --offline && flutter analyze && flutter test`. Expected : nouveaux tests verts ;
  aucune régression par rapport au Step 1. Les tests de contraste et d'accessibilité existants couvrent la nouvelle
  entrée.
- [ ] **Step 6 :** `git add` ciblé ; `git commit -m "Lot 7b : bibliothèque numérique dans l'espace agent"`.

### Task 7 : Vérification croisée et clôture

- [ ] **Step 1 :** dans la bibliothèque, `cd backend && python manage.py test` (tout), puis
  `cd ../mobile_module && flutter analyze && flutter test && cd example && flutter test`.
  Expected : tout vert.
- [ ] **Step 2 :** vérifier le contrat de la connexion de bout en bout. Le lien de retour de chaque app (backend) doit
  avoir pour chemin la route déclarée dans l'app, et son schéma doit figurer dans le manifeste et dans `Info.plist`.
  Le contrôle se fait par `grep` sur les trois dépôts. Expected : `uddmescolarite`/`uddm`/`/bibliotheque/connexion` et
  `sysuddm`/`uddm`/`/bibliotheque/connexion` présents des deux côtés.
- [ ] **Step 3 :** commit de clôture si la doc a bougé (`CLAUDE.md`, plan coché).
