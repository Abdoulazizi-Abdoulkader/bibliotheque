"""Fabriques pour les tests des dépôts."""

from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile

from apps.catalogue.tests.test_ressources import PDF
from apps.circulation.tests.fabriques import agent, bibliothecaire, etudiant  # noqa: F401


def pdf(contenu=PDF, nom="memoire.pdf"):
    return SimpleUploadedFile(nom, contenu, content_type="application/pdf")


def donnees(**champs) -> dict:
    valeurs = {
        "type_document": "MEMOIRE",
        "titre": "Gestion de l'eau d'irrigation dans la vallée de la Maggia",
        "sous_titre": "",
        "resume": "Ce mémoire étudie la gestion collective de l'eau d'irrigation par les exploitants de la vallée.",
        "mots_cles": ["irrigation", "Maggia", "gestion de l'eau"],
        "langue": "Français",
        "date_soutenance": date(2026, 7, 15),
        "directeur": "Pr Ibrahim Moussa",
        "co_auteurs": [],
        "diffusion": "COMMUNAUTE",
        "licence": "TOUS_DROITS",
        "embargo_mois": 0,
        "motif_embargo": "",
    }
    valeurs.update(champs)
    return valeurs


def depot(lecteur=None, **champs):
    from apps.depots import services

    lecteur = lecteur or etudiant(entite_code="FSA", entite_libelle="Faculté des sciences agronomiques",
                                  section_libelle="Agronomie", cycle="Master")
    return services.deposer(lecteur, donnees(**champs), pdf(), attestations=True)
