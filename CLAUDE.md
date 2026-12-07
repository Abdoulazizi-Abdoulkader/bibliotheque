# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Présentation

Bibliothèque numérique de l'UDDM (Université Dan Dicko Dankoulodo de Maradi) : un catalogue unique
d'ouvrages papier (prêt, réservation au guichet) et de documents numériques (consultation en ligne),
pour les étudiants et le personnel. Les lecteurs extérieurs viendront plus tard.

- **Backend** : Django + DRF sous `backend/` (projet `bibliotheque_uddm`).
- **Mobile** : pas d'app dédiée. Un paquet Flutter partagé (`mobile_module/`, lot 7) est intégré à
  l'app étudiante (`../Apps/mobile`) et à l'app agent (`../SysUDDM/mobile_agent`).
- **Conception** : `docs/superpowers/specs/2026-12-06-bibliotheque-design.md`. Plans : `docs/superpowers/plans/`.

## Commandes

```bash
source venv/bin/activate            # à la racine
cd backend
python manage.py runserver
python manage.py test                                   # tout (DJANGO_ENV=test choisi d'office)
python manage.py test apps.comptes                      # une app
python manage.py test apps.comptes.tests.test_oidc.RetourTests   # une classe
python manage.py makemigrations && python manage.py migrate
DJANGO_ENV=prod SECRET_KEY=… ALLOWED_HOSTS=… PROTEGE_ROOT=… python manage.py check --deploy
docker compose up -d                # MariaDB de dev (port 3307), puis DB_ENGINE=mysql DB_PORT=3307
```

Les tests tournent **toujours** sur SQLite en mémoire (`settings/test.py` impose `DATABASES`) : `DB_ENGINE=mysql`
ne les change pas. Pour éprouver MariaDB (verrous, contraintes, W036), lancer les tests avec un module de réglages
hors dépôt qui importe `bibliotheque_uddm.settings` puis remplace `DATABASES` (moteur `mysql`, `root` /
`racine-dev`, `127.0.0.1:3307`, après `pymysql.install_as_MySQLdb()`), via `PYTHONPATH=… DJANGO_SETTINGS_MODULE=…`.

## Réglages

Paquet `bibliotheque_uddm/settings/` : `base` puis la surcouche `dev` | `prod` | `test` désignée par
`DJANGO_ENV` (lu par `decouple`, environnement ou `backend/.env`). Sans `DJANGO_ENV`, `manage.py test`
prend `test`, le reste `dev`. Base : `DB_ENGINE=sqlite` (défaut) ou `mysql` (MariaDB d'O2switch, par
PyMySQL — version épinglée, voir le commentaire de `base.py`).

## Règles du projet

- Tout texte visible, message, docstring et commit est en **français** avec accents.
- `{# … #}` tient sur **une ligne** ; au-delà, `{% comment %}`. Jamais `|safe` (passer les données au
  script par `json_script`). Les deux règles sont vérifiées par `apps/common/tests_gabarits.py`.
