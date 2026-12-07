#!/usr/bin/env bash
# ============================================================
# Bibliothèque UDDM — Sauvegarde de la production o2switch.
#
# CE QU'IL SAUVEGARDE
#   1. la base MariaDB (mysqldump, compressé, chiffré) ;
#   2. PROTEGE_ROOT — documents numériques et dépôts des mémoires et thèses ;
#   3. MEDIA_ROOT — couvertures des notices.
#   La base ne contient que les chemins des fichiers, jamais leur contenu :
#   oublier les dossiers serait une demi-sauvegarde.
#
# COPIE HORS SITE
#   Ce script et les sauvegardes de l'hébergeur vivent au même endroit : si le
#   compte est perdu ou suspendu, tout part avec. BACKUP_DESTINATION_DISTANTE
#   (dans backend/.env) envoie une copie ailleurs ; vide, le script sort en
#   code 4, sauf --local-seulement.
#
# PLANIFICATION (tâche cron cPanel, tous les jours à 02h00) :
#   0 2 * * * /home/COMPTE/bibliotheque/deploy/o2switch/sauvegarde.sh >> /home/COMPTE/logs/sauvegarde.log 2>&1
#
# RESTAURATION : deploy/o2switch/restauration.sh — et elle doit être ESSAYÉE.
# Une sauvegarde jamais restaurée n'est pas une sauvegarde.
# ============================================================
set -euo pipefail

LOCAL_SEULEMENT=0
for arg in "$@"; do
    case "${arg}" in
        --local-seulement) LOCAL_SEULEMENT=1 ;;
        *) echo "Option inconnue : ${arg}" >&2; exit 64 ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RACINE="$(cd "${SCRIPT_DIR}/../.." && pwd)"
ENV_FILE="${ENV_FILE:-${RACINE}/backend/.env}"
BACKUP_DIR="${BACKUP_DIR:-${HOME}/backups}"

# shellcheck source=lire_env.sh
. "${SCRIPT_DIR}/lire_env.sh"
if [ -f "${ENV_FILE}" ]; then
    lire_env "${ENV_FILE}" DB_NAME DB_USER DB_PASSWORD DB_HOST DB_PORT PROTEGE_ROOT MEDIA_ROOT BACKUP_ENCRYPTION_PASSPHRASE BACKUP_DESTINATION_DISTANTE BACKUP_RETENTION_DAYS
    # openssl lit la passphrase dans l'environnement (-pass env:…), jamais en ligne de commande (`ps aux`).
    export BACKUP_ENCRYPTION_PASSPHRASE="${BACKUP_ENCRYPTION_PASSPHRASE:-}"
else
    echo "[$(date -Is)] ERREUR : ${ENV_FILE} introuvable." >&2
    exit 1
fi

: "${DB_NAME:?DB_NAME manquant dans ${ENV_FILE}}"
: "${DB_USER:?DB_USER manquant dans ${ENV_FILE}}"
: "${DB_PASSWORD:?DB_PASSWORD manquant dans ${ENV_FILE}}"
: "${PROTEGE_ROOT:?PROTEGE_ROOT manquant dans ${ENV_FILE}}"
: "${MEDIA_ROOT:?MEDIA_ROOT manquant dans ${ENV_FILE}}"
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-3306}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
DUMP_FILE="${BACKUP_DIR}/bibliotheque_base_${TIMESTAMP}.sql.gz"
DOCS_FILE="${BACKUP_DIR}/bibliotheque_documents_${TIMESTAMP}.tar.gz"
COUV_FILE="${BACKUP_DIR}/bibliotheque_couvertures_${TIMESTAMP}.tar.gz"

echo "[$(date -Is)] Sauvegarde de ${DB_NAME} sur ${DB_HOST}…"

# Le mot de passe passe par un fichier d'options temporaire et non par `-p…` : sur un serveur mutualisé, la ligne
# de commande d'un processus est lisible par les autres comptes (`ps aux`).
CNF_TEMP="$(mktemp)"
trap 'rm -f "${CNF_TEMP}"' EXIT
fichier_client_mysql "${CNF_TEMP}"

# --single-transaction : dump cohérent sans verrouiller les tables (le guichet reste ouvert).
mysqldump --defaults-extra-file="${CNF_TEMP}" \
    --single-transaction --quick --routines --triggers \
    --default-character-set=utf8mb4 \
    "${DB_NAME}" | gzip -9 > "${DUMP_FILE}"

