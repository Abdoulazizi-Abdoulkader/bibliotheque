"""Export Excel du tableau de bord : une feuille par indicateur."""

from io import BytesIO

from openpyxl import Workbook


def _ecrire(feuille, entetes: list[str], lignes: list[list]):
    feuille.append(entetes)
    for ligne in lignes:
        feuille.append(ligne)
    # Un titre saisi au catalogue qui commence par « = » ne doit jamais devenir une formule.
    for rangee in feuille.iter_rows(min_row=2):
        for cellule in rangee:
            if cellule.data_type == "f":
                cellule.data_type = "s"


def classeur(stats: dict) -> bytes:
    wb = Workbook()
    synthese = wb.active
    synthese.title = "Synthèse"
    r, f = stats["retards"], stats["fonds"]
    _ecrire(synthese, ["Indicateur", "Valeur"], [
        ["Début de la période", stats["debut"]],
        ["Fin de la période", stats["fin"]],
        ["Lecteurs ayant emprunté", stats["lecteurs_actifs"]],
        ["Retours", r["retours"]],
        ["Rendus en retard", r["rendus_en_retard"]],
        ["Taux de retard", r["taux"]],
        ["Notices au catalogue", f["notices"]],
        ["Documents numériques", f["ressources_numeriques"]],
    ])
    feuilles = [
        ("Prêts par mois", ["Mois", "Prêts", "Retours"], [[l["mois"], l["prets"], l["retours"]] for l in stats["prets_par_mois"]]),
        ("Par catégorie", ["Catégorie", "Prêts"], [[l["categorie"], l["prets"]] for l in stats["prets_par_categorie"]]),
        ("Par entité", ["Entité", "Prêts"], [[l["entite"], l["prets"]] for l in stats["prets_par_entite"]]),
        ("Plus empruntés", ["Titre", "Prêts"], [[l["titre"], l["prets"]] for l in stats["plus_empruntes"]]),
        ("Plus consultés", ["Titre", "Document", "Consultations"],
         [[l["titre"], l["document"], l["consultations"]] for l in stats["plus_consultes"]]),
        ("Réservations", ["Réservations", "Nombre"], [
            ["Créées", stats["reservations"]["creees"]], ["Honorées", stats["reservations"]["honorees"]],
            ["Expirées", stats["reservations"]["expirees"]], ["Annulées", stats["reservations"]["annulees"]],
        ]),
        ("Exemplaires par statut", ["Statut", "Exemplaires"], [[l["statut"], l["exemplaires"]] for l in f["exemplaires_par_statut"]]),
        ("Exemplaires par site", ["Site", "Exemplaires"], [[l["site"], l["exemplaires"]] for l in f["exemplaires_par_site"]]),
    ]
    for titre, entetes, lignes in feuilles:
        _ecrire(wb.create_sheet(titre), entetes, lignes)
    sortie = BytesIO()
    wb.save(sortie)
    return sortie.getvalue()