- Logique métier dans `services.py`, jamais dans les vues ; violation d'une règle → `ServiceError(message,
  code=…)` (`apps/common/services.py`).
- `apps.common.journal.journaliser(...)` **ne lève jamais** : le journal ne doit pas casser une action.
- Patrons repris de SysUDDM (`../SysUDDM/CLAUDE.md`) : réglages par environnement, PyMySQL, journal.

## Comptes et connexion (`apps/comptes`)

- **Lecteur = (`fournisseur`, `sub`)**, jamais le matricule seul : l'eScolarité (étudiants) et l'ENT
  SysUDDM (personnel) emploient tous deux le matricule comme `sub`. `username` vaut `"<fournisseur>:<sub>"`
  (posé par `save()`), contrainte d'unicité `lecteur_fournisseur_sub_unique`.
- **`services.synchroniser_lecteur(fournisseur, userinfo)`** crée ou met à jour le lecteur à chaque
  connexion (catégorie, entité, section, `inscrit_annee_courante`). `actif: false` → refus
  (`ServiceError(code="compte_ferme")`) et désactivation. `Lecteur.peut_emprunter` : un étudiant n'emprunte
  que s'il est inscrit à l'année courante. Formes exactes des deux `userinfo` : `apps/comptes/tests/donnees.py`.
- **`oidc.py` est le seul module qui parle à Authlib** (PKCE S256, portées `openid profile email uddm`,
  délai 10 s). Il traduit tout en `ErreurConnexion(message, code)` — `annule`, `etat_invalide`,
  `compte_refuse` (401 sur userinfo), `indisponible` (réseau, réponse mal formée, id_token RS256 de l'ENT
  refusé) — que les vues affichent sans jamais lever de 500. Tout nouveau code doit avoir son message dans
  `views.MESSAGES_ERREUR`. `tests/test_oidc_reseau.py` fait passer l'échange complet par le vrai Authlib
  (réseau simulé sur `requests.Session.request`, id_token signé) : y ajouter tout cas de réponse nouvelle. Fournisseurs dans
  `settings.OIDC_FOURNISSEURS` (variables `ESCOLARITE_OIDC_*`, `ENT_OIDC_*`) ; sans `CLIENT_ID`, pas de bouton.
  En test, patcher `oidc.terminer` / `oidc.rediriger_vers` / `oidc.url_fin_de_session`.
- **Postes partagés de la BU** : la déconnexion ferme aussi la session du fournisseur
  (`url_fin_de_session`), sinon le lecteur suivant serait reconnecté sur le compte du précédent ; la session
  expire à la fermeture du navigateur et au bout de 4 h (`SESSION_EXPIRE_AT_BROWSER_CLOSE`,
  `SESSION_COOKIE_AGE`). Ne pas allonger.
- **Un compte fermé chez le fournisseur n'est pas désactivé d'office** : aucun des deux n'envoie
  `actif: false` (l'eScolarité refuse dès `autoriser`, l'ENT répond 401 → `compte_refuse`). Le lecteur garde
  `is_active` et ses données de la dernière connexion. Parades : un étudiant connecté pour la dernière fois il y a
  plus de 120 jours ne peut plus emprunter (lot 5) ; l'API mobile reste ouverte jusqu'à 30 jours (lot 6) ; rien pour
  le personnel.
- **Un rôle ne confère jamais un pouvoir** : ni une fonction transmise par l'ENT (recteur, doyen…), ni
  `is_superuser` ne donnent `bibliothecaire` / `admin_bu`. Seule une `Habilitation` octroyée sur
  `/comptes/habilitations/` compte (`habilitations.a_habilitation`, décorateur `habilitation_requise`).
  Le dernier `admin_bu` ne peut pas être retiré. Libellés affichés : `bibliothecaire` = « Agent de la bibliothèque »,
  `admin_bu` = « Chef de la bibliothèque » (plusieurs agents, un chef à la tête ; un adjoint peut aussi recevoir le droit).
- Premier compte : `python manage.py amorcer_admin --identifiant admin --mot-de-passe …` (compte `LOCAL`,
  connexion sur `/comptes/connexion/locale/`, refusée aux comptes eScolarité/ENT).

## Catalogue (`apps/catalogue`)

- **Notice** (l'ouvrage) et **Exemplaire** (l'objet papier, par `Site`). Toute écriture passe par
  `catalogue/services.py` (`creer_notice`, `modifier_notice`, `ajouter_exemplaires`, `changer_statut`,
  `creer_site`, `basculer_site`), qui exige `bibliothecaire`/`admin_bu`, journalise et recalcule
  **`Notice.texte_recherche`** (minuscules, sans accents). Ne jamais lier auteurs ou sujets hors des services :
  la recherche ne les verrait pas.
- **Recherche** (`recherche.rechercher`) : chaque terme normalisé doit figurer dans `texte_recherche`.
  Pas de FULLTEXT MariaDB (choix du plan du lot 3 : portable et insensible aux accents).
- **Codes-barres** `EX` + 7 chiffres, attribués par `prochains_codes()` sous verrou (`Compteur`,
  `select_for_update`). Le préfixe les distingue au guichet des matricules `UDDM…` des cartes.
- **Statuts** : le catalogue ne pose que `DISPONIBLE`, `EN_REPARATION`, `PERDU`, `RETIRE` ; **`PRETE` et
  `RESERVE` appartiennent à la circulation** (lot 5), et un exemplaire en circulation ne change pas ici.
  `PERDU`/`RETIRE` (`models.HORS_FONDS`) ne sont jamais comptés dans la disponibilité. Toute écriture qui rend un
  exemplaire `DISPONIBLE` hors du guichet émet `signaux.exemplaires_en_rayon` (la circulation le met alors de côté
  pour le premier de la file d'attente) : une nouvelle écriture de ce genre doit l'émettre aussi.
- **Étiquettes** (`etiquettes.planche_pdf`) : A4, 3 × 8 de 70 × 37 mm, `depart` = première case libre.
- **Import Excel** (`import_excel`) : `lire_classeur` ne lève jamais (erreurs « Ligne N : … »), `importer` est
  tout ou rien (codes réservés d'un coup **avant** la transaction : un import raté laisse un trou dans la
  série). L'aperçu est une ligne `ImportEnAttente` (jeton UUID, propre à son auteur, purgée après 24 h)
  consommée sous verrou à la confirmation : un double clic n'importe qu'une fois. ISBN déjà au catalogue →
  exemplaires ajoutés à la notice existante.
- **Admin Django du catalogue en lecture seule** : il contournerait services, journal et `texte_recherche`.
- Longueurs contrôlées dans les services (`champ_trop_long`) : MariaDB strict ferait sinon une 500.
  `normaliser` déplie les ligatures (œ, æ, ß) avant NFKD.
- Pages publiques `/catalogue/` (anonymes admis), gestion `/gestion/` ; `droits.gestion` / `droits.admin_bu`
  dans les gabarits (`apps.comptes.context_processors.droits`).

## Documents numériques (`apps/catalogue`, lot 4)

- **`RessourceNumerique`** (fichier PDF/EPUB ou lien `https://`) rattachée à une notice ; écritures par
  `services.ajouter_ressource` / `modifier_ressource` / `retirer_ressource` / `retablir_ressource`.
