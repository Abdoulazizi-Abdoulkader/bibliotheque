#!/usr/bin/env bash
# ============================================================
# Bibliothèque UDDM — Restauration d'une sauvegarde o2switch.
#
# Usage :
#   deploy/o2switch/restauration.sh --oui ~/backups/bibliotheque_base_20261207_020000.sql.gz.enc \
#       [~/backups/bibliotheque_documents_20261207_020000.tar.gz.enc] \
#       [~/backups/bibliotheque_couvertures_20261207_020000.tar.gz.enc]
#
# CE SCRIPT ÉCRASE LA BASE DÉSIGNÉE PAR backend/.env. Sans --oui, il refuse et
# n'écrit rien. Les dossiers PROTEGE_ROOT et MEDIA_ROOT existants sont mis de
# côté (renommés), jamais supprimés.
#
# À ESSAYER AVANT D'EN AVOIR BESOIN : créer une base de test dans cPanel,
# pointer DB_NAME, PROTEGE_ROOT et MEDIA_ROOT dessus dans un .env de
# circonstance (ENV_FILE=…), restaurer, puis `python manage.py check`.
# ============================================================
set -euo pipefail

CONFIRME=0
ARCHIVES=()
for arg in "$@"; do
    case "${arg}" in
        --oui) CONFIRME=1 ;;
        -*) echo "Option inconnue : ${arg}" >&2; exit 64 ;;
        *) ARCHIVES+=("${arg}") ;;
    esac
done

if [ "${CONFIRME}" != 1 ]; then
    echo "Refusé : la restauration écrase la base de production. Relancer avec --oui pour confirmer." >&2
    echo "Usage : $0 --oui <base.sql.gz[.enc]> [documents.tar.gz[.enc]] [couvertures.tar.gz[.enc]]" >&2
    exit 1
fi
ARCHIVE_DB="${ARCHIVES[0]:-}"
ARCHIVE_DOCS="${ARCHIVES[1]:-}"
ARCHIVE_COUV="${ARCHIVES[2]:-}"
[ -n "${ARCHIVE_DB}" ] || { echo "Usage : $0 --oui <base.sql.gz[.enc]> [documents] [couvertures]" >&2; exit 1; }
for a in "${ARCHIVES[@]}"; do
    [ -f "${a}" ] || { echo "Introuvable : ${a}" >&2; exit 1; }
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RACINE="$(cd "${SCRIPT_DIR}/../.." && pwd)"
ENV_FILE="${ENV_FILE:-${RACINE}/backend/.env}"

# shellcheck source=lire_env.sh
. "${SCRIPT_DIR}/lire_env.sh"
if [ -f "${ENV_FILE}" ]; then
    lire_env "${ENV_FILE}" DB_NAME DB_USER DB_PASSWORD DB_HOST DB_PORT PROTEGE_ROOT MEDIA_ROOT BACKUP_ENCRYPTION_PASSPHRASE
    # openssl lit la passphrase dans l'environnement (-pass env:…), jamais en ligne de commande (`ps aux`).
    export BACKUP_ENCRYPTION_PASSPHRASE="${BACKUP_ENCRYPTION_PASSPHRASE:-}"
else
    echo "ERREUR : ${ENV_FILE} introuvable." >&2
    exit 1
fi

: "${DB_NAME:?DB_NAME manquant}"
: "${DB_USER:?DB_USER manquant}"
: "${DB_PASSWORD:?DB_PASSWORD manquant}"
: "${PROTEGE_ROOT:?PROTEGE_ROOT manquant}"
: "${MEDIA_ROOT:?MEDIA_ROOT manquant}"
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-3306}"

echo "Base cible : ${DB_NAME} sur ${DB_HOST}"

TRAVAIL="$(mktemp -d)"
trap 'rm -rf "${TRAVAIL}"' EXIT

dechiffrer() {
    local source="$1" cible="$2"
    case "${source}" in
        *.enc)
            : "${BACKUP_ENCRYPTION_PASSPHRASE:?Archive chiffrée mais BACKUP_ENCRYPTION_PASSPHRASE est vide}"
            openssl enc -d -aes-256-cbc -pbkdf2 \
                -in "${source}" -out "${cible}" \
                -pass env:BACKUP_ENCRYPTION_PASSPHRASE
            ;;
        *) cp "${source}" "${cible}" ;;
    esac
}

CNF_TEMP="${TRAVAIL}/my.cnf"
fichier_client_mysql "${CNF_TEMP}"

echo "[$(date -Is)] Restauration de la base…"
dechiffrer "${ARCHIVE_DB}" "${TRAVAIL}/base.sql.gz"
gunzip -c "${TRAVAIL}/base.sql.gz" \
    | mysql --defaults-extra-file="${CNF_TEMP}" --default-character-set=utf8mb4 "${DB_NAME}"

restaurer_dossier() {
    local archive="$1" dossier="${2%/}" nom="$3"
    [ -n "${archive}" ] || return 0
    echo "[$(date -Is)] Restauration de ${dossier}…"
    dechiffrer "${archive}" "${TRAVAIL}/${nom}.tar.gz"
    if [ -d "${dossier}" ]; then
        mv "${dossier}" "${dossier}.avant_restauration_$(date +%Y%m%d_%H%M%S)"
    fi
    mkdir -p "${TRAVAIL}/${nom}"
    tar -xzf "${TRAVAIL}/${nom}.tar.gz" -C "${TRAVAIL}/${nom}"
    # L'archive porte le nom de dossier d'origine : on la remet sous le nom que désigne le .env.
    mv "${TRAVAIL}/${nom}"/* "${dossier}"
}
restaurer_dossier "${ARCHIVE_DOCS}" "${PROTEGE_ROOT}" documents
restaurer_dossier "${ARCHIVE_COUV}" "${MEDIA_ROOT}" couvertures

echo "[$(date -Is)] Restauration terminée."
echo
echo "À vérifier maintenant, dans cet ordre :"
echo "  1. cd ${RACINE}/backend && python manage.py migrate --check"
echo "  2. python manage.py controle_deploiement"
echo "  3. ouvrir une notice portant un document numérique et le lire :"
echo "     c'est ce qui prouve que base ET fichiers ont été restaurés ensemble."
