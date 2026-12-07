# Bibliothèque numérique — UDDM

Catalogue unique des ouvrages papier (prêt, réservation) et des documents numériques
(consultation en ligne) de l'Université Dan Dicko Dankoulodo de Maradi, pour les
étudiants (connexion par l'eScolarité) et le personnel (connexion par l'ENT SysUDDM).

Conception : `docs/superpowers/specs/2026-12-06-bibliotheque-design.md`.

## Démarrer

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r backend/requirements/dev.txt
cp backend/.env.example backend/.env
cd backend
python manage.py migrate
python manage.py runserver
```

## Démo

```bash
scripts/demo.sh             # base neuve backend/demo.sqlite3 + données de démo, puis http://127.0.0.1:8000
scripts/demo.sh --garder    # relance sur la base de démo existante
HOTE=0.0.0.0 scripts/demo.sh   # ouverte au réseau local (téléphone, autre poste)
```

Comptes locaux (`/comptes/connexion/locale/`, mot de passe `demo-uddm`) : l'équipe de la BU — `local:chef`
(cheffe de la bibliothèque), `local:agent1`, `local:agent2`, `local:agent3` (agents) — et les lecteurs `local:etudiant`,
`local:etudiant2` (prêt en retard), `local:enseignant`. `local:admin` est le compte technique d'amorçage. Les données viennent de `python manage.py donnees_demo`
(`apps/common/management/commands/`), qui refuse la production et un catalogue déjà rempli ; la base de
développement n'est jamais touchée. L'app mobile de démonstration se lance à part : `cd mobile_module/example && flutter run`
(mode factice, sans serveur).

## Tests

```bash
cd backend
python manage.py test
```

## Tâches planifiées (crontab O2switch)

Six tâches quotidiennes, idempotentes, détaillées avec leurs horaires dans le guide de déploiement :
[docs/deploiement-o2switch.md](docs/deploiement-o2switch.md) (§ 8). `--jour AAAA-MM-JJ` simule un autre jour pour les essais.

`anonymiser` applique les durées de conservation (`DONNEES_HISTORIQUE_MOIS`, 12 ; `JOURNAL_CONSERVATION_MOIS`, 36),
exposées sur la page publique `/confidentialite/`. `flushexpiredtokens` purge les jetons expirés des apps mobiles (une ligne par connexion).

Les e-mails partent par le SMTP déclaré dans `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`,
`EMAIL_USE_SSL`, `DEFAULT_FROM_EMAIL`. Un envoi raté est consigné et retenté le lendemain.

## Moissonnage OAI-PMH

Les mémoires et thèses validés sont exposés en OAI-PMH 2.0 (Dublin Core, `oai_dc`) sur `https://<site>/oai/`, par
exemple `https://<site>/oai/?verb=Identify`. Renseigner `OAI_EMAIL_ADMIN` (contact des moissonneurs) et ne plus changer
`OAI_DOMAINE` une fois le dépôt moissonné : il fait partie des identifiants. Cette adresse se déclare auprès des
moissonneurs (BASE, CORE, archives nationales) : c'est une démarche administrative de la BU.
