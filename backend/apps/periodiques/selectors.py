from datetime import date, timedelta

from django.db.models import QuerySet
from django.utils import timezone

from .models import Numero

DELAI_RECLAMATION = timedelta(days=30)


def en_retard(jour: date | None = None) -> QuerySet:
    """Numéros attendus non reçus plus de 30 jours après leur date prévue, abonnements actifs seulement."""
    jour = jour or timezone.localdate()
    return (
        Numero.objects.filter(recu_le__isnull=True, abonnement__actif=True, date_prevue__lt=jour - DELAI_RECLAMATION)
        .select_related("abonnement__notice", "abonnement__site")
        .order_by("abonnement__fournisseur", "abonnement__notice__titre", "date_prevue")
    )


def numeros_recus(notice) -> QuerySet:
    return (
        Numero.objects.filter(abonnement__notice=notice, recu_le__isnull=False)
        .select_related("exemplaire__site")
        .order_by("-recu_le", "-pk")
    )
