# API v1 de la bibliothèque UDDM

Contrat entre le backend (`backend/apps/api/`) et le paquet Flutter `bibliotheque_uddm` (lot 7).
Toute modification d'une forme JSON ci-dessous se fait ici **et** dans les tests de `apps/api/tests/`.

- Base : `https://<site>/api/v1/` ; en développement `http://127.0.0.1:8000/api/v1/`.
- JSON en UTF-8. Dates `AAAA-MM-JJ`, sans heure ni fuseau (jours calendaires de Niamey).
- Authentification : en-tête `Authorization: Bearer <access>`. Les routes marquées *public* l'acceptent sans l'exiger :
  un lecteur qui l'envoie y est reconnu (droits de lecture, état de sa réservation).

## Erreurs

| Statut | Corps | Quand |
|---|---|---|
| 400 | `{"detail": "<message à afficher>", "code": "<code>"}` | règle de la bibliothèque non respectée |
| 401 | `{"detail": "…", "code": "token_not_valid"}` ou `{"detail": "…"}` | jeton absent, expiré, en liste noire, compte désactivé |
| 404 | `{"detail": "…"}` | absent, retiré, **refusé**, ou appartenant à un autre lecteur : indiscernables |

Le `detail` d'une 400 est rédigé pour le lecteur : l'afficher tel quel. Codes métier possibles :
`code_invalide`, `jeton_invalide`, `lecteur_refuse` (le `detail` donne la raison : inscription, suspension, retard,
« reconnectez-vous… »), `exemplaire_disponible`, `aucun_exemplaire`, `deja_reservee`, `deja_empruntee`,
`trop_de_reservations`, `renouvellements_epuises`, `reservation_en_attente`, `pret_en_retard`, `pas_de_pret_en_cours`,
`reservation_close`.

Sur 401 : appeler `auth/rafraichir/` une fois ; s'il répond 401 à son tour, refaire la connexion par le courtier.

## Connexion par le courtier

L'app ne parle jamais à l'eScolarité ni à l'ENT : elle passe par le navigateur du téléphone et reçoit un code.

1. Tirer un vérificateur PKCE (43 à 128 caractères `[A-Za-z0-9-._~]`) et calculer
   `code_challenge = base64url(sha256(vérificateur))` sans `=` final (43 caractères).
2. Ouvrir dans le navigateur système :
   `GET /auth/mobile/{fournisseur}/?app=<app>&code_challenge=<défi>&code_challenge_method=S256`

   | `app` | `fournisseur` | schéma de retour (réglage `APPS_MOBILES`) |
   |---|---|---|
   | `etudiant` | `escolarite` | `uddmescolarite://uddm/bibliotheque/connexion` |
   | `agent` | `ent` | `sysuddm://uddm/bibliotheque/connexion` |

   Demande invalide (app inconnue, fournisseur non apparié ou non configuré, défi absent ou mal formé, méthode autre
   que `S256`) : **400** en texte, aucune redirection.
3. Le lecteur se connecte chez le fournisseur. Le navigateur revient sur le schéma de l'app :
   - succès : `<schéma>?code=<code>` — code valable **60 s**, une seule fois ;
   - échec : `<schéma>?erreur=<code>&message=<texte à afficher>`, `erreur` ∈ `annule`, `etat_invalide`,
     `indisponible`, `compte_refuse`, `compte_ferme`.
4. Échanger le code (ci-dessous). Aucune session web n'est ouverte dans le navigateur.

### `POST /api/v1/auth/echange/` — public

Corps `{"code": "…", "code_verifier": "…"}` → **200**
```json
{"access": "…", "refresh": "…", "lecteur": {"nom": "Aïcha Issa", "categorie": "ETUDIANT", "matricule": "UDDM26001"}}
```
Code inconnu, expiré, déjà servi, vérificateur faux ou compte désactivé : **400** `{"code": "code_invalide"}`,
toujours le même corps. Un vérificateur faux ne consomme pas le code.

### `POST /api/v1/auth/rafraichir/` — public

Corps `{"refresh": "…"}` → **200** `{"access": "…"}`. Accès valable **15 min** ; rafraîchissement **30 jours**, non
renouvelé : au bout de 30 jours, nouvelle connexion par le courtier. Jeton en liste noire ou compte désactivé **dans la
bibliothèque** : 401. Un compte fermé chez l'eScolarité ou l'ENT n'est connu qu'à la connexion suivante : il garde
l'accès jusqu'à la fin de ses 30 jours au plus.

