# Déploiement de la bibliothèque numérique sur o2switch

Ce guide met en ligne la bibliothèque numérique de l'UDDM sur l'hébergement mutualisé o2switch (cPanel, LiteSpeed,
Passenger, MariaDB). Il suit l'ordre d'une première installation, puis décrit les mises à jour, les contrôles et les
sauvegardes.

Conventions : `COMPTE` est le nom du compte cPanel, `bibliotheque.uddm.edu.ne` l'adresse publique (à remplacer par la
vraie) et `$PY` le Python du virtualenv créé par cPanel :

```bash
PY=/home/COMPTE/virtualenv/bibliotheque/backend/3.12/bin/python
```

## 1. Prérequis

- **Base MariaDB ≥ 10.5** et un utilisateur qui a tous les droits sur elle (cPanel → *Bases de données MySQL*). Les noms
  sont préfixés par le compte (`COMPTE_biblio`).
- **Sous-domaine** `bibliotheque.uddm.edu.ne` avec son certificat TLS (cPanel → *Domaines*, puis *SSL/TLS Status*).
- **Accès SSH** au compte (cPanel → *Terminal*, ou clé SSH).
- **Compte e-mail** `bibliotheque@uddm.edu.ne` (cPanel → *Comptes de messagerie*) : il envoie les rappels et les avis de
  réservation.
- **eScolarité : lots 18 et 21 déployés**. Le lot 18 en fait le fournisseur d'identité des étudiants, et le lot 21
  ajoute l'entrée « Bibliothèque » de l'application étudiante. Sans eux, aucun étudiant ne peut se connecter.
- **SysUDDM (ENT)** avec son application `sso`, pour la connexion du personnel.

## 2. Fabriquer l'archive (sur un poste de développement)

```bash
./deploy/o2switch/faire_archive.sh ~/Bureau
```

Le script produit `bibliotheque-AAAAMMJJ-HHMM.zip`. Il n'y met que ce que le serveur exécute (liste blanche) et
**refuse** de construire une archive qui contiendrait un `.env`, une base SQLite, des documents protégés ou des
couvertures. L'application mobile n'en fait pas partie.

## 3. Première installation

1. Déposer l'archive dans `/home/COMPTE/` (gestionnaire de fichiers cPanel) et l'extraire dans
   **`~/bibliotheque`**. Jamais dans `public_html` : le code et son `.env` y seraient servis tels quels.
2. Créer les dossiers des données, **hors du code** (une mise à jour remplace `~/bibliotheque`) :

   ```bash
   mkdir -p ~/bibliotheque_donnees/documents ~/bibliotheque_donnees/couvertures ~/logs ~/backups
   chmod 700 ~/bibliotheque_donnees ~/backups
   ```

3. cPanel → *Setup Python App* → *Create Application* :
   - *Python version* : **3.12** ;
   - *Application root* : `bibliotheque/backend` ;
   - *Application URL* : le sous-domaine ;
   - *Application startup file* : `passenger_wsgi.py` ;
   - *Application Entry point* : `application` ;
   - variable d'environnement : `DJANGO_ENV=prod`.

   cPanel affiche alors la commande d'activation du virtualenv : c'est elle qui donne `$PY`.
4. Installer les dépendances :

   ```bash
   cd ~/bibliotheque/backend && $PY -m pip install -r requirements.txt
   ```

## 4. Le fichier `.env`

```bash
cd ~/bibliotheque/backend
cp .env.prod.example .env
chmod 600 .env
```

Compléter chaque ligne. Points d'attention :

- `DJANGO_ENV=prod` reste en tête : les crons et les commandes SSH ne passent pas par cPanel et le lisent ici.
- `SECRET_KEY=` : générer la clé avec `$PY -c "import secrets; print(secrets.token_urlsafe(50))"`.
- `SITE_URL=https://bibliotheque.uddm.edu.ne`, en `https`, sans barre finale. Les adresses de retour déclarées chez
  l'eScolarité et l'ENT en dépendent : la changer après coup oblige à redéclarer les deux clients.
- `PROTEGE_ROOT=/home/COMPTE/bibliotheque_donnees/documents` et
  `MEDIA_ROOT=/home/COMPTE/bibliotheque_donnees/couvertures`. L'application refuse de démarrer s'ils sont dans le
  dossier du code.
