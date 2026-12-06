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

## Tests

```bash
cd backend
python manage.py test
```

## Tâches planifiées (crontab O2switch)

Deux commandes quotidiennes, idempotentes (relancées le même jour, elles n'envoient ni n'expirent rien de plus).
Adapter les chemins à l'installation ; `--jour AAAA-MM-JJ` simule un autre jour pour les essais.

```cron
30 0 * * * cd ~/bibliotheque/backend && DJANGO_ENV=prod ~/bibliotheque/venv/bin/python manage.py expirer_reservations >> ~/logs/bibliotheque-cron.log 2>&1
0 7 * * *  cd ~/bibliotheque/backend && DJANGO_ENV=prod ~/bibliotheque/venv/bin/python manage.py relancer_retards >> ~/logs/bibliotheque-cron.log 2>&1
0 3 * * 0  cd ~/bibliotheque/backend && DJANGO_ENV=prod ~/bibliotheque/venv/bin/python manage.py flushexpiredtokens >> ~/logs/bibliotheque-cron.log 2>&1
```

La troisième ligne purge chaque semaine les jetons expirés des apps mobiles (une ligne par connexion).

Les e-mails partent par le SMTP déclaré dans `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`,
`EMAIL_USE_SSL`, `DEFAULT_FROM_EMAIL`. Un envoi raté est consigné et retenté le lendemain.
