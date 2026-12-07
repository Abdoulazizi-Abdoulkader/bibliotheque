"""Récolement : inventaire d'un site par pointage à la douchette.

Un exemplaire pointé est **vu**. Au bilan, les exemplaires prêtés ou réservés comptent présents (ils ne sont pas en
rayon, mais la circulation sait où ils sont) ; seuls les `DISPONIBLE` non vus sont **manquants**. Un exemplaire perdu
ou retiré retrouvé est remis `DISPONIBLE` par `services.changer_statut`, qui émet `exemplaires_en_rayon`.
"""

from io import BytesIO
from xml.sax.saxutils import escape

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.circulation.guichet import normaliser_code
from apps.common.journal import journaliser
from apps.common.services import ServiceError

from .models import HORS_FONDS, Exemplaire, PointageRecolement, Recolement, StatutExemplaire as S
from .services import STATUTS_CIRCULATION, _exiger_admin, changer_statut, exiger_droit


def ouvrir(site, *, par) -> Recolement:
    _exiger_admin(par)
    if Recolement.objects.filter(site=site, clos_le__isnull=True).exists():
        raise ServiceError(f"Un récolement est déjà ouvert pour {site.libelle}.", code="recolement_deja_ouvert")
    try:
        with transaction.atomic():
            r = Recolement.objects.create(site=site, ouvert_par=par)
    except IntegrityError:  # deux ouvertures simultanées : la contrainte tranche
        raise ServiceError(f"Un récolement est déjà ouvert pour {site.libelle}.", code="recolement_deja_ouvert") from None
    journaliser("recolement_ouvert", acteur=par, objet=r, details=site.code)
    return r


def _verrouiller_ouvert(recolement: Recolement) -> Recolement:
    r = Recolement.objects.select_for_update().select_related("site").get(pk=recolement.pk)
    if r.clos_le is not None:
        raise ServiceError("Ce récolement est clos.", code="recolement_clos")
    return r


@transaction.atomic
def pointer(recolement: Recolement, code: str, *, par) -> dict:
    exiger_droit(par)
    r = _verrouiller_ouvert(recolement)
    code = normaliser_code(code)
    ex = Exemplaire.objects.select_related("site", "notice").filter(code_barres=code).first() if code else None
    if ex is None:
        return {"statut": "inconnu", "exemplaire": None, "message": f"Code inconnu : {code or '(vide)'}."}
    if ex.site_id != r.site_id:
        return {
            "statut": "autre_site", "exemplaire": ex,
            "message": f"{ex.code_barres} appartient au site {ex.site.code} ({ex.site.libelle}) : mettez-le de côté pour retour.",
        }
    statut = "vu"
    if ex.statut in HORS_FONDS:
        ancien = ex.get_statut_display().lower()
        ex = changer_statut(ex, S.DISPONIBLE, par=par, motif=f"Retrouvé au récolement du {r.ouvert_le:%d/%m/%Y}")
        statut, message = "retrouve", f"{ex.code_barres} — {ex.notice.titre} : retrouvé ({ancien}) et remis en rayon."
    _, cree = PointageRecolement.objects.get_or_create(recolement=r, exemplaire=ex, defaults={"par": par})
    if statut == "retrouve":
        return {"statut": statut, "exemplaire": ex, "message": message}
    if not cree:
        return {"statut": "deja_vu", "exemplaire": ex, "message": f"{ex.code_barres} — {ex.notice.titre} : déjà pointé."}
    message = f"{ex.code_barres} — {ex.notice.titre} : vu."
    if ex.statut in STATUTS_CIRCULATION:
        message += f" Attention : il est enregistré comme {ex.get_statut_display().lower()}, vérifiez au guichet."
    return {"statut": "vu", "exemplaire": ex, "message": message}


def noter_mouvements(exemplaires) -> None:
    """Exemplaires revenus en rayon pendant une campagne ouverte sur leur site (retour, ajout, fin de réparation) :
    ils sont présents, on les compte vus. Appelé par le signal `exemplaires_en_rayon` et par
    `circulation.services.mettre_de_cote` ; ne lève jamais (le récolement ne doit pas casser un retour)."""
    try:
        exemplaires = [e for e in exemplaires if getattr(e, "pk", None)]
        if not exemplaires:
            return
        ouverts = dict(
            Recolement.objects.filter(clos_le__isnull=True, site_id__in={e.site_id for e in exemplaires}).values_list("site_id", "pk")
        )
        for e in exemplaires:
            if e.site_id in ouverts:
                PointageRecolement.objects.get_or_create(recolement_id=ouverts[e.site_id], exemplaire_id=e.pk)
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger(__name__).warning("Pointage automatique du récolement impossible", exc_info=True)


