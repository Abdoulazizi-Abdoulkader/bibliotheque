"""Imprime les commandes qui déclarent la bibliothèque chez l'eScolarité et l'ENT.

Les adresses viennent de `SITE_URL` et des routes réelles : chaque fournisseur compare l'adresse de retour à
l'identique, une faute de frappe ferait échouer toutes les connexions.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse

from apps.common.adresses import absolue

IDENTIFIANT = "bibliotheque"
LIBELLE = "Bibliothèque numérique"


class Command(BaseCommand):
    help = "Imprime les commandes de déclaration de la bibliothèque chez l'eScolarité et l'ENT."

    def handle(self, *args, **options):
        site = (getattr(settings, "SITE_URL", "") or "").strip()
        if not site.startswith("https://"):
            raise CommandError("SITE_URL doit être réglé et commencer par https:// (les fournisseurs l'exigent).")
        accueil = absolue(None, "/")
        retour = {f: absolue(None, reverse("comptes:oidc_retour", args=[f])) for f in ("escolarite", "ent")}
        self.stdout.write(f"""\
1. eScolarité — sur son serveur, à la racine du site :

   php outils/client_oidc.php --retour={retour["escolarite"]} --deconnexion={accueil} creer {IDENTIFIANT} "{LIBELLE}"

   (Options d'abord : placées après « creer », l'outil ne les lirait pas.)

   Puis activer « Connexion des étudiants aux services » (eScolarité, Paramètres → Sécurité).

2. ENT — sur le serveur SysUDDM, dans backend/, virtualenv activé :

   python manage.py client_sso creer {IDENTIFIANT} "{LIBELLE}" --redirect={retour["ent"]} --deconnexion={accueil}

3. Dans le .env de la bibliothèque, avec les secrets affichés une seule fois par ces commandes :

   ESCOLARITE_OIDC_CLIENT_ID={IDENTIFIANT}
   ESCOLARITE_OIDC_CLIENT_SECRET=
   ENT_OIDC_CLIENT_ID={IDENTIFIANT}
   ENT_OIDC_CLIENT_SECRET=
""")