- **Stockage protégé** `PROTEGE_ROOT` (hors `MEDIA_ROOT`, jamais servi par le serveur web ni déclaré en alias
  Apache) ; nom aléatoire (`stockage.nom_de_stockage`), type reconnu **sur le contenu** (`valider_fichier`),
  50 Mo par défaut (`RESSOURCE_TAILLE_MAX`). Retirer ne supprime pas le fichier.
- **`selectors.peut_lire(lecteur, ressource)` est la seule règle** (notice, liseuse, fichier, téléchargement,
  API `apps/api`). `COMMUNAUTE` = membres en règle (personnel actif, étudiant inscrit cette année) ; le personnel
  de la BU lit tout. Vues de `views_lecture.py` : absent, retiré ou refusé → **même 404**, sans détail.
- `LECTURE_SEULE` décourage la copie sans l'empêcher (pas de route de téléchargement, PDF servi `inline`).
- Consultations : compteur anonyme par jour (`compter_consultation`, ne lève jamais).
- **pdf.js embarqué** dans `static/vendor/pdfjs/` (build « legacy », version dans `VERSION`, source et sha1 dans
  `SOURCE.txt`) ; pour le mettre à jour, remplacer les deux `.mjs` et `LICENSE` depuis le paquet npm
  `pdfjs-dist` et changer `VERSION` (le test `test_pdfjs_embarque` la vérifie). Requêtes partielles admises
  (`disableRange: false`) : `servir_fichier(..., plage=request.headers.get("Range"))`, une seule plage (206), hors fichier 416,
  sinon fichier entier. Les adresses passent par `json_script` (`liseuse-donnees`).


## Circulation (`apps/circulation`, lot 5)

- **Toute écriture par `circulation/services.py`** : `preter`, `rendre`, `renouveler`, `declarer_perdu`, `lever_suspension`,
  `reserver`, `annuler_reservation`, `mettre_de_cote`, `expirer_reservations`, `enregistrer_regle`. Verrou **exemplaire
  puis lecteur** (`select_for_update`) ; contrainte `pret_en_cours_unique` (un prêt en cours par exemplaire). **Pas de
  `UniqueConstraint(condition=…)`** : MariaDB l'ignore (W036) ; on rend unique une colonne calculée
  (`GeneratedField`, 1 si en cours, NULL sinon) avec l'exemplaire, comme `Pret.en_cours_cle`. Seul ce
  module pose `PRETE` et `RESERVE`.
