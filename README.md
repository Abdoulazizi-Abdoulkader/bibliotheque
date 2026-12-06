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
