"""Formes JSON de l'API v1 (contrat : `docs/api-v1.md`). Des fonctions simples : lecture seule."""

from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone

from apps.catalogue.models import HORS_FONDS, RessourceNumerique, StatutExemplaire
from apps.circulation.services import rang_dans_la_file
from apps.common.adresses import absolue


def annoter(notices):
    """Comptes d'exemplaires et présence d'un document numérique, en une requête."""
    return notices.annotate(
        nb_exemplaires=Count("exemplaires", filter=~Q(exemplaires__statut__in=HORS_FONDS), distinct=True),
        nb_disponibles=Count("exemplaires", filter=Q(exemplaires__statut=StatutExemplaire.DISPONIBLE), distinct=True),
        a_numerique=Exists(RessourceNumerique.objects.filter(notice=OuterRef("pk"), retiree=False)),
    )


def _date(valeur):
    return valeur.isoformat() if valeur else None


def notice_resume(n, request) -> dict:
    return {
        "id": n.pk,
        "titre": n.titre,
        "sous_titre": n.sous_titre,
        "auteurs": [lien.auteur.nom for lien in n.auteurs_lies.all()],
        "annee": n.annee,
        "type_document": n.type_document,
        "type_libelle": n.get_type_document_display(),
        "couverture": absolue(request, n.couverture.url) if n.couverture else None,
        "exemplaires_disponibles": n.nb_disponibles,
        "exemplaires": n.nb_exemplaires,
        "numerique": n.a_numerique,
    }


def notice_detail(n, request, *, disponibilite, documents, etat) -> dict:
    return {
        **notice_resume(n, request),
        "editeur": n.editeur,
        "isbn": n.isbn,
        "langue": n.langue,
        "cote": n.cote,
        "resume": n.resume,
        "sujets": [s.libelle for s in n.sujets.all()],
        "disponibilite": [
            {"site_code": d["site"].code, "site": d["site"].libelle, "disponibles": d["disponibles"], "total": d["total"]}
            for d in disponibilite
        ],
        "ressources": [
            {
                "id": d["ressource"].pk,
                "libelle": d["ressource"].libelle,
                "nature": d["ressource"].nature,
                "taille": d["ressource"].taille,
                "mode": d["ressource"].mode,
                "lisible": d["lisible"],
                "raison": d["raison"],
            }
            for d in documents
        ],
        "reservation": etat,
    }


def etat_reservation(etat: dict | None) -> dict | None:
    if etat is None:
        return None
    r = etat["reservation"]
    return {
        "reservee": r is not None,
        "statut": r.statut if r else None,
        "rang": getattr(r, "rang", None) if r else None,
        "expire_le": _date(r.expire_le) if r else None,
        "site": str(r.exemplaire.site) if r and r.exemplaire_id else None,
        "peut_reserver": etat["peut_reserver"],
        "motif": etat["motif"],
    }


def pret(p) -> dict:
    return {
        "id": p.pk,
        "notice_id": p.exemplaire.notice_id,
        "titre": p.exemplaire.notice.titre,
        "code_barres": p.exemplaire.code_barres,
        "site": str(p.exemplaire.site),
        "echeance": _date(p.echeance),
        "jours_de_retard": getattr(p, "retard", p.jours_de_retard()),
        "renouvellements": p.renouvellements,
        "renouvelable": getattr(p, "renouvelable", False),
    }


def reservation(r) -> dict:
    return {
        "id": r.pk,
        "notice_id": r.notice_id,
        "titre": r.notice.titre,
        "statut": r.statut,
        "rang": r.rang if hasattr(r, "rang") else rang_dans_la_file(r),
        "site": str(r.exemplaire.site) if r.exemplaire_id else None,
        "expire_le": _date(r.expire_le),
    }


def compte(fiche: dict, historique) -> dict:
    l = fiche["lecteur"]
    return {
        "nom": l.nom_complet,
        "matricule": l.sub,
        "fournisseur": l.fournisseur,
        "categorie": l.categorie,
        "categorie_libelle": l.get_categorie_display(),
        "entite": l.entite_libelle,
        "section": l.section_libelle,
        "email": l.email,
        "motif_refus": fiche["motif_refus"],
        "suspendu_jusqua": _date(fiche["suspendu_jusqua"]),
        "max_prets": fiche["max_prets"],
        "prets": [pret(p) for p in fiche["prets"]],
        "reservations": [reservation(r) for r in fiche["reservations"]],
        "historique": [
            {"notice_id": p.exemplaire.notice_id, "titre": p.exemplaire.notice.titre, "date_pret": _date(timezone.localdate(p.date_pret)),
             "date_retour": _date(timezone.localdate(p.date_retour)), "perdu": p.perdu}
            for p in historique
        ],
    }
