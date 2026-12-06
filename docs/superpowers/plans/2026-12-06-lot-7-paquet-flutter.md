# Lot 7 — paquet Flutter `bibliotheque_uddm` : plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** écrire une fois, dans `mobile_module/`, les écrans Bibliothèque que les deux apps (étudiante et agent) intégreront au lot 7b : connexion par le courtier, recherche, notice, réservation, mon compte, lecture PDF. Une app démo en mode factice permet de les faire tourner sans backend ni app hôte.

**Architecture :**
- Paquet Flutter pur, sans go_router. Il exporte :
  - des écrans ;
  - une description de routes (`routesBibliotheque`) ;
  - un objet `HoteBibliotheque`, que l'app hôte remplit (adresse de l'API, app du courtier, ouverture du navigateur, navigation).
- Les appels passent par une interface `ClientBibliotheque`, avec deux implémentations : dio contre `docs/api-v1.md`, et une version factice en mémoire.
- L'état vit dans des fournisseurs Riverpod 2.
- Un test Django compare les réponses réelles de l'API aux fixtures JSON du paquet : le contrat ne peut pas dériver sans qu'un des deux côtés échoue.

**Tech Stack :** Flutter 3.44 / Dart 3.12 (poste de dev), flutter_riverpod ^2.5.1, dio ^5.4.3, flutter_secure_storage ^9.0.0, crypto ^3.0.3, intl ^0.20.2, pdfx ^2.11.0 ; flutter_lints ^5.0.0.

**Spec :** `docs/superpowers/specs/2026-12-06-bibliotheque-design.md` (§ « Module mobile — paquet Flutter partagé », § « Identité et comptes » → courtier). Contrat : `docs/api-v1.md`.

## Global Constraints

- **Dépendances compatibles avec les deux hôtes**, qui verrouillent flutter_riverpod 2.6.1, dio 5.11.1, flutter_secure_storage 9.2.4, crypto 3.0.8 et intl 0.20.2.
  - Aucune dépendance à go_router (12 côté agent, 14 côté étudiant), ni à url_launcher, ni à un outil de génération de code (freezed, json_serializable, build_runner).
  - `flutter pub get --offline` doit réussir : tous ces paquets sont dans le cache.
- **Tout texte visible est en français**, avec accents. Dates affichées `JJ/MM/AAAA` (`DateFormat('dd/MM/yyyy', 'fr')`).
- **Le `detail` d'une 400 s'affiche tel quel** (`docs/api-v1.md`, « Erreurs »).
- **Jeton bibliothèque rangé à part** dans flutter_secure_storage, sous des clés préfixées `bibliotheque_uddm.`, pour ne jamais écraser ni lire les jetons de l'app hôte.
- **Jamais l'adresse signée d'un fichier dans un journal**, ni en cache : redemander `acces/` à chaque ouverture (contrat).
- **Le paquet hérite du thème de l'hôte** (`Theme.of(context)`) : aucune couleur codée en dur hors de l'app démo, qui reprend la charte UDDM (bleu `#071F3B`).
- **Accessibilité**, dans la continuité du lot 6e :
  - chaque écran passe `androidTapTargetGuideline`, `labeledTapTargetGuideline` et `textContrastGuideline` en test ;
  - icône seule = `tooltip` ou `Semantics(label:)`.
- Commandes, depuis `mobile_module/` : `flutter analyze` (zéro problème) et `flutter test` ; depuis `backend/` : `python manage.py test apps.api`.

## Review Focus

1. **Jeton d'accès expiré pendant que l'app dormait (15 min)** : la requête suivante reçoit 401, rafraîchit **une seule fois** puis rejoue la requête. Plusieurs requêtes simultanées ne déclenchent qu'un rafraîchissement ; un rafraîchissement refusé ramène à l'écran de connexion sans boucle. → `test_rafraichit_une_fois_pour_plusieurs_requetes`, `test_rafraichissement_refuse_deconnecte` (T2).
2. **App tuée par Android pendant que le lecteur se connecte dans le navigateur** : au retour, l'échange doit réussir, donc le vérificateur PKCE est relu depuis le stockage, et non depuis la mémoire. Un retour sans vérificateur, ou de plus de 10 min, affiche « La connexion a expiré : recommencez. » → `test_terminer_relit_le_verificateur_stocke`, `test_retour_sans_verificateur` (T3).
3. **Champs nuls ou vides** dans le JSON réel :
   - `couverture`, `annee`, `reservation` (anonyme), `raison`, `rang`, `expire_le`, `site`, `motif_refus` ;
   - `sous_titre` vide, listes vides.

   Aucun écran ne doit planter. → fixtures `notice_anonyme.json` et `moi_vide.json`, tests de modèles (T1) et d'écrans (T4, T5).
