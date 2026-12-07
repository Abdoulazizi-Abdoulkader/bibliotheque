from .habilitations import a_habilitation


def droits(request):
    """Droits locaux du lecteur connecté, pour les menus des gabarits."""
    user = getattr(request, "user", None)
    return {
        "droits": {
            "gestion": a_habilitation(user, "bibliothecaire", "admin_bu"),
            "admin_bu": a_habilitation(user, "admin_bu"),
        }
    }