- `SECURE_SSL_REDIRECT=False` : c'est le `.htaccess` qui redirige vers HTTPS (§ 6).
- `BACKUP_ENCRYPTION_PASSPHRASE=` et `BACKUP_DESTINATION_DISTANTE=` servent aux sauvegardes (§ 12). Conserver la
  passphrase **ailleurs** que sur le serveur.

Les identifiants OIDC se remplissent au § 7.

## 5. Base, fichiers statiques, premier administrateur

```bash
cd ~/bibliotheque/backend
$PY manage.py migrate
$PY manage.py collectstatic --noinput
$PY manage.py amorcer_admin --identifiant admin --mot-de-passe '…'
```

`amorcer_admin` crée le premier compte `admin_bu`, qui se connecte sur `/comptes/connexion/locale/`. Ce compte octroie
ensuite les habilitations du personnel de la BU sur `/comptes/habilitations/`. Aucune fonction de l'ENT ne les donne
d'office. Faire précéder la commande d'une espace : le mot de passe ne reste alors pas dans l'historique du shell.

## 6. `.htaccess`

Coller le contenu de `deploy/o2switch/htaccess.example` dans le `.htaccess` du document root du sous-domaine,
**sous** le bloc `CLOUDLINUX PASSENGER CONFIGURATION` écrit par cPanel. Ne jamais toucher à ce bloc.

Aucun alias vers `bibliotheque_donnees` : l'application sert elle-même les couvertures, et les documents seulement
après avoir vérifié les droits du lecteur.

## 7. Clients OIDC (eScolarité et ENT)

1. Imprimer les commandes de déclaration, calculées depuis `SITE_URL` :

   ```bash
   $PY manage.py clients_oidc
   ```

2. Sur le serveur de **l'eScolarité**, à la racine du site, lancer la commande `php outils/client_oidc.php --retour=… --deconnexion=… creer …`
   imprimée, sans changer l'ordre (options d'abord, sinon l'outil ne les lit pas). Activer ensuite **Paramètres → Sécurité → « Connexion des étudiants aux services de l'université
   (OIDC) »** (paramètre `oidc_etudiants`).
3. Sur le serveur de **SysUDDM**, dans `backend/`, virtualenv activé, lancer la commande `client_sso creer …`
   imprimée (une commande de SysUDDM, pas de la bibliothèque).
4. Chaque commande n'affiche le secret **qu'une fois**. Le reporter aussitôt dans le `.env` de la bibliothèque
   (`ESCOLARITE_OIDC_CLIENT_SECRET=`, `ENT_OIDC_CLIENT_SECRET=`), puis redémarrer l'application
   (`touch ~/bibliotheque/backend/tmp/restart.txt`).

Un fournisseur sans `CLIENT_ID` n'a pas de bouton sur la page de connexion. On peut donc ouvrir le personnel avant les
étudiants, ou l'inverse.

## 8. Tâches planifiées (cPanel → *Tâches Cron*)

```cron
30 0 * * * cd ~/bibliotheque/backend && $PY manage.py expirer_reservations >> ~/logs/bibliotheque-cron.log 2>&1
0 1 * * * cd ~/bibliotheque/backend && $PY manage.py anonymiser >> ~/logs/bibliotheque-cron.log 2>&1
0 2 * * * ~/bibliotheque/deploy/o2switch/sauvegarde.sh >> ~/logs/sauvegarde.log 2>&1
0 3 * * * cd ~/bibliotheque/backend && $PY manage.py clearsessions >> ~/logs/bibliotheque-cron.log 2>&1
15 3 * * * cd ~/bibliotheque/backend && $PY manage.py flushexpiredtokens >> ~/logs/bibliotheque-cron.log 2>&1
0 7 * * * cd ~/bibliotheque/backend && $PY manage.py relancer_retards >> ~/logs/bibliotheque-cron.log 2>&1
```

cPanel ne connaît pas `$PY` : écrire le chemin complet du Python du virtualenv à sa place. Les commandes sont
idempotentes : relancées le même jour, elles n'envoient, n'expirent ni n'effacent rien de plus.

- `expirer_reservations` passe un exemplaire mis de côté au lecteur suivant au bout de 3 jours ouverts.
- `anonymiser` applique les durées de conservation affichées sur `/confidentialite/`.
- `relancer_retards` envoie les rappels (J-2) et les avis de retard.
- `clearsessions` et `flushexpiredtokens` purgent les sessions web et les jetons expirés des applications mobiles.

