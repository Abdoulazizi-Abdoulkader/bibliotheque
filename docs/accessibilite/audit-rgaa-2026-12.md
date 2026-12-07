# Grille d'audit RGAA 4.1.2 — bibliothèque numérique de l'UDDM

Audit du 06/12/2026 (lot 6e). **État : partiellement conforme.** Aucun audit humain complet des 106 critères, avec un
lecteur d'écran, n'a encore été fait : cette grille dit ce qui est vérifié, et comment.

## Méthode

- **Test automatique (TA)** : `apps/common/tests_accessibilite.py` rend chaque page de `PAGES` (anonyme, lecteur,
  personnel de la BU, et quelques branches remplies par une chaîne de requête) et chaque formulaire invalide, puis passe le HTML au vérificateur ; `apps/common/tests_styles.py`
  lit la feuille de style (contrastes, focus, 320 px) ; `apps/catalogue/tests/test_accessibilite.py` couvre la langue des
  titres et la liseuse. Ils tournent avec toute la suite : une régression fait échouer `manage.py test`.
- **Contrôle manuel (CM)** du 06/12/2026, au navigateur (Chromium piloté par Playwright, `runserver` sur des données de
  démonstration) :
  - parcours au clavier seul : recherche → notice ; guichet (le champ de la carte a le focus d'office, un code
    d'exemplaire scanné au mauvais endroit est annoncé en `alert` et le focus revient au champ) ; nouvelle notice avec
    erreur (erreur générale en `alert`). La démonstration n'avait pas de lecteur étudiant : le prêt abouti et la
    réservation n'ont pas été joués au navigateur (couverts par les tests de rendu) ;
  - focus visible à chaque étape ; lien d'évitement « Aller au contenu » opérant ;
  - affichage à 320 px et à 640 px (équivalent d'un zoom à 200 %) : aucun débordement horizontal après correction des
    barres d'actions (`.actions`, pagination, onglets, barre de la liseuse), qui débordaient à 320 px ;
  - arbre d'accessibilité de la notice et de la liseuse (bannière, titre de niveau 1, navigation, contenu principal,
    zone d'état « Page N sur M », document) ;
  - liseuse : couche de texte alignée sur la page rendue, au changement de page comme au zoom.

C = conforme, NC = non conforme, NA = non applicable.

## Grille

| # | Thématique | Critères examinés | État | Vérification |
|---|---|---|---|---|
| 1 | Images | 1.1 alternative de chaque `img` (couverture : « Couverture de … ») ; 1.2 images décoratives (le `canvas` de la liseuse est `aria-hidden`, doublé de sa couche de texte) | C | TA (`img` sans `alt` refusée), CM |
| 2 | Cadres | aucun `iframe` | NA | — |
| 3 | Couleurs | 3.2 contraste du texte ≥ 4,5:1, boutons et focus ≥ 3:1 ; 3.1 l'information n'est pas donnée par la seule couleur (statuts écrits en toutes lettres) | C | TA (`test_contraste`, `test_textes_contrastes`), CM |
| 4 | Multimédia | aucun son ni vidéo | NA | — |
| 5 | Tableaux | 5.6/5.7 en-têtes `th scope="col"`, aucun tableau sans en-tête ; tableaux de données seulement. Les colonnes d'actions ont un en-tête vide | C | TA (`test_th_ont_un_scope`, vérificateur) |
| 6 | Liens | 6.1 chaque lien a un nom accessible. Les liens qui ouvrent une nouvelle fenêtre (« Ouvrir le lien », étiquettes) ne le signalent pas encore | C (6.1) | TA (nom accessible) |
| 7 | Scripts | 7.1 liseuse utilisable au clavier (boutons natifs) ; 7.5 messages d'état (`role="status"` du numéro de page, messages de Django en `status` ou `alert`) | C | TA (`test_messages_annonces`), CM |
| 8 | Éléments obligatoires | 8.3/8.4 `lang="fr"` ; 8.5/8.6 `title` propre à chaque page ; 8.7 changement de langue sur le titre d'une notice (`lang`, `dir="rtl"` pour l'arabe) ; 8.2 code valide (ids uniques, pas de bloc dans `p`) | C | TA |
| 9 | Structuration | 9.1 un seul `h1`, niveaux sans saut ; 9.2 `header`, menu principal nommé, un seul `main` ; 9.3 listes balisées (contrôle visuel seulement) | C | TA (9.1, 9.2), CM (arbre d'accessibilité, 9.3) |
| 10 | Présentation | 10.7 focus visible (3 px, contrasté sur fond clair comme sur l'en-tête) ; 10.11 pas de défilement horizontal à 320 px (tableaux dans `.tableau-defilant`, conteneurs flexibles qui passent à la ligne) ; 10.4 texte agrandi à 200 % | C | TA (`test_focus_visible`, `test_affichage_etroit`), CM |
| 11 | Formulaires | 11.1/11.2 étiquette de chaque champ ; 11.5/11.6 cases multiples en `fieldset` + `legend` ; 11.10 champs obligatoires signalés (astérisque et phrase d'aide) ; erreur générale annoncée une seule fois (`role="alert"`), erreur de champ reliée au champ (`aria-invalid`, `aria-describedby`) | C | TA (`test_formulaires_invalides`, `test_champs_obligatoires_signales`), CM |
| 12 | Navigation | 12.7 lien d'évitement vers `#contenu`, premier lien de la page ; 12.6 menu principal nommé, page courante marquée (`aria-current`) ; 12.8 ordre de tabulation cohérent | C | TA, CM |
| 13 | Consultation | 13.3 documents en téléchargement : les PDF déposés ou numérisés peuvent n'avoir aucun texte ; PDF internes (étiquettes, bilan de récolement) non balisés | NC | CM — voir dérogations |

## Écarts connus et dérogations

- **Documents PDF déposés ou numérisés** sans couche de texte : illisibles au lecteur d'écran. Dérogation pour les
  documents tiers ; un lecteur peut demander le document sous une autre forme (contact de la déclaration).
- **PDF produits par l'application** (planches d'étiquettes, bilan de récolement) : non balisés, à usage interne du
  personnel ; le texte arabe du bilan n'est pas mis en forme.
- **Connexion locale** : le champ identifiant a le focus d'office (comportement de Django), ce qui fait sauter le lien
  d'évitement. Accepté : la page n'a qu'un formulaire.

## Reste à faire

- Audit humain complet des 106 critères avec NVDA et VoiceOver, par un auditeur.
- Contrôle de l'accessibilité des PDF déposés au moment de la validation.
