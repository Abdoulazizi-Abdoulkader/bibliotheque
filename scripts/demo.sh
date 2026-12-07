#!/usr/bin/env bash
# Lance la démo web de la bibliothèque sur sa propre base (backend/demo.sqlite3), sans toucher la base de développement.
#
#   scripts/demo.sh              base neuve, données de démo, serveur sur http://127.0.0.1:8000
#   scripts/demo.sh --garder     relance le serveur sur la base de démo existante
#   PORT=8080 scripts/demo.sh    autre port ; HOTE=0.0.0.0 pour l'ouvrir au réseau local (téléphone, autre poste)
#   MOT_DE_PASSE=… scripts/demo.sh   mot de passe des comptes (défaut : demo-uddm)
set -euo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="$RACINE/backend"
PORT="${PORT:-8000}"
HOTE="${HOTE:-127.0.0.1}"
MOT_DE_PASSE="${MOT_DE_PASSE:-demo-uddm}"
GARDER=0
[[ "${1:-}" == "--garder" ]] && GARDER=1

if [[ ! -f "$RACINE/venv/bin/activate" ]]; then
  echo "Environnement Python introuvable : python -m venv venv && venv/bin/pip install -r backend/requirements.txt" >&2
  exit 1
fi
# shellcheck disable=SC1091
source "$RACINE/venv/bin/activate"
cd "$BACKEND"

# Tout ce qui suit l'emporte sur backend/.env : base, fichiers et e-mails propres à la démo.
export DJANGO_ENV=dev
export DB_ENGINE=sqlite
export DB_NAME=demo.sqlite3
export PROTEGE_ROOT="$BACKEND/demo_fichiers"
export EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
if [[ "$HOTE" != "127.0.0.1" ]]; then
  export ALLOWED_HOSTS="*"
fi

if [[ $GARDER -eq 0 || ! -f demo.sqlite3 ]]; then
  echo "Base de démo neuve…"
  rm -rf demo.sqlite3 demo_fichiers
  python manage.py migrate --noinput -v0
  # Les e-mails du chargement (validation, suggestion…) ne s'affichent pas : seuls ceux de la démo comptent.
  EMAIL_BACKEND=django.core.mail.backends.locmem.EmailBackend python manage.py donnees_demo --mot-de-passe "$MOT_DE_PASSE"
fi

cat <<FIN

  Bibliothèque UDDM — démo sur http://$HOTE:$PORT/
  Connexion : http://$HOTE:$PORT/comptes/connexion/locale/   (mot de passe : $MOT_DE_PASSE)
  Identifiant à saisir : « local: » suivi du compte, par exemple local:etudiant

    chef        Rakiatou Abdou, cheffe de la bibliothèque : tout, plus règles de prêt, sites,
                fermetures, récolement et droits du personnel
    agent1      Mariama Souley, agente : catalogue et périodiques
    agent2      Issaka Moussa, agent : guichet (prêts, retours, réservations)
    agent3      Fati Garba, agente (bibliothèque des lettres) : mémoires déposés, suggestions d'achat
    etudiant    Aïcha Maman Sani, master d'agronomie : 2 prêts, 1 réservation, 1 mémoire validé
    etudiant2   Ɗanladi Issoufou, licence de géographie : 1 prêt en retard (bloqué), 1 mémoire à valider
    enseignant  Zeinabou Hamani : 3 prêts, lit le guide réservé aux enseignants

    (les trois agents ont les mêmes droits ; admin est le compte technique d'amorçage)

  Les e-mails s'affichent ici, dans la console. Ctrl+C pour arrêter.

FIN
exec python manage.py runserver "$HOTE:$PORT"