- **`regles.motif_refus(lecteur, pour=…)` est la seule règle d'accès** (emprunter, renouveler, réserver), dans l'ordre :
  compte désactivé, catégorie sans règle, étudiant non inscrit, étudiant dont la dernière connexion date de plus de
  `CIRCULATION_FRAICHEUR_JOURS` (120), suspension, prêt en retard. Rendre reste toujours possible.
- **`RegleCirculation`** : `type_document` vide = règle générale (porte le quota, tous types confondus) ; une règle par
  type ne change que durée et renouvellements. Défauts (migration 0002) : étudiant 3/14 j/1, personnel 5/30 j/2.
  Écran `/circulation/regles/` réservé à `admin_bu`.
- **Retard de N jours → suspension de N jours** à la suite de celle en cours ; pas d'amende.
- **Jours ouverts** (`calendrier.py`) : fermé les jours de `CIRCULATION_JOURS_FERMES` (dimanche) et les périodes `Fermeture`
  (écran `/circulation/fermetures/`, `admin_bu`). Échéance = `prochain_jour_ouvert` ; tout ce qui juge un retard (`jours_de_retard`,
  `regles.a_un_retard`, `renouveler`, `relancer`) part de `calendrier.echeance_effective(echeance)` (une échéance tombée
  un jour fermé vaut le jour ouvert suivant), retrait = 3 jours ouverts. Ajouter une fermeture ne déplace aucune échéance.
  `settings/test.py` met `CIRCULATION_JOURS_FERMES = []` (suite indépendante du jour) : un test du calendrier fixe le sien.
- **Réservation** seulement si rien n'est en rayon (DISPONIBLE sur un site ouvert) ; file FIFO ; au retour, l'exemplaire
  est mis de côté 3 jours pour le premier (`RESERVE`), puis passe au suivant (`expirer_reservations`). Prêter un exemplaire
  au lecteur qui avait réservé la notice honore sa réservation.
- **E-mails** (`notifications.envoyer`) : ne lèvent jamais, rien sans adresse, envoyés en `transaction.on_commit`
  (en test : `captureOnCommitCallbacks(execute=True)`). Gabarits `templates/circulation/emails/*.txt` : 1re ligne = objet.
- **Guichet** `/circulation/guichet/` (douchette = clavier + Entrée) : `guichet.identifier_lecteur` (matricule exact chez
  eScolarité/ENT, sinon nom) et `identifier_exemplaire` reconnaissent un code scanné dans le mauvais champ. Un lecteur
  qui ne s'est jamais connecté n'existe pas : aucune création de compte au guichet. « Mon compte » : `/circulation/compte/`.

## Statistiques et données personnelles (lot 6b)

- **`/gestion/statistiques/`** (`apps/statistiques`, personnel de la BU) : `calculs.calculer(debut, fin)`, export
  `?format=xlsx` (cellules forcées en texte : un titre « =… » ne devient pas une formule). Les prêts se comptent par les
  champs **copiés sur `Pret` au moment du prêt** (`categorie_lecteur`, `entite_code`, `entite_libelle`, `cycle`, posés par
  `services.preter`) : ils survivent à un changement de faculté et à l'anonymisation. Pas de `TruncMonth` (CONVERT_TZ
  sans tables de fuseaux sous MySQL) : mois regroupés en Python.
- **`circulation.conservation.anonymiser(jour)`** (cron quotidien `anonymiser`) : 12 mois après le retour, `Pret.lecteur`
  passe à NULL (sauf suspension en cours liée), `Reservation.lecteur` aussi pour une réservation close ; suspensions finies,
  journal nominatif (`ACTIONS_NOMINATIVES`) et IP effacés à 12 mois, reste du journal (`ACTIONS_NON_NOMINATIVES`) à 36.
  **Toute nouvelle action journalisée va dans l'une des deux listes** (un test balaie les appels à `journaliser`).
  `Pret.lecteur` reste PROTECT : un lecteur qui a des prêts ne se supprime pas. Un prêt peut donc n'avoir plus de lecteur : ne jamais supposer
  `pret.lecteur` non nul hors des prêts en cours. Durées affichées sur `/confidentialite/` (à faire relire au juridique).

## Dépôt des mémoires et thèses (`apps/depots`, lot 6c)

