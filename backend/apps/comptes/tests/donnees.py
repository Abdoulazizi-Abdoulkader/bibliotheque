"""Réponses `userinfo` factices, de la forme exacte des deux fournisseurs.

- eScolarité : `OidcEtudiant::revendications` (lot 18).
- ENT : `SysUDDM/backend/apps/sso/revendications.py:revendications`.

Le `sub` est volontairement le même des deux côtés.
"""

USERINFO_ETUDIANT = {
    "sub": "UDDM26001",
    "actif": True,
    "name": "Aïcha Issa",
    "given_name": "Aïcha",
    "family_name": "Issa",
    "matricule": "UDDM26001",
    "email": "aicha.issa@etu.uddm.edu.ne",
    "email_institutionnel": True,
    "uddm": {
        "profil": "ETUDIANT",
        "entite": {"code": "FSA", "nom": "Faculté des sciences agronomiques"},
        "section": {"code": "L1AGRO", "nom": "Licence 1 Agronomie"},
        "cycle": "LICENCE",
        "annee": "2026-2027",
        "inscrit_annee_courante": True,
    },
}

USERINFO_AGENT = {
    "sub": "UDDM26001",
    "actif": True,
    "matricule": "UDDM26001",
    "name": "Moussa Garba",
    "family_name": "Garba",
    "given_name": "Moussa",
    "corps": {"code": "EC", "libelle": "Enseignant-chercheur", "categorie": "ENSEIGNANT"},
    "grade": "Maître de conférences",
    "est_enseignant": True,
    "entite": {"code": "FSA", "sigle": "FSA", "libelle": "Faculté des sciences agronomiques", "type": "FACULTE"},
    "departement_enseignement": None,
    "email": "moussa.garba@uddm.edu.ne",
    "fonctions": [],
    "scolarite": None,
}
