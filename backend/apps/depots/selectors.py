from apps.catalogue.selectors import est_personnel_bu


def peut_voir_depot(lecteur, depot) -> bool:
    """Le déposant ou le personnel de la BU ; personne d'autre, avant comme après validation."""
    if not getattr(lecteur, "is_authenticated", False) or not lecteur.is_active:
        return False
    return depot.deposant_id == lecteur.pk or est_personnel_bu(lecteur)
