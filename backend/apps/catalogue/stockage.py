"""Stockage des documents numériques, HORS de `MEDIA_ROOT`.

Aucune URL publique ne sert ces fichiers : seule une vue les livre, après `selectors.peut_lire`.
Le nom envoyé n'est jamais réutilisé (nom aléatoire), et le type est reconnu sur le contenu.
"""

import os
import uuid
import zipfile

from django.conf import settings
from django.core.files.storage import FileSystemStorage

from apps.common.services import ServiceError

EXTENSIONS = {"PDF": "pdf", "EPUB": "epub"}


class StockageProtege(FileSystemStorage):
    """Emplacement lu à chaque usage dans `settings.PROTEGE_ROOT` (suit `override_settings`)."""

    @property
    def base_location(self):
        return str(settings.PROTEGE_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):
        raise ValueError("Les documents protégés n'ont pas d'URL publique : passer par la vue de lecture.")


stockage_protege = StockageProtege()


def obtenir_stockage_protege():
    """Appelable donné au `FileField` : la migration référence la fonction, pas un chemin."""
    return stockage_protege


def nom_de_stockage(nature: str) -> str:
    return f"ressources/{uuid.uuid4().hex}.{EXTENSIONS[nature]}"


def _est_epub(fichier) -> bool:
    try:
        if not zipfile.is_zipfile(fichier):
            return False
        fichier.seek(0)
        with zipfile.ZipFile(fichier) as archive:
            return archive.read("mimetype").strip() == b"application/epub+zip"
    except (KeyError, zipfile.BadZipFile, OSError, RuntimeError):
        return False


def valider_fichier(fichier) -> tuple[str, int]:
    """Nature (`"PDF"` ou `"EPUB"`) et taille ; `ServiceError` sinon. Rembobine le fichier."""
    taille = fichier.size
    if not taille:
        raise ServiceError("Le fichier est vide.", code="fichier_vide")
    maximum = settings.RESSOURCE_TAILLE_MAX
    if taille > maximum:
        raise ServiceError(
            f"Fichier trop gros : {maximum / 1_048_576:.0f} Mo au plus.", code="fichier_trop_gros"
        )
    try:
        fichier.seek(0)
        if fichier.read(5) == b"%PDF-":
            return "PDF", taille
        fichier.seek(0)
        if _est_epub(fichier):
            return "EPUB", taille
    finally:
        fichier.seek(0)
    raise ServiceError("Seuls les fichiers PDF et EPUB sont acceptés.", code="type_non_accepte")