### `POST /api/v1/auth/deconnexion/` — authentifié

Corps `{"refresh": "…"}` → **204**. Le jeton de rafraîchissement est mis en liste noire. Jeton d'un autre lecteur ou
illisible : 400 `jeton_invalide`. Effacer ensuite les jetons stockés par l'app.

## Catalogue

### `GET /api/v1/catalogue/` — public

Paramètres : `q` (mots, sans souci d'accents ni de casse), `type` (`LIVRE`, `MEMOIRE`, `THESE`, `COURS`, `REVUE`,
`ARTICLE`, `RAPPORT`), `site` (code), `disponible=1`, `numerique=1`, `annee_min`, `annee_max`, `page` (20 par page).
Valeurs inconnues ignorées.

```json
{"count": 42, "next": "https://…/api/v1/catalogue/?page=2&q=…", "previous": null,
 "results": [NoticeResume]}
```
`NoticeResume` :
```json
{"id": 12, "titre": "…", "sous_titre": "", "auteurs": ["Issa, Aïcha"], "annee": 2019,
 "type_document": "LIVRE", "type_libelle": "Livre", "couverture": "https://…/media/couvertures/…" ,
 "exemplaires_disponibles": 1, "exemplaires": 2, "numerique": true}
```
`couverture` peut être `null` ; `exemplaires` ne compte pas les perdus ni les retirés.

### `GET /api/v1/notices/{pk}/` — public

`NoticeResume` plus :
```json
{"editeur": "", "isbn": "", "langue": "Français", "cote": "", "resume": "", "sujets": ["Hydrologie"],
 "disponibilite": [{"site_code": "BUC", "site": "BU centrale", "disponibles": 1, "total": 2}],
 "ressources": [{"id": 5, "libelle": "Texte intégral", "nature": "PDF", "taille": 123456,
                 "mode": "LECTURE_SEULE", "lisible": true, "raison": null}],
 "reservation": {"reservee": false, "statut": null, "rang": null, "expire_le": null, "site": null,
                 "peut_reserver": true, "motif": null}}
```
- `nature` ∈ `PDF`, `EPUB`, `LIEN` ; `mode` ∈ `LECTURE_SEULE`, `TELECHARGEABLE` ; `raison` explique un `lisible: false`.
  Un document sous embargo (mémoire ou thèse déposé) est `lisible: false` avec `raison` « Sous embargo jusqu'au JJ/MM/AAAA. ».
- `reservation` vaut `null` pour un anonyme. Sinon : `reservee` et `statut` (`EN_ATTENTE`, `MISE_DE_COTE`) pour
  une réservation en cours, `rang` dans la file, `expire_le` et `site` quand l'exemplaire est mis de côté ;
  `peut_reserver` vrai seulement si rien n'est en rayon et que le lecteur en a le droit ; sinon `motif` dit pourquoi
  (peut être `null` quand un exemplaire est en rayon ou déjà emprunté par lui).

### `GET /api/v1/ressources/{pk}/acces/` — public

```json
{"nature": "PDF", "url": "https://…/api/v1/fichiers/<jeton>/", "expire_dans": 300, "telechargeable": false}
```
- `url` : adresse signée, valable **300 s**, à charger directement (sans en-tête) par le lecteur PDF. Elle vaut pour
  **qui la détient**, avec les droits du lecteur qui l'a demandée : ne pas la journaliser ni la partager.
- `LIEN` : `url` est l'adresse externe, `expire_dans: null` ; l'ouvrir dans le navigateur.
- `EPUB` : servi seulement si `telechargeable` (aucune liseuse EPUB).
- Absent, retiré ou non lisible : 404. Compte une consultation.

### `GET /api/v1/fichiers/{jeton}/` — par adresse signée

Le fichier : PDF `inline`, EPUB en pièce jointe, `Cache-Control: private, no-store`, `Accept-Ranges: bytes`. Accepte
un en-tête `Range` d'**une seule plage** (`bytes=0-65535`, `bytes=1000-`, `bytes=-500`) → **206** avec `Content-Range` ;
plage hors du fichier → **416** ; en-tête mal formé ou plusieurs plages → fichier entier (200). Le droit est **revérifié** : jeton
modifié ou expiré, ressource retirée depuis, lecteur désactivé ou qui a perdu le droit : 404. Ne pas mettre en cache
l'adresse : redemander `acces/` à chaque ouverture.

