# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Présentation

Bibliothèque numérique de l'UDDM (Université Dan Dicko Dankoulodo de Maradi) : un catalogue unique
d'ouvrages papier (prêt, réservation au guichet) et de documents numériques (consultation en ligne),
pour les étudiants et le personnel. Les lecteurs extérieurs viendront plus tard.

- **Backend** : Django + DRF sous `backend/` (projet `bibliotheque_uddm`).
- **Mobile** : pas d'app dédiée. Un paquet Flutter partagé (`mobile_module/`, à venir) est intégré à
  l'app étudiante (`../Apps/mobile`) et à l'app agent (`../SysUDDM/mobile`).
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
DJANGO_ENV=prod SECRET_KEY=… ALLOWED_HOSTS=… python manage.py check --deploy
docker compose up -d                # MariaDB de dev (port 3307), puis DB_ENGINE=mysql DB_PORT=3307
```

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
