#!/usr/bin/env bash
#
# Construit l'archive ZIP de la bibliothèque à déposer sur o2switch (gestionnaire de fichiers cPanel).
# Procédure complète : docs/deploiement-o2switch.md.
#
#   ./deploy/o2switch/faire_archive.sh [dossier_de_sortie]
#
# L'archive ne contient que ce que le serveur exécute. Ce qui vit sur le serveur et n'est jamais réécrit depuis un
# poste de développement — le `.env`, les documents protégés, les couvertures — en est exclu, et le script REFUSE de
# produire une archive qui en contiendrait.
#
# `zip` plutôt que `git archive` : l'archive reflète l'arbre de travail, correctifs non commités compris.

set -euo pipefail

RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SORTIE="${1:-$RACINE}"
ARCHIVE="$SORTIE/bibliotheque-$(date +%Y%m%d-%H%M).zip"

command -v zip >/dev/null || { echo "zip est absent. Installez-le : sudo apt install zip" >&2; exit 1; }
command -v unzip >/dev/null || { echo "unzip est absent. Installez-le : sudo apt install unzip" >&2; exit 1; }

# Liste BLANCHE : un nouveau dossier local (notes, exports, base de démonstration) ne part pas en production par
# inadvertance. Les tests restent : `manage.py test` doit pouvoir tourner sur le serveur.
CONTENU=(
  "backend/apps"
  "backend/bibliotheque_uddm"
  "backend/templates"
  "backend/static"
  "backend/requirements"
  "backend/manage.py"
  "backend/passenger_wsgi.py"
  "backend/requirements.txt"
  "backend/.env.prod.example"
  "deploy/o2switch"
  "docs/deploiement-o2switch.md"
  "README.md"
)

EXCLUSIONS=(
  "*/__pycache__/*" "*.pyc" "*.pyo"
  "*/.pytest_cache/*" "*/.ruff_cache/*" "*/.mypy_cache/*"
  "*.sqlite3" "*.log" "*/.DS_Store" "*~"
)

cd "$RACINE"

manquants=()
for chemin in "${CONTENU[@]}"; do
  [[ -e "$chemin" ]] || manquants+=("$chemin")
done
if ((${#manquants[@]})); then
  printf 'Introuvable : %s\n' "${manquants[@]}" >&2
  echo "Lancez le script depuis un dépôt complet." >&2
  exit 1
fi

mkdir -p "$SORTIE"
rm -f "$ARCHIVE"
args=()
for motif in "${EXCLUSIONS[@]}"; do args+=(-x "$motif"); done
zip -rq "$ARCHIVE" "${CONTENU[@]}" "${args[@]}"

# Dernier filet, sur le contenu RÉEL de l'archive : un secret ou des données personnelles qui s'y trouveraient
# malgré la liste blanche (un .env copié dans apps/, une base SQLite oubliée) font échouer la construction.
interdits="$(unzip -Z1 "$ARCHIVE" | grep -E \
  '(^|/)\.env($|[^/]*$)|\.sqlite3$|(^|/)fichiers_proteges/|(^|/)media/|(^|/)demo_fichiers/|(^|/)staticfiles/' \
  | grep -Ev '(^|/)\.env[^/]*\.example$' || true)"
if [[ -n "$interdits" ]]; then
  rm -f "$ARCHIVE"
  echo "REFUS : l'archive contiendrait des fichiers qui ne doivent jamais quitter ce poste :" >&2
  printf '  %s\n' $interdits >&2
  exit 1
fi

echo "Archive prête : $ARCHIVE ($(unzip -Z1 "$ARCHIVE" | wc -l) fichiers)"
