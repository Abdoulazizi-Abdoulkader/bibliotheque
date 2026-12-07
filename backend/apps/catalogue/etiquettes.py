"""Planches d'étiquettes code-barres : A4, 3 × 8 étiquettes de 70 × 37 mm.

Format des planches autocollantes courantes (aucune marge latérale, 0,5 mm en
haut et en bas). `depart` permet de reprendre une planche déjà entamée.
"""

from io import BytesIO

from reportlab.graphics.barcode.code128 import Code128
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

COLONNES, LIGNES = 3, 8
ETIQUETTES_PAR_PAGE = COLONNES * LIGNES
LARGEUR, HAUTEUR = 70 * mm, 37 * mm
MARGE_HAUT = 0.5 * mm
TITRE_MAX = 40
MENTION = "BU UDDM"


def _position(index: int) -> tuple[float, float]:
    """Coin inférieur gauche de l'étiquette `index` (0..23) sur la page."""
    ligne, colonne = divmod(index, COLONNES)
    x = colonne * LARGEUR
    y = A4[1] - MARGE_HAUT - (ligne + 1) * HAUTEUR
    return x, y


def _tronquer(texte: str) -> str:
    return texte if len(texte) <= TITRE_MAX else texte[: TITRE_MAX - 1].rstrip() + "…"


def _dessiner(canvas: Canvas, exemplaire, x: float, y: float) -> None:
    code = Code128(exemplaire.code_barres, barHeight=12 * mm, barWidth=0.33 * mm, quiet=False)
    code.drawOn(canvas, x + (LARGEUR - code.width) / 2, y + 18 * mm)
    canvas.setFont("Helvetica-Bold", 9)
    canvas.drawCentredString(x + LARGEUR / 2, y + 14 * mm, exemplaire.code_barres)
    canvas.setFont("Helvetica", 8)
    canvas.drawCentredString(x + LARGEUR / 2, y + 10 * mm, exemplaire.cote_effective or "")
    canvas.drawCentredString(x + LARGEUR / 2, y + 6.5 * mm, _tronquer(exemplaire.notice.titre))
    canvas.setFont("Helvetica-Oblique", 6.5)
    canvas.drawCentredString(x + LARGEUR / 2, y + 3 * mm, MENTION)


def planche_pdf(exemplaires: list, depart: int = 1) -> bytes:
    if not exemplaires:
        raise ValueError("Aucun exemplaire à étiqueter.")
    if not 1 <= depart <= ETIQUETTES_PAR_PAGE:
        raise ValueError(f"La première étiquette libre doit être entre 1 et {ETIQUETTES_PAR_PAGE}.")
    tampon = BytesIO()
    # Sans compression : la taille importe peu, et le texte reste lisible dans le fichier.
    canvas = Canvas(tampon, pagesize=A4, pageCompression=0)
    canvas.setTitle("Étiquettes — Bibliothèque UDDM")
    case = depart - 1
    for exemplaire in exemplaires:
        if case == ETIQUETTES_PAR_PAGE:
            canvas.showPage()
            case = 0
        _dessiner(canvas, exemplaire, *_position(case))
        case += 1
    canvas.showPage()
    canvas.save()
    return tampon.getvalue()
