# bibliotheque_uddm

Écrans Bibliothèque de l'UDDM, écrits une fois et intégrés à l'app étudiante (`Apps/mobile`) et à l'app agent
(`SysUDDM/mobile_agent`) : connexion par le courtier, recherche, notice, réservation, mon compte, lecture PDF.
Contrat avec le backend : `../docs/api-v1.md`.

## Développer

```bash
flutter pub get --offline
flutter analyze && flutter test
cd example && flutter test && flutter run      # app démo, mode factice
```

Les fixtures `test/fixtures/*.json` sont comparées aux réponses réelles de l'API par
`backend/apps/api/tests/test_contrat_mobile.py` : une forme JSON qui change d'un seul côté fait échouer un test.

## Intégrer dans une app hôte (lot 7b)

### 1. Dépendance

```yaml
dependencies:
  bibliotheque_uddm:
    git:
      url: <dépôt de la bibliothèque>
      path: mobile_module
```

Le paquet ne dépend ni de Riverpod, ni de go_router, ni d'url_launcher : chaque app garde les siens (l'app étudiante
est en Riverpod 2, l'app agent en Riverpod 3). Il demande dio ^5.4, flutter_secure_storage de 9 à 11 et pdfx ^2.11
(lecture PDF : Android et iOS ; `minSdkVersion` 21). Son état (lecteur connecté) est un `SessionBibliotheque`
(`ChangeNotifier`) que `BibliothequeScope` crée une fois et met à disposition des écrans.

### 2. `HoteBibliotheque` et `BibliothequeScope`

Placer **un** `BibliothequeScope` au-dessus du `Navigator` (ou de la `ShellRoute`) qui porte les écrans du paquet :

```dart
final hote = HoteBibliotheque(
  api: Uri.parse('https://bibliotheque.uddm.edu.ne/api/v1/'),
  site: Uri.parse('https://bibliotheque.uddm.edu.ne'),
  app: 'etudiant',                // 'agent' dans SysUDDM
  fournisseur: 'escolarite',      // 'ent' dans SysUDDM
  ouvrirNavigateur: (uri) => launchUrl(uri, mode: LaunchMode.externalApplication),
  naviguer: (context, chemin) => context.push(chemin),
  stockage: stockageDeLHote,      // le même FlutterSecureStorage, avec les mêmes options
);

MaterialApp.router(
  routerConfig: routeur,
  builder: (context, enfant) => BibliothequeScope(hote: hote, identite: matriculeDeLHote, child: enfant!),
);
```

- **App étudiante** : fournir `ouvrirConnexion: (courtier, defi) async { … }`. Elle appelle `get_web_login_link` avec
  `suite: 'bibliotheque_mobile'` et `code_challenge: defi` (lot 21 de l'eScolarité), puis ouvre le lien obtenu. Ce lien
  ouvre la session eScolarité dans le navigateur, puis mène au courtier avec ce même défi : aucun second mot de passe.
  En cas d'échec (réseau, service fermé), ouvrir `courtier` : l'étudiant saisit alors son mot de passe eScolarité. Si
  `ouvrirConnexion` lève une exception, l'écran affiche « Impossible d'ouvrir la connexion. ».
- **App agent** : l'agent saisit son mot de passe ENT dans le navigateur (SysUDDM n'a pas de lien de connexion à usage
  unique).
- `maintenant` (horloge) et `afficheurPdf` (pdfx par défaut, qui exige Android ou iOS) se remplacent en test.
- Le jeton de la bibliothèque est rangé à part (clés `bibliotheque_uddm.*` de flutter_secure_storage) : il n'écrase ni
  ne lit celui de l'app hôte.
