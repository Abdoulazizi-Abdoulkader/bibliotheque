# Bibliothèque UDDM — lecture du backend/.env par les scripts de sauvegarde et de restauration.
#
# Le .env n'est PAS « sourcé » : le shell interpréterait les valeurs que decouple (Django) lit telles quelles.
# `DEFAULT_FROM_EMAIL=Bibliothèque UDDM <bibliotheque@uddm.edu.ne>` y serait une redirection, un mot de passe
# contenant `$`, `&` ou `;` serait développé ou exécuté. On lit donc comme decouple : `CLE=valeur`, espaces de bord
# retirés, guillemets simples ou doubles entourants retirés, dernière occurrence retenue, rien d'autre.

# lire_env FICHIER CLE… : affecte chaque CLE trouvée dans FICHIER à la variable shell du même nom.
lire_env() {
    local fichier="$1" ligne cle valeur voulue
    shift
    while IFS= read -r ligne || [ -n "${ligne}" ]; do
        ligne="${ligne%$'\r'}"
        ligne="${ligne#"${ligne%%[![:space:]]*}"}"
        ligne="${ligne%"${ligne##*[![:space:]]}"}"
        if [[ -z "${ligne}" || "${ligne}" == \#* || "${ligne}" != *=* ]]; then continue; fi
        cle="${ligne%%=*}"
        cle="${cle%"${cle##*[![:space:]]}"}"
        valeur="${ligne#*=}"
        valeur="${valeur#"${valeur%%[![:space:]]*}"}"
        if [[ ${#valeur} -ge 2 && ( "${valeur}" == \"*\" || "${valeur}" == \'*\' ) ]]; then
            valeur="${valeur:1:${#valeur}-2}"
        fi
        for voulue in "$@"; do
            if [ "${cle}" = "${voulue}" ]; then printf -v "${cle}" '%s' "${valeur}"; fi
        done
    done < "${fichier}"
}

# fichier_client_mysql FICHIER : écrit les identifiants (chmod 600), valeurs entre guillemets pour qu'un `#` ou une
# espace dans le mot de passe ne le tronque pas. Le mot de passe ne passe jamais en ligne de commande (`ps aux`).
fichier_client_mysql() {
    local fichier="$1"
    cite() { local v="${1//\\/\\\\}"; printf '"%s"' "${v//\"/\\\"}"; }
    : > "${fichier}"
    chmod 600 "${fichier}"
    {
        echo "[client]"
        echo "user=$(cite "${DB_USER}")"
        echo "password=$(cite "${DB_PASSWORD}")"
        echo "host=$(cite "${DB_HOST}")"
        echo "port=${DB_PORT}"
    } > "${fichier}"
}