## 9. Mise à jour

Une mise à jour remplace le dossier du code par renommage, sans rien écraser sur place :

1. Sauvegarder : `~/bibliotheque/deploy/o2switch/sauvegarde.sh`.
2. Extraire la nouvelle archive **à côté**, dans `~/bibliotheque_nouveau`.
3. Reprendre le `.env` : `cp -p ~/bibliotheque/backend/.env ~/bibliotheque_nouveau/backend/.env`.
4. Basculer :

   ```bash
   mv ~/bibliotheque ~/bibliotheque_$(date +%Y%m%d) && mv ~/bibliotheque_nouveau ~/bibliotheque
   ```

5. Puis :

   ```bash
   cd ~/bibliotheque/backend
   $PY -m pip install -r requirements.txt
   $PY manage.py migrate
   $PY manage.py collectstatic --noinput
   mkdir -p tmp && touch tmp/restart.txt
   ```

6. Contrôler (§ 10). En cas de problème, rebasculer sur l'ancien dossier. Si `migrate` a modifié la base, restaurer
   aussi la sauvegarde (§ 12).

Les documents et les couvertures, rangés dans `~/bibliotheque_donnees`, ne bougent pas.

## 10. Contrôle

```bash
cd ~/bibliotheque/backend
$PY manage.py check --deploy
$PY manage.py controle_deploiement
```

`controle_deploiement` vérifie, un point par ligne :

- les réglages de production ;
- MariaDB ;
- les migrations ;
- les dossiers des données, accessibles en écriture ;
- la réponse des fournisseurs OIDC ;
- l'existence d'un `admin_bu` actif ;
- l'envoi des e-mails.

Il sort en erreur au premier `ÉCHEC`. Sans accès au réseau sortant, lancer `controle_deploiement --sans-reseau`.

Faire ensuite le parcours à la main :

1. Connexion d'un **étudiant** par l'eScolarité, puis déconnexion. La session de l'eScolarité doit être fermée aussi.
2. Connexion d'un **agent** par l'ENT.
3. Au **guichet** : prêter un exemplaire, puis le rendre.
4. **Lire un PDF** `COMMUNAUTE` en étant connecté.
5. Ouvrir la même adresse **sans être connecté** (navigation privée) : la réponse doit être **404**.

## 11. Applications mobiles

- **Application étudiante** : dans l'eScolarité, **Paramètres → Liens → « Adresse de la bibliothèque numérique »**
  (`bibliotheque_url`) = `SITE_URL`. Tant qu'elle est vide, l'entrée « Bibliothèque » reste masquée.
- **Application agent** : compiler avec `--dart-define=BIBLIOTHEQUE_URL=https://bibliotheque.uddm.edu.ne` (même adresse
  que `SITE_URL`, en `https`).

## 12. Sauvegardes et restauration d'essai

`deploy/o2switch/sauvegarde.sh` (cron de 02:00) sauvegarde trois choses dans `~/backups`, en les chiffrant si
`BACKUP_ENCRYPTION_PASSPHRASE=` est renseigné :

- la base ;
- les documents (`PROTEGE_ROOT`) ;
- les couvertures (`MEDIA_ROOT`).

Le script garde les archives 30 jours, puis en envoie une copie hors site vers `BACKUP_DESTINATION_DISTANTE=`
(`rclone:<distant>:<chemin>`, ou `utilisateur@hôte:chemin` en rsync). Sans destination, il sort en erreur (code 4).
`--local-seulement` le fait renoncer explicitement à la copie hors site.

**Essayer la restauration avant d'en avoir besoin**, sur une base de test :

1. Créer une base de test dans cPanel.
2. Écrire un `.env` de circonstance qui pointe `DB_NAME`, `PROTEGE_ROOT` et `MEDIA_ROOT` vers des cibles de test, et le
   désigner par la variable d'environnement `ENV_FILE`.
3. Lancer :

   ```bash
   deploy/o2switch/restauration.sh --oui ~/backups/bibliotheque_base_….sql.gz.enc \
       ~/backups/bibliotheque_documents_….tar.gz.enc ~/backups/bibliotheque_couvertures_….tar.gz.enc
   ```

Sans `--oui`, le script refuse et n'écrit rien. Les dossiers existants sont mis de côté (renommés), jamais supprimés.