- **`stockage` est obligatoire dès que l'hôte règle des options** : l'app étudiante ouvre flutter_secure_storage avec
  `AndroidOptions(encryptedSharedPreferences: true)`. Sur Android, ce mode migre vers lui toutes les clés écrites dans
  le mode par défaut, que le paquet ne retrouverait plus : session perdue, et « La connexion a expiré » au retour du
  courtier. Passer l'instance de l'hôte (SysUDDM, en mode par défaut, peut l'omettre).
- **Déconnexion de l'app** : appeler `await deconnecterBibliotheque(hote)` dans la déconnexion de l'hôte. Sinon, sur un
  téléphone partagé, le lecteur suivant hériterait du compte bibliothèque (prêts, réservations) du précédent.
  Ne pas effacer les clés `bibliotheque_uddm.*` avant cet appel (un `deleteAll()` de l'hôte, par exemple) : le paquet
  y lit le jeton qu'il met en liste noire sur le serveur, puis les efface lui-même.
- **`identite`** (de `BibliothequeScope`) : le matricule du compte connecté dans l'hôte, `null` tant que personne ne
  l'est et en mode factice. Un lecteur de la bibliothèque d'un autre matricule (casse et espaces ignorés) est
  déconnecté, avec le message « La bibliothèque était ouverte sous un autre compte… ». Cela couvre ce que
  `deconnecterBibliotheque` ne voit pas : session de l'hôte expirée pendant que l'app était fermée, ou navigateur
  resté connecté au compte d'un autre.
- **`apresConnexion(context)`** : le lien de retour du courtier remplace la pile de navigation de l'hôte et, au
  démarrage à froid, saute son écran de démarrage. Une fois le lecteur connecté, le paquet appelle ce rappel au lieu
  de naviguer lui-même. L'hôte y rebâtit sa pile, par exemple `context.go('/accueil')` puis
  `context.push('/bibliotheque/compte')`, en passant par sa restauration de session si elle n'a pas eu lieu. Sans ce
  rappel, le paquet revient à l'écran précédent, sinon ouvre « Mon compte ».

### 3. Routes

`routesBibliotheque()` décrit les cinq écrans (`/bibliotheque`, `/notice/:id`, `/lire/:id`, `/compte`, `/connexion`) ;
l'app les déclare avec sa version de go_router (12 et 14 ont la même forme ici) :

```dart
for (final r in routesBibliotheque())
  GoRoute(
    path: r.chemin,
    builder: (context, etat) => r.construire(context, etat.pathParameters, etat.uri.queryParameters),
  ),
```

(go_router 12 : `etat.uri` existe depuis la 10 ; `etat.pathParameters` aussi.)

### 4. Retour du courtier (lien profond)

Le courtier renvoie le navigateur vers `uddmescolarite://uddm/bibliotheque/connexion?code=…` (étudiant) ou
`sysuddm://uddm/bibliotheque/connexion?code=…` (agent), ou `…?erreur=…&message=…`.

- **Android** (`AndroidManifest.xml`, activité principale) :

  ```xml
  <meta-data android:name="flutter_deeplinking_enabled" android:value="true" />
  <intent-filter>
    <action android:name="android.intent.action.VIEW" />
    <category android:name="android.intent.category.DEFAULT" />
    <category android:name="android.intent.category.BROWSABLE" />
    <data android:scheme="uddmescolarite" android:host="uddm" android:pathPrefix="/bibliotheque/connexion" />
  </intent-filter>
  ```

- **iOS** (`Info.plist`) : `CFBundleURLTypes` → `CFBundleURLSchemes` = `uddmescolarite` (ou `sysuddm`), et
  `FlutterDeepLinkingEnabled` = `YES`.
- go_router retire l'hôte du schéma (`uddm`) et reçoit `/bibliotheque/connexion?…` : **c'est directement la route du
  paquet**, aucune redirection n'est à écrire. Le chemin ne heurte pas `/connexion`, l'écran de connexion de l'app agent.
- **Cette route passe avant toute garde de l'hôte.** Les deux apps ont une redirection globale (authentification,
  présentation, candidature) : y laisser passer `/bibliotheque/connexion` **en tête**, même pendant la restauration de
  la session de l'hôte ou sans utilisateur connecté. Au démarrage à froid (l'app avait été tuée pendant la connexion,
  cas courant sur Android), le lien arrive pendant que l'app charge encore sa session ; un renvoi vers la connexion de
  l'hôte ou l'accueil perdrait le code. L'écran du paquet ne dépend pas de l'authentification de l'hôte.
- Le code du courtier vit 60 s : la redirection ne doit pas attendre une action du lecteur.

L'écran de connexion échange le code (vérificateur PKCE relu dans le stockage : l'app peut avoir été tuée pendant la
connexion), puis revient à l'écran d'où l'on venait, ou ouvre « Mon compte ».

### 5. Tests de l'app hôte

`ClientBibliothequeFactice` (exporté) remplace le réseau : `HoteBibliotheque(client: ClientBibliothequeFactice(latence: Duration.zero), …)`.