4. **Réseau absent ou délai dépassé** (zone mal couverte à Maradi) : message français, bouton « Réessayer », pas d'écran rouge. → `test_erreur_reseau_traduite` (T2), `test_recherche_hors_ligne_propose_reessayer` (T4).
5. **Double appui sur « Réserver » ou « Renouveler »** : un seul appel ; le bouton reste désactivé pendant la requête. → `test_double_appui_reserve_une_fois` (T4), `test_double_appui_renouvelle_une_fois` (T5).

---

## Structure des fichiers

```
mobile_module/
  pubspec.yaml  analysis_options.yaml  README.md  CHANGELOG.md
  lib/bibliotheque_uddm.dart                 # exports publics seulement
  lib/src/hote.dart                          # HoteBibliotheque, hoteProvider, BibliothequeScope
  lib/src/modeles.dart                       # classes de données + fromJson
  lib/src/erreurs.dart                       # ErreurBibliotheque
  lib/src/api/client.dart                    # interface ClientBibliotheque
  lib/src/api/client_dio.dart                # implémentation dio + intercepteur de jetons
  lib/src/api/client_factice.dart            # implémentation en mémoire (démo, tests des hôtes)
  lib/src/auth/coffre.dart                   # CoffreJetons (flutter_secure_storage)
  lib/src/auth/pkce.dart                     # vérificateur + défi S256
  lib/src/auth/session.dart                  # SessionNotifier : démarrer / terminer / déconnecter
  lib/src/fournisseurs.dart                  # fournisseurs Riverpod des écrans
  lib/src/routes.dart                        # RouteBibliotheque, routesBibliotheque()
  lib/src/ecrans/{connexion,recherche,notice,compte,liseuse}_ecran.dart
  lib/src/widgets/{etat_erreur,carte_notice,bouton_action}.dart
  test/fixtures/*.json                       # réponses de l'API, vérifiées côté Django
  test/...                                   # un fichier de test par fichier de lib/src
  example/                                   # app démo (MaterialApp + Navigator, MOCK_MODE)
backend/apps/api/tests/test_contrat_mobile.py
```

---

### Task 1 : Squelette du paquet, modèles et contrat partagé avec le backend