- **L'étudiant dépose, la BU valide.** `Depot` (PDF dans `PROTEGE_ROOT/depots/`, attestations et `CONSENTEMENT_VERSION`,
  diffusion `PUBLIC`/`COMMUNAUTE` (défaut)/`SIGNALEMENT`, licence, embargo 0–60 mois motivé). Statuts `SOUMIS` →
  `A_CORRIGER` ↔ `SOUMIS` → `VALIDE`/`REFUSE` ; `RETIRE` par l'étudiant. Écritures par `depots/services.py` seulement ;
  le fichier d'un dépôt n'est lu que par son auteur et le personnel (`selectors.peut_voir_depot`, sinon même 404).
- **`valider`** crée la notice et le document **par `creer_notice` / `ajouter_ressource`** (recherche et journal justes) ;
  la BU peut restreindre la diffusion, jamais l'élargir (`ORDRE_DIFFUSION`, `diffusion_elargie`), ni à la validation ni
  après : `catalogue.services.controler_consentement_du_depot` borne `ajouter_ressource`/`modifier_ressource`. Validation
  avec la `version` relue (`modifie_le`) : `depot_modifie_entre_temps` si l'étudiant a changé le dépôt entre-temps. Licence CC →
  téléchargeable. L'embargo est `RessourceNumerique.embargo_jusqua`, appliqué par `peut_lire` (`sous_embargo`).
- **OAI-PMH** `/oai/` (`depots/oai.py`, `dublin_core.py`) : dépôts validés en `oai_dc`, erreurs OAI en HTTP 200, jeton
  signé 24 h, `deletedRecord no` (à revoir si un service supprime un jour des notices). Ne jamais changer `OAI_DOMAINE`.
- **`/api/v1/doublons/`** pour SysUDDM : clé de service (`X-Cle-Service`, empreintes `SERVICES_CLES`, commande
  `cle_service`), pas de JWT. Les dépôts en cours y figurent sans auteur.

## Outils des bibliothécaires (lot 6d)

- **ISBN** (`catalogue/isbn_distant.py`) : « Pré-remplir » sur Nouvelle notice (`action=prefill`) interroge la BnF (SRU
  `unimarcxchange`) puis Open Library ; **seul l'ISBN part** (session `trust_env=False`), 8 s par source
  (`ISBN_SOURCES_DELAI`), 24 h de cache (« rien » compris). `chercher` ne lève jamais. Tests : `requests.Session.get`
  simulé sur les fixtures réelles de `tests/donnees_isbn/`, `cache.clear()` en `setUp`.
- **UNIMARC** (`catalogue/unimarc.py`, `/gestion/export/`) : ISO 2709 UTF-8, convention Koha (995 = exemplaires, hors
  `HORS_FONDS`). Longueurs du répertoire **en octets** ; zone tronquée à 9 999 octets, séparateurs retirés des données.
- **Récolement** (`catalogue/recolement.py`) : une campagne ouverte par site (`Recolement.ouvert_cle`, même patron que
  `Pret.en_cours_cle`) ; ouvrir et clôturer = `admin_bu`, pointer = personnel. Prêtés/réservés comptent présents, seuls
  les `DISPONIBLE` non vus sont manquants ; retrouvé → `changer_statut(DISPONIBLE)` (signal). Bilan figé à la clôture
  (`bilan_cloture`) : c'est lui que lit le PDF d'une campagne close.
- **Suggestions d'achat** (`apps/acquisitions`, `/suggestions/`, `/gestion/suggestions/`) : 5 ouvertes par lecteur (sous
  verrou du lecteur), `NOUVELLE` → `ACCEPTEE` | `REFUSEE` (motif obligatoire) → `ARRIVEE` ; e-mail à chaque décision ;
  anonymisées par `anonymiser` 12 mois après la décision (clé `suggestions`).
- **Périodiques** (`apps/periodiques`, `/gestion/periodiques/`) : un `Abonnement` sur une notice `REVUE` ; `prevoir` calcule
  chaque date **depuis `debut`** (`ajouter_mois`, pas de dérive 31 → 28 → 28) et est idempotent ; `recevoir` crée au choix
  un exemplaire par `ajouter_exemplaires` (cote = libellé) ; réclamation = non reçu 30 jours après la date prévue,
  abonnement actif (`selectors.en_retard`).