## Compte du lecteur (authentifié)

### `GET /api/v1/moi/`

```json
{"nom": "Aïcha Issa", "matricule": "UDDM26001", "fournisseur": "escolarite", "categorie": "ETUDIANT",
 "categorie_libelle": "Étudiant", "entite": "…", "section": "…", "email": "…",
 "motif_refus": null, "suspendu_jusqua": null, "max_prets": 3,
 "prets": [{"id": 7, "notice_id": 12, "titre": "…", "code_barres": "EX0000006", "site": "BU centrale",
            "echeance": "2026-12-20", "jours_de_retard": 0, "renouvellements": 0, "renouvelable": true}],
 "reservations": [{"id": 3, "notice_id": 15, "titre": "…", "statut": "EN_ATTENTE", "rang": 1,
                   "site": null, "expire_le": null}],
 "historique": [{"notice_id": 9, "titre": "…", "date_pret": "2026-10-01", "date_retour": "2026-10-12", "perdu": false}]}
```
- `motif_refus` : pourquoi le lecteur ne peut pas emprunter en ce moment (à afficher en tête), sinon `null`.
- `echeance` tombe toujours un jour d'ouverture ; `jours_de_retard` ne compte que les jours d'ouverture (dimanches,
  fériés et vacances exclus).
- `renouvelable` est indicatif : le renouvellement peut encore être refusé (réservation d'un autre lecteur, suspension) ;
  afficher alors le `detail` de la 400.
- `historique` : les 50 derniers prêts rendus.

### `POST /api/v1/prets/{pk}/renouveler/`

Corps vide → **200** : le prêt (forme de `prets[]`) avec sa nouvelle échéance. Prêt d'un autre lecteur ou déjà rendu :
404. Refus : 400 (`renouvellements_epuises`, `pret_en_retard`, `reservation_en_attente`, `lecteur_refuse`).

### `POST /api/v1/notices/{pk}/reserver/`

Corps vide → **201** : la réservation (forme de `reservations[]`). Refus : 400 (`exemplaire_disponible`,
`aucun_exemplaire`, `deja_reservee`, `deja_empruntee`, `trop_de_reservations`, `lecteur_refuse`). Un e-mail prévient
le lecteur quand un exemplaire est mis de côté (3 jours pour le retirer au guichet).

### `POST /api/v1/reservations/{pk}/annuler/`

Corps vide → **200** : la réservation, `statut: "ANNULEE"`. Réservation d'un autre lecteur ou déjà close : 404.

## Services (application à application)

Routes réservées aux autres applications de l'UDDM, pas aux lecteurs : ni JWT ni session. En-tête
`X-Cle-Service: <clé>` ; la clé se tire par `manage.py cle_service --nom <service>`, qui affiche la ligne
`SERVICES_CLES` à ajouter au `.env` de la bibliothèque (seule l'empreinte SHA-256 y est gardée). Clé absente ou fausse :
**401** `{"detail": "Clé de service invalide.", "code": "cle_invalide"}`.

### `GET /api/v1/doublons/?q=<sujet>` — SysUDDM

Mémoires et thèses dont le sujet ressemble à `q` (titre ou thème proposé, 500 caractères au plus, sinon 400
`requete_trop_longue`), pour éviter de donner deux fois le même sujet. Ressemblance : mots significatifs communs
(accents, casse et mots vides ignorés), `score` de 0 à 1, 10 résultats au plus, `score ≥ 0.3`, du plus proche au moins
proche. **200**
```json
{"resultats": [
  {"titre": "…", "annee": 2024, "type_document": "THESE", "entite": "Faculté des sciences agronomiques",
   "statut": "CATALOGUE", "auteurs": ["Zeinabou Hama"], "score": 0.83, "url": "https://…/catalogue/notice/12/"},
  {"titre": "…", "annee": 2026, "type_document": "MEMOIRE", "entite": "…",
   "statut": "EN_COURS", "auteurs": [], "score": 0.5, "url": null}]}
```
- `CATALOGUE` : au catalogue (déposé et validé, ou mémoire papier catalogué) ; `entite` vide s'il n'a pas été déposé.
- `EN_COURS` : dépôt soumis ou à corriger, pas encore validé ; **sans auteur ni lien**.