**Files :**
- Create :
  - `mobile_module/` (`flutter create --template=package --project-name bibliotheque_uddm mobile_module`, puis on retire le code d'exemple) ;
  - `pubspec.yaml` (dépendances des Global Constraints) ;
  - `analysis_options.yaml` (`include: package:flutter_lints/flutter.yaml`) ;
  - `lib/bibliotheque_uddm.dart`, `lib/src/modeles.dart` ;
  - `test/modeles_test.dart`, `test/fixtures/*.json` ;
  - `backend/apps/api/tests/test_contrat_mobile.py`.
- Modify : `.gitignore` (`mobile_module/.dart_tool/`, `mobile_module/build/`, `mobile_module/example/build/`, `mobile_module/pubspec.lock` — c'est un paquet ; l'example garde le sien).

**Interfaces — Produces** (toutes immuables, `const` quand possible, `factory X.fromJson(Map<String, dynamic>)`) :
- `NoticeResume { int id; String titre, sousTitre; List<String> auteurs; int? annee; String typeDocument, typeLibelle; String? couverture; int exemplairesDisponibles, exemplaires; bool numerique }`.
- `Notice extends NoticeResume` (champs en plus) :
  - `String editeur, isbn, langue, cote, resume` ; `List<String> sujets` ;
  - `List<Disponibilite> disponibilite` ; `List<Ressource> ressources` ;
  - `EtatReservation? reservation`.
- `Disponibilite { String siteCode, site; int disponibles, total }`.
- `Ressource { int id; String libelle, nature, mode; int? taille; bool lisible; String? raison }`.
- `EtatReservation { bool reservee; String? statut; int? rang; DateTime? expireLe; String? site; bool peutReserver; String? motif }`.
- `PageNotices { int count; bool aSuivante; List<NoticeResume> results }` (`aSuivante = next != null`).
- `Acces { String nature, url; int? expireDans; bool telechargeable }`.
- `Lecteur { String nom, categorie, matricule }` (corps de `echange/`).
- `Pret { int id, noticeId; String titre, codeBarres, site; DateTime echeance; int joursDeRetard, renouvellements; bool renouvelable }`.
- `Reservation { int id, noticeId; String titre, statut; int? rang; String? site; DateTime? expireLe }`.
- `PretRendu { int noticeId; String titre; DateTime datePret; DateTime? dateRetour; bool perdu }`.
- `Compte` :
  - `String nom, matricule, fournisseur, categorie, categorieLibelle, entite, section, email` ;
  - `String? motifRefus` ; `DateTime? suspenduJusqua` ; `int maxPrets` ;
  - `List<Pret> prets` ; `List<Reservation> reservations` ; `List<PretRendu> historique`.
- `DateTime? lireDate(Object? v)` : `AAAA-MM-JJ` → `DateTime` local à minuit ; `null` si `null`.

**Fixtures** (`test/fixtures/`), copiées de réponses réelles obtenues par le client de test Django, puis anonymisées :

| Fichier | Contenu |
|---|---|
| `catalogue.json` | `GET catalogue/?q=…`, deux résultats, dont un avec `couverture: null` et `annee: null` |
| `notice.json` | notice vue par un lecteur : réservation, deux ressources dont une `lisible: false` |
| `notice_anonyme.json` | même notice, `reservation: null` |
| `acces.json` | réponse de `acces/` pour un PDF |
| `echange.json` | réponse de `auth/echange/` |
| `moi.json` | un prêt, une réservation en attente, un historique |
| `moi_vide.json` | aucune liste remplie, `motif_refus` renseigné |
| `pret.json` | réponse de `renouveler/` |
| `reservation.json` | réponse de `reserver/` |
| `erreur_400.json` | `{"detail": "…", "code": "deja_reservee"}` |

- [ ] **Step 1 : test Django `test_contrat_mobile.py`.**
  - Une classe `ContratMobileTests` fabrique les données (patrons de `apps/api/tests/test_compte.py`) et appelle chaque route par le client de test.
  - Pour chaque fixture, `self.assertEqual(cles(reponse_reelle), cles(fixture), nom)`. `cles(obj)` donne l'ensemble récursif des chemins de clés : une liste vaut l'union des clés de ses éléments ; une liste vide côté fixture n'est comparée que si la réponse réelle l'est aussi.
  - Les fixtures sont lues dans `settings.BASE_DIR.parent / "mobile_module/test/fixtures"`.
  - Si une fixture manque, le test échoue.
- [ ] **Step 2 : lancer et voir échouer.**
  - Run : `cd backend && python manage.py test apps.api.tests.test_contrat_mobile`.
  - Expected : FAIL / ERROR (fixtures absentes).
- [ ] **Step 3 : écrire les fixtures** à partir des réponses réelles (impression temporaire dans le test, retirée ensuite) ; relancer.
  - Expected : OK.
- [ ] **Step 4 : tests Dart `test/modeles_test.dart`.**
  - `test_notice_complete` : `Notice.fromJson(notice.json)` donne :
    - `disponibilite.first.siteCode == 'BUC'` ;
    - `ressources[1].lisible == false` et sa `raison` non nulle ;
    - `reservation!.peutReserver` égal à la valeur de la fixture.
  - `test_notice_anonyme` : `reservation == null`.
  - `test_champs_nuls` : le résultat sans couverture a `couverture == null` et `annee == null`.
  - `test_compte` : à partir de `moi.json`, `prets.first.echeance == DateTime(2026, 12, 20)` (valeur de la fixture), `historique.first.dateRetour` non nul.
  - `test_compte_vide` : à partir de `moi_vide.json`, listes vides et `motifRefus != null`.
  - `test_page_notices` : `aSuivante` suit `next`.
  - Lecture des fixtures : `File('test/fixtures/<nom>').readAsStringSync()`.
- [ ] **Step 5 : RED** (`flutter test test/modeles_test.dart` → erreurs de compilation, modèles absents), puis implémenter `modeles.dart`.
  - Expected : `flutter test` passe et `flutter analyze` → « No issues found! ».
- [ ] **Step 6 : commit.** `feat(mobile): squelette du paquet bibliotheque_uddm, modèles et contrat partagé avec l'API`

### Task 2 : Coffre de jetons, PKCE, client dio et erreurs

**Files :**
- Create : `lib/src/erreurs.dart`, `lib/src/auth/coffre.dart`, `lib/src/auth/pkce.dart`, `lib/src/api/client.dart`, `lib/src/api/client_dio.dart`.
- Tests : `test/pkce_test.dart`, `test/coffre_test.dart`, `test/client_dio_test.dart`, avec un faux `HttpClientAdapter` écrit à la main (`test/support/adaptateur_factice.dart`) : il enregistre les requêtes et répond par file ou par fonction. Aucune dépendance de test en plus.

**Interfaces — Produces :**
- `class ErreurBibliotheque implements Exception`, champs `String message`, `String? code`, `int? statut`.
  - Messages fixes :
    - 404 : « Ce document n'est pas disponible. » ;
    - réseau ou délai : « Connexion impossible. Vérifiez votre accès à Internet, puis réessayez. » (`code: 'reseau'`) ;
    - 5xx : « Le service de la bibliothèque ne répond pas. Réessayez plus tard. » (`code: 'serveur'`) ;
    - 401 sans rafraîchissement possible : « Votre session a expiré : reconnectez-vous. » (`code: 'session_expiree'`).
  - Une 400 garde `detail` et `code` du corps.
- `class CoffreJetons`, construit avec `CoffreJetons([FlutterSecureStorage? stockage])`. Clés : `bibliotheque_uddm.access`, `.refresh`, `.lecteur` (JSON de `Lecteur`), `.verificateur`, `.verificateur_le` (ISO 8601).
  - `Future<String?> acces()`, `Future<String?> rafraichissement()` ;
  - `Future<void> enregistrer({required String acces, required String rafraichissement, Lecteur? lecteur})` (sans `lecteur`, garde l'ancien) ;
  - `Future<Lecteur?> lecteur()` ;
  - `Future<void> poserVerificateur(String v, DateTime le)`, `Future<(String, DateTime)?> verificateur()`, `Future<void> oublierVerificateur()` ;
  - `Future<void> effacer()` : efface **seulement** les clés `bibliotheque_uddm.*`.
- `String nouveauVerificateur([Random? alea])` : 64 caractères de `[A-Za-z0-9-._~]`, `Random.secure()` par défaut.
- `String defiS256(String verificateur)` : base64url de sha256, sans `=` (43 caractères).
- `abstract interface class ClientBibliotheque`, une méthode par route de `docs/api-v1.md` (hors services) :
  - `Future<(String acces, String rafraichissement, Lecteur lecteur)> echanger(String code, String verificateur)`, puis `Future<void> deconnecter()` ;
  - `Future<PageNotices> rechercher({String q = '', String? type, bool disponible = false, bool numerique = false, int page = 1})` ;
  - `Future<Notice> notice(int id)`, `Future<Acces> acces(int ressourceId)` ;
  - `Future<Compte> moi()`, `Future<Pret> renouveler(int pretId)` ;
  - `Future<Reservation> reserver(int noticeId)`, `Future<Reservation> annulerReservation(int id)` ;
  - `Future<Uint8List> telecharger(String urlSignee)`.
- `class ClientBibliothequeDio implements ClientBibliotheque`, construit avec `ClientBibliothequeDio({required Uri api, required CoffreJetons coffre, Dio? dio, void Function()? surSessionExpiree})`.
  - `api` se termine par `/api/v1/`. Délais : connexion 10 s, réception 30 s, et 120 s pour `telecharger`.
  - Intercepteur (`QueuedInterceptor`) :
    - pose `Authorization: Bearer` quand un accès est stocké ;
    - sur 401 d'une route autre que `auth/*` : **un** `POST auth/rafraichir/` (dio sans intercepteur), enregistre le nouvel accès, rejoue une fois ;
    - si le rafraîchissement répond 401 : `coffre.effacer()`, `surSessionExpiree?.call()`, puis `ErreurBibliotheque(session_expiree)`.
  - `deconnecter()` : poste le `refresh` à `auth/deconnexion/`, ignore toute erreur, puis `coffre.effacer()` dans tous les cas.
  - `telecharger` : une instance de Dio **séparée**, sans intercepteur ni en-tête d'authentification ni `LogInterceptor`, `responseType: bytes`.

- [ ] **Step 1 : tests.**
  - `pkce_test` : longueur 64 et alphabet ; défi du vecteur de la RFC 7636 (annexe B) : vérificateur `dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk` → `E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM`.
  - `coffre_test` (`FlutterSecureStorage.setMockInitialValues({'jeton_hote': 'x'})`) :
    - enregistrer, puis relire ;
    - `effacer()` laisse `jeton_hote` intact ;
    - aller-retour du vérificateur avec sa date.
  - `client_dio_test` :
    - `test_bearer_pose` ;
    - `test_400_garde_detail_et_code` (corps de `erreur_400.json`) ;
    - `test_404_message_fixe` ;
    - `test_erreur_reseau_traduite` (l'adaptateur lève `DioException.connectionError`) ;
    - `test_rafraichit_une_fois_pour_plusieurs_requetes` : deux `moi()` lancés ensemble, l'accès expiré renvoie 401, puis rejeu en 200 ; l'adaptateur doit voir **exactement un** `auth/rafraichir/` et deux `moi/` rejoués avec le nouvel accès ;
    - `test_rafraichissement_refuse_deconnecte` : le coffre est vidé, le rappel appelé une fois, l'erreur porte `session_expiree`, et aucune boucle (un seul `rafraichir`) ;
    - `test_telecharger_sans_authentification` : la requête du fichier n'a pas d'en-tête `Authorization` ;
    - `test_rechercher_parametres` : `q`, `type`, `disponible=1`, `numerique=1`, `page` sont dans l'URL ; les filtres faux ou vides sont absents.
- [ ] **Step 2 : RED** — `flutter test test/pkce_test.dart test/coffre_test.dart test/client_dio_test.dart`.
  - Expected : échec de compilation (symboles absents).
- [ ] **Step 3 : implémenter.** Puis, Expected : tous les tests passent et `flutter analyze` est propre.
- [ ] **Step 4 : commit.** `feat(mobile): client de l'API v1, jetons rangés à part et rafraîchissement unique`

### Task 3 : Hôte, session et connexion par le courtier

**Files :**
- Create : `lib/src/hote.dart`, `lib/src/auth/session.dart`, `lib/src/fournisseurs.dart` (fournisseurs du client et de la session), `lib/src/ecrans/connexion_ecran.dart`.
- Tests : `test/session_test.dart`, `test/connexion_ecran_test.dart`.

**Interfaces — Produces :**
- `class HoteBibliotheque`, avec les champs :
  - `Uri api` (base `…/api/v1/`) ;
  - `Uri site` (base du site, pour `/auth/mobile/…`) ;
  - `String app` (`etudiant` | `agent`) et `String fournisseur` (`escolarite` | `ent`), selon la table de `docs/api-v1.md` ;
  - `Future<void> Function(Uri) ouvrirNavigateur` ;
  - `void Function(BuildContext, String chemin) naviguer` ;
  - `String prefixe` (défaut `/bibliotheque`) ;
  - `ClientBibliotheque? client` (si fourni, il remplace `ClientBibliothequeDio`, pour le mode factice).
- `final hoteProvider = Provider<HoteBibliotheque>((_) => throw StateError('BibliothequeScope absent'))`.
- `class BibliothequeScope extends StatelessWidget` (`hote`, `child`) : un `ProviderScope` imbriqué qui surcharge `hoteProvider`. Les hôtes l'enveloppent autour de chaque écran du paquet.
- `final coffreProvider`, `final clientProvider` : le `hote.client`, sinon un `ClientBibliothequeDio(api: hote.api, coffre: …, surSessionExpiree: () => ref.invalidate(sessionProvider))`.
- `class SessionNotifier extends AsyncNotifier<Lecteur?>`, avec `sessionProvider` :
  - `build()` lit `coffre.lecteur()` si un rafraîchissement est stocké ;
  - `Future<void> demarrer()` :
    - tire un vérificateur et le **stocke avec l'heure** ;
    - ouvre `site/auth/mobile/{fournisseur}/?app=…&code_challenge=…&code_challenge_method=S256` par `hote.ouvrirNavigateur` ;
  - `Future<void> terminer(Map<String, String> parametres)` (requête du lien de retour) :
    - `erreur` présent → état `AsyncError(ErreurBibliotheque(parametres['message'] ?? « La connexion a échoué. », code: erreur))` ;
    - `code` présent → relit le vérificateur stocké : absent ou plus vieux que **10 min**, erreur « La connexion a expiré : recommencez. » (`code: 'verificateur_absent'`) ; sinon `echanger`, enregistre les jetons et le lecteur, oublie le vérificateur et passe l'état au `Lecteur` ;
    - un `code_invalide` du serveur s'affiche « Ce lien de connexion n'est plus valable : recommencez. » ;
  - `Future<void> deconnecter()` → `client.deconnecter()` puis état `null`.
- `ConnexionEcran({Map<String, String> parametres = const {}})` :
  - non vide → appelle `terminer` une fois (`initState`, après la première image) ;
  - affiche « Connectez-vous avec votre compte {eScolarité | ENT UDDM} », le bouton « Se connecter », les erreurs et un indicateur pendant l'échange ;
  - connecté → `hote.naviguer(context, '${prefixe}/compte')`.

- [ ] **Step 1 : tests `session_test`** (`ProviderContainer`, client et coffre factices, `ouvrirNavigateur` qui capture l'`Uri`).
  - `test_demarrer_ouvre_le_courtier` : chemin `/auth/mobile/escolarite/`, `app=etudiant`, défi de 43 caractères égal à `defiS256(vérificateur stocké)`, méthode `S256`.
  - `test_terminer_relit_le_verificateur_stocke` : on crée un **nouveau** conteneur après `demarrer` (app tuée), puis `terminer({'code': 'abc'})` → le client a reçu le vérificateur stocké ; état = `Lecteur` ; vérificateur oublié.
  - `test_retour_sans_verificateur` et `test_verificateur_perime` (11 min, horloge injectée par un paramètre `DateTime Function() maintenant` du notifier, exposée par un `Provider` surchargeable) : erreur avec le message fixe, aucun appel à `echanger`.
  - `test_retour_en_erreur_affiche_le_message` : `{'erreur': 'compte_ferme', 'message': 'Compte fermé.'}`.
  - `test_deconnecter_vide_le_coffre`.
- [ ] **Step 2 : tests `connexion_ecran_test`** (widget) :
  - le bouton appelle `ouvrirNavigateur` ;
  - avec `parametres: {'erreur': 'annule', 'message': 'Connexion annulée.'}`, le texte s'affiche ;
  - `meetsGuideline` × 3.
- [ ] **Step 3 : RED** (`flutter test test/session_test.dart test/connexion_ecran_test.dart`), implémenter, puis GREEN et `flutter analyze` propre.
- [ ] **Step 4 : commit.** `feat(mobile): connexion par le courtier, vérificateur PKCE conservé si l'app est tuée`

### Task 4 : Recherche et notice (avec réservation)

**Files :**
- Create :
  - `lib/src/ecrans/recherche_ecran.dart`, `lib/src/ecrans/notice_ecran.dart` ;
  - `lib/src/widgets/etat_erreur.dart` (`EtatErreur(erreur, {VoidCallback? reessayer})` : message de `ErreurBibliotheque`, sinon « Une erreur inattendue est survenue. », bouton « Réessayer ») ;
  - `lib/src/widgets/carte_notice.dart` ;
  - `lib/src/widgets/bouton_action.dart` (`BoutonAction(libelle, Future<void> Function() action)` : désactivé et indicateur pendant l'`await`, `SnackBar` du message en cas d'`ErreurBibliotheque`).
- Modify : `lib/src/fournisseurs.dart` :
  - `rechercheProvider` (`AutoDisposeNotifier` : critères, pages cumulées, `chargerSuite()`, `relancer()`) ;
  - `noticeProvider` (`FutureProvider.autoDispose.family<Notice, int>`).
- Tests : `test/recherche_ecran_test.dart`, `test/notice_ecran_test.dart`.
  - Ils utilisent un double de test `test/support/client_test.dart` (`ClientTest implements ClientBibliotheque`) : réponses tirées des fixtures, surchargeables par méthode, appels enregistrés. Il est réutilisé par les Tâches 5 et 6.
  - Ce double est distinct du client factice de démonstration de la Tâche 7.

**Comportement :**
- **Recherche** :
  - champ « Titre, auteur, sujet… » (`TextInputAction.search`) ;
  - filtres en `FilterChip` : « Disponible », « En ligne », et le type (menu : Tous, Livre, Mémoire, Thèse, Cours, Revue, Article, Rapport) ;
  - liste de `CarteNotice` : titre, auteurs, année si présente, « {n} disponible(s) sur {m} » ou « Document en ligne » ;
  - « Afficher plus » en bas tant que `aSuivante` ;
  - « Aucun résultat. » quand la liste est vide ; un appui ouvre `hote.naviguer('$prefixe/notice/$id')`.
- **Notice** :
  - titre, sous-titre, auteurs, éditeur et année, sujets, résumé ;
  - « Disponibilité » : une ligne par site ;
  - « Documents en ligne » : « Lire » pour un `lisible`, qui navigue vers `'$prefixe/lire/$id'`, sinon la `raison` ;
  - bloc de réservation :
    - `reservation == null` → « Connectez-vous pour réserver » (navigue vers `'$prefixe/connexion'`) ;
    - `reservee` → « Réservé — rang {rang} », ou « Mis de côté à {site} jusqu'au {expire_le} » ;
    - `peutReserver` → `BoutonAction('Réserver')`, puis `ref.invalidate(noticeProvider(id))` ;
    - sinon `motif` s'il existe.

- [ ] **Step 1 : tests.**
  - `test_recherche_affiche_les_resultats` (fixture `catalogue.json`).
  - `test_filtres_transmis` : cocher « Disponible » → le client reçoit `disponible: true`.
  - `test_afficher_plus_charge_la_page_2`.
  - `test_recherche_hors_ligne_propose_reessayer` : le client lève une erreur `reseau`, le message s'affiche ; « Réessayer » relance et affiche les résultats.
  - `test_notice_anonyme_invite_a_se_connecter` (`notice_anonyme.json`).
  - `test_notice_ressource_non_lisible_affiche_la_raison`.
  - `test_double_appui_reserve_une_fois` : le client renvoie un `Completer` non résolu ; deux `tap` → un seul appel ; le bouton est désactivé (`onPressed == null`).
  - `test_refus_de_reservation_affiche_le_detail` (le `detail` de la 400 dans la `SnackBar`).
  - `meetsGuideline` × 3 sur chaque écran.
- [ ] **Step 2 : RED, implémenter, GREEN.** `flutter test`, `flutter analyze` propres.
- [ ] **Step 3 : commit.** `feat(mobile): recherche dans le catalogue, notice et réservation`

### Task 5 : Mon compte

**Files :**
- Create : `lib/src/ecrans/compte_ecran.dart`.
- Modify : `fournisseurs.dart` (`compteProvider`, `FutureProvider.autoDispose<Compte>`).
- Test : `test/compte_ecran_test.dart`.

**Comportement :**
- Sans session → `ConnexionEcran` en place de l'écran.
- En tête : `motifRefus` dans une bannière (`MaterialBanner` sans action, ou `Card` à fond `colorScheme.errorContainer`) ; « Suspendu jusqu'au … » s'il y a lieu.
- « Mes prêts ({n}/{max}) » : titre, site, « À rendre le {échéance} » ou « En retard de {n} jour(s) » (en `colorScheme.error` **et** par le texte), puis `BoutonAction('Renouveler')` si `renouvelable`.
- « Mes réservations » : statut en clair (« En attente — rang 2 » / « À retirer à {site} avant le {date} »), et `BoutonAction('Annuler')` derrière une boîte de confirmation « Annuler cette réservation ? ».
- « Historique » : les prêts rendus, « Rendu le … » ou « Déclaré perdu ».
- Icône « Se déconnecter » (`tooltip`) → `session.deconnecter()`.
- `RefreshIndicator` pour tirer et recharger.

- [ ] **Step 1 : tests.**
  - `test_compte_affiche_prets_reservations_historique` (`moi.json`).
  - `test_compte_vide_affiche_le_motif` (`moi_vide.json` : « Aucun prêt en cours. », motif visible).
  - `test_retard_dit_en_texte` (fixture modifiée en mémoire : `jours_de_retard: 3` → « En retard de 3 jours »).
  - `test_renouveler_recharge_le_compte`.
  - `test_double_appui_renouvelle_une_fois`.
  - `test_annuler_demande_confirmation` : « Non » → aucun appel ; « Oui » → un appel.
  - `test_sans_session_montre_la_connexion`.
  - `meetsGuideline` × 3.
- [ ] **Step 2 : RED, implémenter, GREEN.**
- [ ] **Step 3 : commit.** `feat(mobile): mon compte — prêts, renouvellement, réservations et historique`

### Task 6 : Liseuse et routes

**Files :**
- Create : `lib/src/ecrans/liseuse_ecran.dart`, `lib/src/routes.dart`.
- Modify : `lib/bibliotheque_uddm.dart` (exports définitifs).
- Tests : `test/liseuse_ecran_test.dart`, `test/routes_test.dart`.

**Interfaces — Produces :**
- `typedef AfficheurPdf = Widget Function(BuildContext, Uint8List octets)`. Par défaut `afficheurPdfx` : `PdfViewPinch` sur `PdfControllerPinch(document: PdfDocument.openData(octets))`, avec « Page n sur m » en `Semantics(liveRegion: true)`. Il est injectable par `afficheurPdfProvider`, parce que pdfx exige la plate-forme et qu'un test de widget ne peut pas le rendre.
- `LiseuseEcran({required int ressourceId})`, à chaque ouverture :
  - `client.acces(id)` (jamais mis en cache) ;
  - `PDF` → `telecharger(url)` **en mémoire** (aucun fichier écrit), puis afficheur ; titre = libellé de la ressource si connu, sinon « Document » ;
  - `LIEN`, ou `EPUB` téléchargeable → `hote.ouvrirNavigateur(Uri.parse(url))`, puis retour (`Navigator.maybePop`) ;
  - `EPUB` non téléchargeable → « Ce document ne se lit pas sur mobile. » (le contrat ne le sert pas) ;
  - 404 → `EtatErreur` (« Ce document n'est pas disponible. »), sans « Réessayer ».
- `class RouteBibliotheque { final String chemin; final Widget Function(BuildContext, Map<String, String> parametres, Map<String, String> requete) construire; }`.
- `List<RouteBibliotheque> routesBibliotheque({String prefixe = '/bibliotheque'})`, chemins au format go_router :

| Chemin | Écran | Paramètre lu |
|---|---|---|
| `prefixe` | recherche | — |
| `$prefixe/notice/:id` | notice | `id` |
| `$prefixe/lire/:id` | liseuse | `id` |
| `$prefixe/compte` | compte | — |
| `$prefixe/connexion` | connexion | la requête est passée telle quelle à `ConnexionEcran(parametres:)` |

  Chaque écran est enveloppé dans `BibliothequeScope` par l'hôte, pas par la route : un seul scope au-dessus du `Navigator`/`ShellRoute`, indiqué dans le README.
- `RouteBibliotheque? trouverRoute(List<RouteBibliotheque>, String chemin)` + `Map<String, String> extraireParametres(String motif, String chemin)`, pour l'app démo (Navigator) et les tests.

- [ ] **Step 1 : tests.**
  - `test_pdf_affiche_les_octets` : l'afficheur factice reçoit les octets du client ; le client a reçu `acces` puis `telecharger` avec l'URL signée.
  - `test_reouvrir_redemande_acces` : deux ouvertures → deux appels à `acces`.
  - `test_lien_ouvre_le_navigateur`.
  - `test_epub_non_telechargeable`.
  - `test_document_absent`.
  - `routes_test` : cinq routes ; `extraireParametres('/bibliotheque/notice/:id', '/bibliotheque/notice/12') == {'id': '12'}` ; un préfixe personnalisé est respecté.
- [ ] **Step 2 : RED, implémenter, GREEN.**
- [ ] **Step 3 : commit.** `feat(mobile): liseuse PDF en mémoire et description des routes pour les apps hôtes`

### Task 7 : Client factice, app démo, documentation

**Files :**
- Create / complete :
  - `lib/src/api/client_factice.dart` : `ClientBibliothequeFactice`, données en mémoire construites depuis des constantes Dart. Il contient :
    - 8 notices, dont une en arabe et une sans exemplaire disponible mais réservable ;
    - un PDF minimal embarqué en octets constants (une page « Document de démonstration ») ;
    - un lecteur `Aïcha Issa` ;
    - un délai simulé réglable (`Duration latence`, 300 ms par défaut, `Duration.zero` en test) ;
    - des refus réalistes (réserver deux fois → `deja_reservee`).
    - Il est exporté, pour que les hôtes s'en servent en test (lot 7b).
  - `example/` (`flutter create example`) :
    - `MaterialApp` au thème UDDM (`ColorScheme.fromSeed(seedColor: Color(0xFF071F3B))`), locale `fr` ;
    - un `BibliothequeScope` au-dessus du `Navigator` ;
    - `onGenerateRoute` via `trouverRoute` ;
    - `const bool.fromEnvironment('MOCK_MODE', defaultValue: true)` : vrai → client factice, et `ouvrirNavigateur` simule le retour du courtier en appelant `naviguer('/bibliotheque/connexion?code=demo')` ; faux → `ClientBibliothequeDio` sur `--dart-define=API=http://10.0.2.2:8000` ;
    - test `example/test/demo_test.dart` : un parcours complet en factice (rechercher « niger » → notice → réserver → compte → la réservation y figure).
  - `mobile_module/README.md` : intégration pour le lot 7b, avec les exemples de code go_router 12 et 14 :
    - dépendance `path`/`git` ;
    - `BibliothequeScope` ;
    - déclaration des routes avec `routesBibliotheque()` ;
    - schéma de lien profond Android (`intent-filter`) et iOS (`CFBundleURLSchemes`) pour `uddmescolarite://bibliotheque/connexion` et `sysuddm://bibliotheque/connexion` ;
    - le retour du courtier arrive sur go_router en `/connexion?…` (l'hôte du schéma est retiré) : l'hôte le redirige vers `$prefixe/connexion` en gardant la requête ;
    - `ouvrirNavigateur` de l'app étudiante passe d'abord par `get_web_login_link` (conception).
- Modify : `CLAUDE.md`, section « Paquet mobile (`mobile_module/`, lot 7) » : commandes, test de contrat, règle « une route nouvelle de l'API → fixture + modèle + `ClientBibliotheque` + factice ».

- [ ] **Step 1 : tests.**
  - `test/client_factice_test.dart` : il respecte les mêmes codes d'erreur que l'API (`deja_reservee`, `renouvellements_epuises`) ; `rechercher(q: 'niger')` trouve sans accents ni casse.
  - `example/test/demo_test.dart` (parcours ci-dessus).
- [ ] **Step 2 : RED, implémenter, GREEN.**
  - `flutter test` dans `mobile_module/` puis dans `example/`, et `flutter analyze` dans les deux.
  - Lancement manuel : `cd example && flutter run -d linux --dart-define=MOCK_MODE=true`. Le bureau Linux suffit pour tout sauf la liseuse (pdfx n'a pas de version Linux) : on le note dans le registre, et la liseuse est vérifiée sur un émulateur Android si disponible, sinon par ses tests de widget.
- [ ] **Step 3 : commit.** `feat(mobile): client factice, app démo et guide d'intégration pour les apps hôtes`

---

## Hors de ce plan

- L'intégration dans `Apps/mobile` et `SysUDDM/mobile` (lot 7b), et le schéma de lien profond déclaré dans chaque app.
- La lecture EPUB, le téléchargement hors ligne, les notifications push d'une mise de côté (l'e-mail existe).
- Les suggestions d'achat et le dépôt de mémoires depuis le mobile (web seulement).