def bilan(recolement: Recolement, *, limite: int | None = None) -> dict:
    """`limite` : nombre de manquants chargés (l'écran n'en montre que 200) ; `nb_manquants` est toujours exact."""
    fonds = Exemplaire.objects.filter(site=recolement.site).exclude(statut__in=HORS_FONDS)
    vus = PointageRecolement.objects.filter(recolement=recolement).values("exemplaire_id")
    non_vus = fonds.exclude(pk__in=vus)
    manquants = non_vus.filter(statut=S.DISPONIBLE).select_related("notice").order_by("code_barres")
    liste = list(manquants[:limite] if limite is not None else manquants)
    return {
        "vus": PointageRecolement.objects.filter(recolement=recolement).count(),
        "presents_en_circulation": non_vus.filter(statut__in=STATUTS_CIRCULATION).count(),
        "en_reparation": non_vus.filter(statut=S.EN_REPARATION).count(),
        "manquants": liste,
        "nb_manquants": len(liste) if limite is None else manquants.count(),
        "total": fonds.count(),
    }


def _fige(b: dict) -> dict:
    return {
        **{k: b[k] for k in ("vus", "presents_en_circulation", "en_reparation", "total", "nb_manquants")},
        "manquants": [{"code_barres": e.code_barres, "titre": e.notice.titre, "cote": e.cote_effective} for e in b["manquants"]],
    }


@transaction.atomic
def cloturer(recolement: Recolement, *, par, declarer_perdus: bool) -> dict:
    _exiger_admin(par)
    r = _verrouiller_ouvert(recolement)
    b = bilan(r)
    if declarer_perdus:
        motif = f"Récolement du {timezone.localdate():%d/%m/%Y}"
        verrouilles = Exemplaire.objects.select_for_update().filter(pk__in=[e.pk for e in b["manquants"]], statut=S.DISPONIBLE)
        for ex in verrouilles:  # un exemplaire prêté entre le bilan et la clôture n'est pas touché
            changer_statut(ex, S.PERDU, par=par, motif=motif)
    r.clos_le, r.clos_par, r.manquants_declares_perdus = timezone.now(), par, declarer_perdus
    r.bilan_cloture = _fige(b)
    r.save(update_fields=["clos_le", "clos_par", "manquants_declares_perdus", "bilan_cloture"])
    journaliser(
        "recolement_clos", acteur=par, objet=r,
        details=f"{r.site.code} : {b['vus']} vus, {len(b['manquants'])} manquants" + (" déclarés perdus" if declarer_perdus else ""),
    )
    recolement.clos_le = r.clos_le
    return b


def bilan_affiche(recolement: Recolement, *, limite: int | None = None) -> dict:
    """Bilan figé d'une campagne close, sinon calculé ; manquants sous forme de dictionnaires."""
    if recolement.clos_le is not None and recolement.bilan_cloture:
        b = dict(recolement.bilan_cloture)
        b.setdefault("nb_manquants", len(b["manquants"]))
        return b
    return _fige(bilan(recolement, limite=limite))


def bilan_pdf(recolement: Recolement) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    b = bilan_affiche(recolement)
    styles = getSampleStyleSheet()
    flux = BytesIO()
    doc = SimpleDocTemplate(flux, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, title="Bilan de récolement")
    etat = (
        f"Clos le {timezone.localtime(recolement.clos_le):%d/%m/%Y}"
        + (" — manquants déclarés perdus" if recolement.manquants_declares_perdus else " — manquants laissés en l'état")
        if recolement.clos_le else "En cours (bilan provisoire)"
    )
    elements = [
        Paragraph(f"Bilan de récolement — {escape(recolement.site.libelle)}", styles["Title"]),
        Paragraph(f"Ouvert le {timezone.localtime(recolement.ouvert_le):%d/%m/%Y}. {etat}.", styles["Normal"]),
        Spacer(1, 6 * mm),
        Table([
            ["Exemplaires attendus", b["total"]], ["Vus en rayon", b["vus"]],
            ["Prêtés ou réservés (présents)", b["presents_en_circulation"]], ["En réparation", b["en_reparation"]],
            ["Manquants", b["nb_manquants"]],
        ], colWidths=[90 * mm, 30 * mm], style=TableStyle([("GRID", (0, 0), (-1, -1), 0.5, "#999999")])),
        Spacer(1, 6 * mm),
    ]
    if b["manquants"]:
        elements.append(Paragraph("Exemplaires manquants", styles["Heading2"]))
        lignes = [["Code-barres", "Cote", "Titre"]] + [
            [m["code_barres"], Paragraph(escape(m["cote"] or ""), styles["Normal"]), Paragraph(escape(m["titre"][:200]), styles["Normal"])]
            for m in b["manquants"]
        ]
        elements.append(Table(lignes, colWidths=[30 * mm, 35 * mm, 115 * mm], repeatRows=1, style=TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, "#999999"), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ])))
    doc.build(elements)
    return flux.getvalue()