## Accessibilité (RGAA, lot 6e)

- **`apps/common/tests_accessibilite.py`** rend chaque page de `PAGES` (profil, nom d'URL, objet) et passe le HTML au
  `Verificateur` (lang, title, un seul h1 sans saut de niveau, un seul main, ids uniques, étiquettes, noms accessibles,
  `alt`, `th scope`, lien d'évitement vers `#contenu`, `fieldset`/`legend` des cases multiples). **Toute nouvelle page va
  dans `PAGES`** (ou `HORS_PARCOURS`, motivé) : `test_pages_couvertes` le vérifie. Une page dont une partie n'apparaît qu'avec
  des données (recherche, résultats) y entre aussi avec une chaîne de requête (4e élément), sinon cette branche échappe au contrôle.
- **Formulaires** : hériter de `apps.common.forms.FormulaireUDDM` (astérisque des obligatoires), rendre en `as_div`
  (jamais `as_p`), inclure `_obligatoires.html` ; erreurs générales en `role="alert"` (gabarit `django/forms/errors/list/ul.html`).
- **CSS** (`tests_styles.py`) : contraste ≥ 4,5:1 (texte) et 3:1 (boutons, focus), `:focus-visible` jamais retiré, tout
  tableau dans `.tableau-defilant`, **tout conteneur flex en `flex-wrap: wrap`** (rien ne déborde à 320 px).
- Titre d'une notice : `{% attributs_langue notice.langue %}` (`lang`, `dir="rtl"` pour l'arabe).
- Liseuse : `canvas` en `aria-hidden`, couche de texte pdf.js (`TextLayer`) lue par les lecteurs d'écran.
- Déclaration `/accessibilite/` (« partiellement conforme », contact `CONTACT_BIBLIOTHEQUE`, à confirmer par la BU) ;
  grille `docs/accessibilite/audit-rgaa-2026-12.md`, à mettre à jour après chaque audit.

## API et courtier mobile (`apps/api`, `apps/comptes/courtier.py`, lot 6)

- **Contrat** : `docs/api-v1.md` (formes JSON, codes d'erreur, parcours du courtier). Le paquet Flutter s'écrit contre
  lui ; toute route nouvelle doit y figurer (`test_documentation_couvre_les_routes`).
- **Courtier** : `/auth/mobile/<fournisseur>/?app=…&code_challenge=…&code_challenge_method=S256` ; apps et schémas dans
  `settings.APPS_MOBILES` (fournisseur imposé par app). Le retour OIDC est **celui du web** (marqueur de session
  `courtier_mobile`, 10 min) : rien à déclarer de plus chez les fournisseurs, et pas de `login()` web. Redirection vers
  l'app par `courtier.rediriger_vers_app` (Django refuse sinon les schémas non web). Code 60 s, usage unique, gardé en
  empreinte SHA-256, lié au défi PKCE ; `echanger_code` répond toujours `code_invalide`, quelle que soit la cause.
- **Jetons** SimpleJWT : accès 15 min, rafraîchissement 30 jours sans rotation, liste noire à la déconnexion. Seul
  `is_active` est revérifié : un compte fermé chez le fournisseur garde l'API jusqu'à 30 jours (le web : 4 h).
- **Erreurs** : `ServiceError` → 400 `{"detail", "code"}` (`apps.api.erreurs.gestionnaire`) ; objet d'un autre lecteur → 404.
- **Fichiers** : `ressources/<pk>/acces/` signe une adresse `fichiers/<jeton>/` (300 s, au porteur, droits du lecteur du jeton) ; `peut_lire`
  est revérifiée au téléchargement. `views_lecture.servir_fichier` est partagé avec le web.
- Les sélecteurs (`circulation.selectors.fiche`, `etat_reservation`, `catalogue.selectors.ressources_listees`) servent le
  web et l'API : une règle ne s'écrit qu'une fois.

## Paquet mobile (`mobile_module/`, lots 7 et 7b)

- Paquet `bibliotheque_uddm` (Flutter pur, dio ; **ni Riverpod, ni go_router, ni url_launcher**, flutter_secure_storage
  de 9 à 11 : l'app étudiante est en Riverpod 2 / stockage 9, l'app agent en Riverpod 3 / stockage 11 ; `test/dependances_test.dart`
  le vérifie) + app démo `example/` (mode factice par défaut). Commandes : `cd mobile_module && flutter analyze && flutter test`,
  puis `cd example && flutter test`. `README.md` = guide d'intégration (scope, routes, lien profond, connexion étudiante).
- **Contrat** : `test/fixtures/*.json` sont comparées aux réponses réelles par `apps/api/tests/test_contrat_mobile.py`.
  Une route ou un champ nouveau de l'API → fixture + modèle (`lib/src/modeles.dart`) + `ClientBibliotheque` (dio **et**
  `ClientBibliothequeFactice`, mêmes codes d'erreur) + `docs/api-v1.md`.
- **État** : `BibliothequeScope` (dans `MaterialApp.builder` de l'hôte) crée une fois coffre, client et
  `SessionBibliotheque` (`ChangeNotifier`) ; les écrans lisent `BibliothequeScope.of(context)` (abonné) ou `.lire` (sans
  abonnement, `initState` et rappels). Notice et compte rechargent quand `session.generation` change (autre lecteur).
  Jamais `setState(() => _x = unFuture)` : Flutter refuse un rappel qui renvoie un Future (corps en bloc).
- **Connexion** : retour du courtier sur `<schéma>://uddm/bibliotheque/connexion` (`APPS_MOBILES`) ; go_router retire l'hôte
  et reçoit la route du paquet. L'hôte la laisse passer avant toute garde. `HoteBibliotheque.ouvrirConnexion(courtier, defi)` :
  l'app étudiante passe par `get_web_login_link` (`suite=bibliotheque_mobile`, `code_challenge`, lot 21 de l'eScolarité),
  sans second mot de passe.
- Jetons sous les clés `bibliotheque_uddm.*`, dans le `FlutterSecureStorage` **de l'hôte et avec ses options** (`HoteBibliotheque.stockage` : deux modes Android mêlés migrent les clés) ; `deconnecterBibliotheque(hote)` à la déconnexion de l'hôte, **avant** d'effacer les clés `bibliotheque_uddm.*` (le jeton y est lu pour être révoqué) ; rafraîchissement unique sur 401 (`QueuedInterceptor`) ;
  vérificateur PKCE stocké avec son heure (10 min) car Android peut tuer l'app pendant la connexion.
- **Démarrage à froid et téléphone partagé** : `BibliothequeScope(identite: matricule de l'hôte)` déconnecte un lecteur
  d'un autre matricule (`autre_lecteur`) ; le lien de retour remplace la pile de l'hôte, qui la rebâtit dans
  `HoteBibliotheque.apresConnexion` ; `demarrer` est occupé (`enCours`) jusqu'à l'ouverture du navigateur.
- Adresse signée d'un fichier : redemandée à chaque ouverture, jamais journalisée ; PDF gardé en mémoire (pdfx, Android/iOS
  seulement : l'afficheur se surcharge par `HoteBibliotheque.afficheurPdf`).
- Tests d'écran : `test/support/hote_double.dart` (`HoteTest.app_`, `verifierAccessibilite` = cibles tactiles, libellés,
  contraste, **avant** tout défilement) ; doubles hors du motif `*_test.dart`.

## Déploiement (o2switch, lot 8)

- Guide : `docs/deploiement-o2switch.md` (testé : chaque `manage.py <commande>` existe, chaque `NOM=` est dans `backend/.env.prod.example`, crons). Archive : `deploy/o2switch/faire_archive.sh` (liste blanche, refuse `.env`, SQLite, données) ; `sauvegarde.sh` / `restauration.sh --oui`.
- `settings/prod.py` exige `SITE_URL` en `https://` (CSRF et toutes les adresses absolues par `apps.common.adresses.absolue`, jamais `build_absolute_uri`), `PROTEGE_ROOT` et `MEDIA_ROOT` **hors du code**. Une variable lue par `config("X")` doit figurer dans `.env.prod.example` (`tests_production`).
- Couvertures servies par l'application (`common.views.couverture`, images seulement) ; aucun alias web vers les données.
- `manage.py clients_oidc` imprime les déclarations chez l'eScolarité et l'ENT depuis `SITE_URL` ; `manage.py controle_deploiement [--sans-reseau]` après chaque mise en ligne.
