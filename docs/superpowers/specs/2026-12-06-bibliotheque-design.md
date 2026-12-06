# Bibliothèque numérique UDDM — conception (approuvée le 06/12/2026)

## Contexte

L'UDDM n'a aujourd'hui qu'une bibliothèque tenue sur **registres papier** (aucune donnée à reprendre). On veut un
**catalogue unique** mêlant ouvrages papier empruntables et documents numériques consultables en ligne, servi par une
**application web Django** et des **écrans natifs dans les deux apps mobiles existantes** (étudiante et agent), pour les **étudiants** et le **personnel** ;
les lecteurs extérieurs viendront plus tard (modalités à définir — le modèle doit l'admettre sans refonte).

Ce qui existe déjà et fixe le cadre :
- **eScolarité, lot 18** (`Apps/livraison_backend_2026-2027_lot18_fss_tranches_bibliotheque/README.md`, préparé
  01/12/2026, non déployé) : l'eScolarité devient **fournisseur d'identité OIDC des étudiants** pour un projet séparé
  `bibliotheque.uddm.edu.ne`. Points `oidc/configuration|autoriser|jeton|userinfo|deconnexion`, PKCE S256 obligatoire,
  jeton opaque 5 min. Revendications : `sub` = matricule, nom, e-mail (institutionnel d'abord),
  `uddm` = {entité, section, cycle, année, `inscrit_annee_courante`}. Client créé par
  `php outils/client_oidc.php creer bibliotheque … --retour=…` (adresse de retour comparée à l'identique).
- **SysUDDM, app `sso`** (`SysUDDM/backend/apps/sso/`) : même conception pour le **personnel** — `sub` = matricule,
  nom, corps, grade, `est_enseignant`, entité, e-mail, `fonctions` ; client créé par `manage.py client_sso creer`.
- **Conventions SysUDDM** à reprendre : Django + DRF, MariaDB, réglages en paquet `settings/base|dev|prod|test`
  choisis par `DJANGO_ENV`, déploiement o2switch (`SysUDDM/docs/deploiement-o2switch.md`), cron plutôt que Celery,
  PDF par reportlab, journalisation qui ne lève jamais, « un rôle ne confère jamais un pouvoir ».

## Approches (choix faits)

| Question | Retenu | Écarté |
|---|---|---|
| Nature | Catalogue unique papier + numérique (**choix de l'utilisateur**) | papier seul / numérique seul |
| Backend | Projet Django autonome dans `bibliotheque/` | app dans SysUDDM : les étudiants n'y ont pas de compte, contredit le lot 18 |
| Connexion étudiants | OIDC eScolarité (**choix de l'utilisateur**) | matricule vérifié en base, inscription au guichet |
| Mobile | **Écrans natifs dans les deux apps existantes** — app étudiante (`Apps/mobile`) et app agent (`SysUDDM/mobile_agent`) — via un **paquet Flutter partagé** (**choix de l'utilisateur**, revenu sur l'app dédiée : adoption, apps déjà installées et connectées) | app dédiée (une installation de plus) ; simple entrée vers le web |

## Objectifs / non-objectifs

- **Objectifs** : catalogue et recherche ; prêts/retours/réservations au guichet et suivi par le lecteur ; consultation
  contrôlée des documents numériques ; app mobile ; saisie rapide du fonds papier existant.
- **Non-objectifs (v1)** : lecteurs extérieurs (inscription, paiement), import depuis un autre SIGB, amendes en argent,
  moissonnage OAI-PMH, prêt entre bibliothèques.
- **Anti-objectifs** : un fichier protégé téléchargeable par un anonyme ; deux comptes fusionnés parce qu'ils partagent
  un matricule ; un bibliothécaire désigné par son seul rôle SysUDDM.

## Conception

### Identité et comptes  *(app `comptes`)*
- `Lecteur` (modèle utilisateur, `AUTH_USER_MODEL`) identifié par **(`fournisseur`, `sub`)**, unicité composée.
  `fournisseur` ∈ `ESCOLARITE`, `ENT`, `LOCAL` (comptes locaux : superutilisateur d'amorçage, plus tard extérieurs).
  Jamais d'identification par matricule seul — les deux fournisseurs l'emploient comme `sub`.
- `categorie` dérivée à chaque connexion : `ETUDIANT`, `ENSEIGNANT` (`est_enseignant`), `PAT`, plus tard `EXTERIEUR`.
  Attributs rafraîchis depuis `userinfo` à chaque connexion (nom, e-mail, entité, section/cycle, inscrit année courante).
- **Client OIDC multi-fournisseurs** via **Authlib** (PKCE S256, `state`, `nonce`), un registre par fournisseur dans les
  réglages (`OIDC_FOURNISSEURS`). Le backend est le seul client confidentiel déclaré chez chaque fournisseur.
- **Mobile — le backend sert de courtier** *(mon choix)* : l'app hôte ouvre `/auth/mobile/<fournisseur>/?app=<hote>`
  dans le navigateur système ; à la fin du flux OIDC le backend redirige vers le schéma **déclaré** de l'app hôte
  (liste blanche `APPS_MOBILES`, ex. `uddmescolarite://uddm/bibliotheque/connexion?code=…`, comparé à l'identique) avec un
  code 60 s à usage unique ; l'app l'échange contre un couple JWT bibliothèque (SimpleJWT) sur
  `/api/v1/auth/echange/`. Aucune app publique à déclarer chez l'eScolarité ni chez l'ENT.
  **Sans ressaisie du mot de passe** : côté étudiant, l'app appelle `get_web_login_link` avec `suite=bibliotheque_mobile`
  et son défi PKCE (lot 21 de l'eScolarité). Le lien ouvre la session eScolarité dans le navigateur, puis renvoie au
  courtier avec ce défi, et l'OIDC trouve la session ouverte. Côté agent, **SysUDDM n'a pas d'équivalent** : l'agent
  saisit une fois son mot de passe ENT dans le navigateur, sauf à ajouter à SysUDDM un lien de connexion à usage unique
  (petit lot SysUDDM, optionnel, à décider). Retour vers l'app : `<schéma>://uddm/bibliotheque/connexion` ; go_router
  retire l'hôte et reçoit directement la route du paquet (lot 7b).
- **Droits du personnel de la bibliothèque octroyés localement** (`Habilitation` : `bibliothecaire`, `admin_bu`) par un
  `admin_bu` ; aucune fonction SysUDDM ne les confère. Commande `manage.py amorcer_admin` pour le premier compte.
- Étudiant non inscrit à l'année courante : se connecte, consulte le catalogue, **ne peut ni emprunter ni réserver**.

### Catalogue  *(app `catalogue`)*
- `Notice` (titre, sous-titre, auteurs via `Auteur` M2M ordonné, éditeur, année, ISBN/ISSN, langue, `type_document`
  : livre, mémoire, thèse, cours, revue, article, rapport), `Sujet` (mots-clés), `cote` (Dewey simplifiée), résumé,
  couverture.
- `Exemplaire` (papier) : `code_barres` unique, `site` (BU centrale + bibliothèques de faculté via `Site`), cote,
  état, statut (`DISPONIBLE`, `PRETE`, `RESERVE`, `EN_REPARATION`, `PERDU`, `RETIRE`).
- `RessourceNumerique` (fichier PDF/EPUB ou lien) liée à une notice, avec :
  - `visibilite` : `PUBLIC` | `COMMUNAUTE` (tout lecteur connecté) | `RESTREINT` (catégories cochées) *(mon choix)* ;
  - `mode` : `LECTURE_SEULE` (lecture en ligne, pas de téléchargement) | `TELECHARGEABLE`.
  - **Une seule règle de lecture** `selectors.peut_lire(lecteur, ressource)`, partagée par la page, l'API et la vue de
    fichier. Fichiers **hors `/media/` public**, servis par une vue qui applique cette règle ; même réponse pour
    « absent » et « refusé » (patron `enseignement` de SysUDDM).
- **Saisie rapide** : formulaire notice + N exemplaires d'un coup (codes-barres générés en série), import Excel de
  notices (openpyxl), **planches d'étiquettes code-barres en PDF** (reportlab, sans dépendance de plus).
- Recherche : MariaDB FULLTEXT sur titre/auteurs/sujets/résumé + filtres (type, année, site, disponibilité, numérique).

### Circulation  *(app `circulation`)*
- `RegleCirculation` par catégorie de lecteur et type de document *(valeurs par défaut proposées, réglables par
  l'`admin_bu`)* : étudiant 3 documents / 14 j / 1 renouvellement ; personnel 5 / 30 j / 2.
- `Pret` (exemplaire, lecteur, dates, retour, renouvellements), `Reservation` (sur une notice, file d'attente FIFO,
  notifiée au retour d'un exemplaire, expire 3 j après mise de côté).
- **Retard → suspension** (jours de suspension = jours de retard) *(mon choix, pas d'amende en argent)*.
- Guichet web : scanner (douchette = clavier) carte lecteur puis code-barres ; prêt/retour en deux gestes.
- Toute la logique dans `circulation/services.py` (transactions, `select_for_update` sur l'exemplaire), jamais dans
  les vues ; `ServiceError(code=…)` comme SysUDDM.
- Cron quotidien `manage.py relancer_retards` (e-mail J-2 et retard) et `expirer_reservations`.

### Espace lecteur, journal, administration
- Web (gabarits Django, SSR) : accueil/recherche, notice, liseuse PDF (pdf.js embarqué), « mon compte » (prêts,
  réservations, historique, suspension), guichet et back-office bibliothécaire, statistiques simples (prêts par mois,
  documents les plus consultés, par entité).
- `JournalActivite` léger (qui a prêté/rendu/modifié quoi), ne lève jamais.
- API DRF `/api/v1/` : catalogue, notice, disponibilité, ressource (URL signée courte durée pour le fichier),
  mon compte, réserver, renouveler.

### Module mobile — paquet Flutter partagé  *(`bibliotheque/mobile_module/`, paquet `bibliotheque_uddm`)*
Écrit **une fois**, intégré aux deux apps par dépendance `git`/`path` : modèles, client API (dio), fournisseurs
Riverpod, écrans — recherche, notice + disponibilité par site, lecture PDF en ligne (`pdfx` ou équivalent), mes prêts
/ réservations, renouveler, réserver. Les deux apps partagent Riverpod, dio et flutter_secure_storage, mais **pas la
même version de go_router** (12 côté agent, 14 côté étudiant) : le paquet **n'en dépend pas** — il exporte des widgets
et une fonction `routesBibliotheque()` de description, chaque app hôte déclare ses propres routes. Le paquet reçoit de
l'hôte un `HoteBibliotheque` (adresse de l'API, schéma de retour, façon d'ouvrir le navigateur, nom du fournisseur) ;
jeton bibliothèque rangé à part dans flutter_secure_storage. App démo `mobile_module/example/` en mode mock pour
développer sans toucher aux apps hôtes.
Intégration : une entrée *Bibliothèque* dans chaque app (étudiante : menu de l'espace étudiant ; agent : *Services →
Vie de l'université*), déclaration du schéma de lien profond Android/iOS, puis publication sur les stores de chacune.
**Le lecteur extérieur, plus tard, utilisera le site web** (aucune app ne lui est destinée).

### Arborescence
```
bibliotheque/
  backend/                # projet Django « bibliotheque_uddm »
    bibliotheque_uddm/settings/{base,dev,prod,test}.py
    apps/{comptes,catalogue,circulation,common}/
    templates/  static/
  mobile_module/          # paquet Flutter partagé « bibliotheque_uddm » (+ example/)
  docs/superpowers/specs/2026-12-06-bibliotheque-design.md
  CLAUDE.md  README.md  docker-compose.yml (MariaDB de dev)
```

## Découpage en lots (ordre proposé)

1. **Socle** : `git init`, projet Django, réglages par environnement, MariaDB (docker-compose dev, SQLite en test),
   app `common` (ServiceError, journal, test anti-`{#` multi-ligne repris de `SysUDDM/backend/apps/common/tests_gabarits.py`),
   CLAUDE.md, la conception ci-dessus copiée dans `docs/superpowers/specs/`.
2. **Comptes + OIDC** : `Lecteur`, Authlib, deux fournisseurs, habilitations, `amorcer_admin`. Fournisseurs simulés en
   test (réponses `userinfo` factices).
3. **Catalogue** : modèles, saisie rapide, import Excel, étiquettes PDF, recherche, pages publiques.
4. **Numérique** : `RessourceNumerique`, règle `peut_lire`, vue de fichier, liseuse.
5. **Circulation** : règles, prêts, retours, réservations, suspensions, guichet, crons.
6. **API DRF + courtier mobile** (JWT, échange de code).
7. **Paquet Flutter `bibliotheque_uddm`** (avec app démo mock).
7b. **Intégration** dans `Apps/mobile` puis `SysUDDM/mobile_agent` (entrée de menu, routes, lien profond) — modifie deux
   autres dépôts, chacun dans sa propre livraison.
8. **Déploiement o2switch** et déclaration des clients chez l'eScolarité (`client_oidc.php creer bibliotheque`) et
   l'ENT (`manage.py client_sso creer`) — **dépend du déploiement du lot 18**.

Chaque lot passe par TDD (tests Django, puis `flutter test`).

## Laissé au constructeur
Libellés et charte visuelle (reprendre la charte UDDM de SysUDDM), choix précis de la liseuse Flutter, mise en page des
étiquettes, liste initiale des sites (à demander à la BU — par défaut une seule « BU centrale »).

## Vérification
- `cd backend && python manage.py test` (par app : `python manage.py test apps.circulation`) — couvre règles de prêt,
  `peut_lire` pour chaque visibilité × catégorie, unicité (fournisseur, sub), flux OIDC simulé, courtier mobile.
- `python manage.py check` et `DJANGO_ENV=prod python manage.py check --deploy`.
- `grep -rn '{#' backend/templates/ | grep -v '#}'` doit être vide (et le test de gabarits le garantit).
- Lancement manuel : `runserver`, connexion avec `amorcer_admin`, saisir une notice + 3 exemplaires, imprimer les
  étiquettes, prêter/rendre au guichet, déposer un PDF `COMMUNAUTE` et vérifier qu'un anonyme reçoit 404.
- Mobile : dans `mobile_module/`, `flutter analyze` et `flutter test` ; `cd example && flutter run
  --dart-define=MOCK_MODE=true` ; puis, dans chaque app hôte, `flutter analyze`, `flutter test` (aucune régression) et
  parcours réel contre le backend local (connexion courtier → recherche → réserver → lire un PDF).
- OIDC réel : tester contre le site de test de l'eScolarité une fois le lot 18 déployé.
