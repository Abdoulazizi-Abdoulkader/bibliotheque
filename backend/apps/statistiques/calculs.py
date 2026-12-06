"""Indicateurs de la bibliothèque sur une période (lecture seule, aucune donnée nominative).

Les prêts sont comptés par les champs copiés au moment du prêt (catégorie, entité) : un
lecteur qui change de faculté ou un prêt anonymisé ne modifie pas une statistique passée.
"""

from collections import Counter
from datetime import date, datetime, time, timedelta

from django.db.models import Count, Sum
from django.utils import timezone

from apps.catalogue.models import HORS_FONDS, ConsultationJournaliere, Exemplaire, Notice, RessourceNumerique, StatutExemplaire
from apps.circulation.models import Pret, Reservation, StatutReservation
from apps.comptes.models import Categorie

PALMARES = 10


def periode_par_defaut(jour: date | None = None) -> tuple[date, date]:
    """L'année universitaire (1er octobre → 30 septembre) qui contient `jour`."""
    jour = jour or timezone.localdate()
    annee = jour.year if jour.month >= 10 else jour.year - 1
    return date(annee, 10, 1), date(annee + 1, 9, 30)


def _bornes(debut: date, fin: date) -> tuple[datetime, datetime]:
    """Du début du premier jour (heure de Niamey) au début du lendemain du dernier."""
    return timezone.make_aware(datetime.combine(debut, time.min)), timezone.make_aware(datetime.combine(fin + timedelta(days=1), time.min))


def _mois(debut: date, fin: date) -> list[str]:
    mois, courant = [], date(debut.year, debut.month, 1)
    while courant <= fin:
        mois.append(f"{courant:%Y-%m}")
        courant = date(courant.year + courant.month // 12, courant.month % 12 + 1, 1)
    return mois


def _par_mois(qs, champ: str) -> dict[str, int]:
    # Regroupé ici plutôt que par TruncMonth : sous MySQL, celui-ci passe par CONVERT_TZ, qui rend
    # NULL si les tables de fuseaux du serveur ne sont pas chargées (cas courant en mutualisé).
    return dict(Counter(f"{timezone.localtime(v):%Y-%m}" for v in qs.values_list(champ, flat=True)))


def calculer(debut: date, fin: date) -> dict:
    de, a = _bornes(debut, fin)
    prets = Pret.objects.filter(date_pret__gte=de, date_pret__lt=a)
    retours = Pret.objects.filter(date_retour__gte=de, date_retour__lt=a)

    nb_prets, nb_retours = _par_mois(prets, "date_pret"), _par_mois(retours, "date_retour")
    libelles = dict(Categorie.choices)

    en_retard = sum(1 for r, e in retours.values_list("date_retour", "echeance") if timezone.localdate(r) > e)
    total_retours = retours.count()

    reservations = Reservation.objects.filter(creee_le__gte=de, creee_le__lt=a)
    par_statut = dict(reservations.values_list("statut").annotate(n=Count("pk")))

    return {
        "debut": debut,
        "fin": fin,
        "prets_par_mois": [{"mois": m, "prets": nb_prets.get(m, 0), "retours": nb_retours.get(m, 0)} for m in _mois(debut, fin)],
        "prets_par_categorie": [
            {"categorie": libelles.get(l["categorie_lecteur"]) or "Non renseignée", "prets": l["n"]}
            for l in prets.values("categorie_lecteur").annotate(n=Count("pk")).order_by("-n", "categorie_lecteur")
        ],
        "prets_par_entite": [
            {"entite": l["entite_libelle"] or "Non renseignée", "prets": l["n"]}
            for l in prets.values("entite_libelle").annotate(n=Count("pk")).order_by("-n", "entite_libelle")
        ],
        "plus_empruntes": [
            {"titre": l["exemplaire__notice__titre"], "prets": l["n"]}
            for l in prets.values("exemplaire__notice", "exemplaire__notice__titre").annotate(n=Count("pk"))
            .order_by("-n", "exemplaire__notice__titre")[:PALMARES]
        ],
        "plus_consultes": [
            {"titre": l["ressource__notice__titre"], "document": l["ressource__libelle"], "consultations": l["n"]}
            for l in ConsultationJournaliere.objects.filter(jour__gte=debut, jour__lte=fin)
            .values("ressource", "ressource__notice__titre", "ressource__libelle").annotate(n=Sum("nombre"))
            .order_by("-n", "ressource__notice__titre")[:PALMARES]
        ],
        "retards": {
            "retours": total_retours,
            "rendus_en_retard": en_retard,
            "taux": round(en_retard / total_retours, 3) if total_retours else 0.0,
        },
        "reservations": {
            "creees": reservations.count(),
            "honorees": par_statut.get(StatutReservation.HONOREE, 0),
            "expirees": par_statut.get(StatutReservation.EXPIREE, 0),
            "annulees": par_statut.get(StatutReservation.ANNULEE, 0),
        },
        "fonds": _fonds(),
        "lecteurs_actifs": prets.filter(lecteur__isnull=False).values("lecteur").distinct().count(),
    }


def _fonds() -> dict:
    """État du fonds aujourd'hui (indépendant de la période)."""
    statuts = dict(StatutExemplaire.choices)
    return {
        "notices": Notice.objects.count(),
        "exemplaires_par_statut": [
            {"statut": statuts[l["statut"]], "exemplaires": l["n"]}
            for l in Exemplaire.objects.values("statut").annotate(n=Count("pk")).order_by("statut")
        ],
        "exemplaires_par_site": [
            {"site": l["site__libelle"], "exemplaires": l["n"]}
            for l in Exemplaire.objects.exclude(statut__in=HORS_FONDS).values("site__libelle").annotate(n=Count("pk")).order_by("site__libelle")
        ],
        "ressources_numeriques": RessourceNumerique.objects.filter(retiree=False).count(),
    }