archiver() {
    local dossier="$1" fichier="$2"
    if [ ! -d "${dossier}" ]; then
        echo "[$(date -Is)] ERREUR : ${dossier} introuvable." >&2
        exit 1
    fi
    echo "[$(date -Is)] Sauvegarde de ${dossier}…"
    tar -czf "${fichier}" -C "$(dirname "${dossier}")" "$(basename "${dossier}")"
    tar -tzf "${fichier}" > /dev/null
}
archiver "${PROTEGE_ROOT%/}" "${DOCS_FILE}"
archiver "${MEDIA_ROOT%/}" "${COUV_FILE}"

# Intégrité avant chiffrement : une archive tronquée (disque plein) se repère ici, pas le jour de la restauration.
gzip -t "${DUMP_FILE}"
echo "[$(date -Is)] Archives lisibles (gzip/tar vérifiés)."

# Chiffrement au repos : les archives contiennent les noms et l'historique des lecteurs.
chiffrer() {
    local fichier="$1"
    openssl enc -aes-256-cbc -salt -pbkdf2 \
        -in "${fichier}" -out "${fichier}.enc" \
        -pass env:BACKUP_ENCRYPTION_PASSPHRASE
    # Le clair n'est supprimé qu'après relecture du chiffré.
    openssl enc -d -aes-256-cbc -pbkdf2 -in "${fichier}.enc" \
        -pass env:BACKUP_ENCRYPTION_PASSPHRASE | gzip -t
    rm -f "${fichier}"
    echo "[$(date -Is)] Chiffré et relu : ${fichier}.enc"
}

if [ -n "${BACKUP_ENCRYPTION_PASSPHRASE:-}" ]; then
    chiffrer "${DUMP_FILE}"
    chiffrer "${DOCS_FILE}"
    chiffrer "${COUV_FILE}"
else
    echo "[$(date -Is)] ⚠ ARCHIVES NON CHIFFRÉES : BACKUP_ENCRYPTION_PASSPHRASE est vide."
    echo "[$(date -Is)]   Renseigner la passphrase dans ${ENV_FILE} et la conserver AILLEURS."
fi

chmod 600 "${BACKUP_DIR}"/bibliotheque_*_"${TIMESTAMP}"* 2>/dev/null || true

# Rotation.
find "${BACKUP_DIR}" -name 'bibliotheque_*' -type f -mtime "+${RETENTION_DAYS}" -delete

# Un dump de quelques octets est un échec silencieux (mauvais identifiants, base vide).
DERNIER="$(ls -1t "${BACKUP_DIR}"/bibliotheque_base_* 2>/dev/null | head -1 || true)"
if [ -n "${DERNIER}" ]; then
    TAILLE="$(stat -c%s "${DERNIER}" 2>/dev/null || stat -f%z "${DERNIER}")"
    if [ "${TAILLE}" -lt 10240 ]; then
        echo "[$(date -Is)] ERREUR : sauvegarde suspecte (${TAILLE} octets)." >&2
        exit 2
    fi
    echo "[$(date -Is)] Terminé — ${DERNIER} (${TAILLE} octets), rétention ${RETENTION_DAYS} j."
fi

# ------------------------------------------------------------------
# COPIE HORS SITE (obligatoire, sauf --local-seulement)
#   - `rclone:<distant>:<chemin>` → `rclone copy` vers un stockage tiers ;
#   - `<utilisateur>@<hôte>:<chemin>` → `rsync` en SSH.
# La passphrase de chiffrement ne voyage jamais avec les archives.
# Destination vide : code 4. Échec de copie : code 3, archives locales gardées.
# ------------------------------------------------------------------
DESTINATION="${BACKUP_DESTINATION_DISTANTE:-}"
if [ -z "${DESTINATION}" ]; then
    if [ "${LOCAL_SEULEMENT}" = 1 ]; then
        echo "[$(date -Is)] Copie hors site écartée (--local-seulement)."
        exit 0
    fi
    echo "[$(date -Is)] ERREUR : aucune copie hors site (BACKUP_DESTINATION_DISTANTE vide)." >&2
    echo "[$(date -Is)]   Renseigner la destination, ou lancer avec --local-seulement." >&2
    exit 4
fi
FICHIERS_NUIT=("${BACKUP_DIR}"/bibliotheque_*_"${TIMESTAMP}"*)
case "${DESTINATION}" in
    rclone:*)
        for f in "${FICHIERS_NUIT[@]}"; do
            rclone copy "${f}" "${DESTINATION#rclone:}" || { echo "[$(date -Is)] ERREUR : copie rclone de ${f}." >&2; exit 3; }
        done
        ;;
    *)
        rsync -a --chmod=F600 "${FICHIERS_NUIT[@]}" "${DESTINATION}" \
            || { echo "[$(date -Is)] ERREUR : copie rsync vers ${DESTINATION}." >&2; exit 3; }
        ;;
esac
echo "[$(date -Is)] Copie hors site faite : ${#FICHIERS_NUIT[@]} fichier(s) → ${DESTINATION}."
