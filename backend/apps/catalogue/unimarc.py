"""Export du catalogue en UNIMARC ISO 2709 (UTF-8), selon la convention Koha française.

Les longueurs et adresses du répertoire se comptent en **octets UTF-8** : un « Œ » ou un mot arabe compte pour
plusieurs. Les exemplaires perdus ou retirés ne sont pas exportés.
"""

from collections.abc import Iterable, Iterator

from django.db.models import Prefetch
from django.utils import timezone

from .models import HORS_FONDS, Exemplaire, Notice

FIN_ENREGISTREMENT, FIN_ZONE, SOUS_ZONE = "\x1d", "\x1e", "\x1f"
LANGUES = {"français": "fre", "anglais": "eng", "arabe": "ara", "haoussa": "hau", "allemand": "ger", "espagnol": "spa"}
ZONE_MAX = 9999  # 4 chiffres de longueur dans le répertoire
ENREGISTREMENT_MAX = 99999  # 5 chiffres dans le guide
LOT = 200


def _propre(texte) -> str:
    """Retire les séparateurs ISO 2709 et les sauts de ligne, qui casseraient l'enregistrement."""
    texte = str(texte or "")
    for c in (FIN_ENREGISTREMENT, FIN_ZONE, SOUS_ZONE):
        texte = texte.replace(c, "")
    return texte.replace("\r", " ").replace("\n", " ").replace("\t", " ").strip()


def _zone(indicateurs: str, *sous: tuple[str, object]) -> bytes | None:
    morceaux = [f"{SOUS_ZONE}{code}{_propre(valeur)}" for code, valeur in sous if _propre(valeur)]
    if not morceaux:
        return None
    brut = (indicateurs + "".join(morceaux)).encode()
    if len(brut) + 1 > ZONE_MAX:
        brut = brut[: ZONE_MAX - 1].decode(errors="ignore").encode()  # coupe sans briser un caractère
    return brut + FIN_ZONE.encode()


def _nom_prenom(nom: str) -> tuple[str, str]:
    nom, _, prenom = nom.partition(",")
    return nom.strip(), prenom.strip()


def _zone_100(notice: Notice) -> str:
    cree = timezone.localtime(notice.cree_le) if notice.cree_le else timezone.localtime()
    annee = f"{notice.annee:04d}" if notice.annee else "    "
    valeur = f"{cree:%Y%m%d}d{annee}    u  y0frey50      ba"
    assert len(valeur) == 36
    return valeur


def _auteurs(notice: Notice) -> list[str]:
    liens = sorted(notice.auteurs_lies.all(), key=lambda lien: lien.rang)
    return [lien.auteur.nom for lien in liens]


def _exemplaires(notice: Notice) -> list[Exemplaire]:
    cache = getattr(notice, "_prefetched_objects_cache", {})
    if "exemplaires" in cache:
        return list(notice.exemplaires.all())
    return list(notice.exemplaires.exclude(statut__in=HORS_FONDS).select_related("site").order_by("code_barres"))


def enregistrement(notice: Notice) -> bytes:
    auteurs = _auteurs(notice)
    langue = LANGUES.get((notice.langue or "").strip().lower(), "")
    zones: list[tuple[str, bytes | None]] = [
        ("001", (str(notice.pk) + FIN_ZONE).encode()),
        ("010", _zone("  ", ("a", notice.isbn))),
        ("100", _zone("  ", ("a", _zone_100(notice)))),
        ("101", _zone("0 ", ("a", langue))),
        ("200", _zone("1 ", ("a", notice.titre), ("e", notice.sous_titre),
                      ("f", " ; ".join(" ".join(p for p in reversed(_nom_prenom(a)) if p) for a in auteurs)))),
        ("210", _zone("  ", ("c", notice.editeur), ("d", notice.annee or ""))),
        ("330", _zone("  ", ("a", notice.resume))),
    ]
    zones += [("606", _zone("  ", ("a", s.libelle))) for s in notice.sujets.all()]
    zones.append(("676", _zone("  ", ("a", notice.cote))))
    for rang, auteur in enumerate(auteurs):
        nom, prenom = _nom_prenom(auteur)
        zones.append(("700" if rang == 0 else "701", _zone(" 1", ("a", nom), ("b", prenom))))
    zones += [
        ("995", _zone("  ", ("b", ex.site.code), ("f", ex.code_barres), ("k", ex.cote_effective), ("o", ex.statut)))
        for ex in _exemplaires(notice)
    ]
    zones = [(tag, donnees) for tag, donnees in zones if donnees]
    while True:
        brut = _assembler(zones)
        if len(brut) <= ENREGISTREMENT_MAX or zones[-1][0] != "995":
            return brut
        zones.pop()  # notice aux exemplaires innombrables : on laisse les derniers plutôt qu'un fichier illisible


def _assembler(zones: list[tuple[str, bytes]]) -> bytes:
    repertoire, donnees, position = [], [], 0
    for tag, champ in zones:
        repertoire.append(f"{tag}{len(champ):04d}{position:05d}".encode())
        donnees.append(champ)
        position += len(champ)
    base = 24 + 12 * len(zones) + 1
    longueur = base + position + 1
    guide = f"{longueur:05d}nam  22{base:05d}   450 ".encode()
    return guide + b"".join(repertoire) + FIN_ZONE.encode() + b"".join(donnees) + FIN_ENREGISTREMENT.encode()


def exporter(notices: Iterable[Notice]) -> Iterator[bytes]:
    """Flux d'enregistrements, notices relues par lots de 200 avec auteurs, sujets et exemplaires préchargés."""
    ids = list(notices.order_by("pk").values_list("pk", flat=True)) if hasattr(notices, "values_list") else [n.pk for n in notices]
    for i in range(0, len(ids), LOT):
        lot = (
            Notice.objects.filter(pk__in=ids[i:i + LOT]).order_by("pk")
            .prefetch_related(
                "auteurs_lies__auteur", "sujets",
                Prefetch("exemplaires", queryset=Exemplaire.objects.exclude(statut__in=HORS_FONDS).select_related("site").order_by("code_barres")),
            )
        )
        for notice in lot:
            yield enregistrement(notice)
