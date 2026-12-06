"""Notice Dublin Core simple (oai_dc) d'un dépôt validé.

Les métadonnées sont publiques, même sous embargo ou en « notice seule » ; `rights` dit si le
texte est accessible (vocabulaire info:eu-repo, compris par les moissonneurs).
"""

from django.urls import reverse

from apps.catalogue.selectors import sous_embargo
from apps.common.texte import normaliser

from .models import Diffusion, TypeDepot

EDITEUR = "Université Dan Dicko Dankoulodo de Maradi"
TYPES = {TypeDepot.MEMOIRE: "info:eu-repo/semantics/masterThesis", TypeDepot.THESE: "info:eu-repo/semantics/doctoralThesis"}
LANGUES = {"francais": "fra", "anglais": "eng", "arabe": "ara", "haoussa": "hau", "hausa": "hau"}
ACCES = "info:eu-repo/semantics/{}"


def acces(depot) -> str:
    """openAccess, restrictedAccess, embargoedAccess ou closedAccess."""
    if depot.diffusion == Diffusion.SIGNALEMENT or depot.notice is None:
        return "closedAccess"
    ressource = depot.notice.ressources.filter(retiree=False).first()
    if ressource is None:
        return "closedAccess"
    if sous_embargo(ressource):
        return "embargoedAccess"
    return "openAccess" if depot.diffusion == Diffusion.PUBLIC else "restrictedAccess"


def elements(depot, *, base_url: str) -> list[tuple[str, str]]:
    titre = f"{depot.titre} : {depot.sous_titre}" if depot.sous_titre else depot.titre
    sortie = [("title", titre)]
    sortie += [("creator", nom) for nom in [depot.deposant.nom_complet or depot.deposant.username, *depot.co_auteurs]]
    sortie.append(("contributor", f"{depot.directeur} (directeur)"))
    sortie += [("subject", mot) for mot in depot.mots_cles]
    sortie += [("description", depot.resume), ("publisher", EDITEUR), ("date", f"{depot.date_soutenance:%Y-%m-%d}")]
    sortie += [("type", TYPES[depot.type_document]), ("type", "Text")]
    if depot.diffusion != Diffusion.SIGNALEMENT:
        sortie.append(("format", "application/pdf"))
    if depot.notice_id:
        sortie.append(("identifier", base_url.rstrip("/") + reverse("catalogue:notice", args=[depot.notice_id])))
    sortie.append(("language", LANGUES.get(normaliser(depot.langue), depot.langue)))
    sortie += [("rights", depot.get_licence_display()), ("rights", ACCES.format(acces(depot)))]
    return sortie
