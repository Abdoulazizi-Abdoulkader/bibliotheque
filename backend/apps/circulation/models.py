"""La circulation des exemplaires papier : règles, prêts, réservations, suspensions.

Toute écriture passe par `services.py`. Les statuts `PRETE` et `RESERVE` d'un
exemplaire ne sont posés que par ce module.
"""

from django.conf import settings
from django.db import models
from django.db.models import Case, Value, When
from django.utils import timezone

from apps.catalogue.models import Exemplaire, Notice, TypeDocument
from apps.comptes.models import Categorie

# Catégories qui empruntent (une règle générale chacune).
CATEGORIES_EMPRUNTEUSES = (Categorie.ETUDIANT, Categorie.ENSEIGNANT, Categorie.PAT)


class RegleCirculation(models.Model):
    """Règle par catégorie de lecteur ; `type_document` vide = règle générale.

    Le quota (`max_prets`) se lit toujours sur la règle générale ; la durée et
    les renouvellements, sur la règle du type de document si elle existe.
    """

    categorie = models.CharField("catégorie", max_length=20, choices=Categorie.choices)
    type_document = models.CharField("type de document", max_length=10, choices=TypeDocument.choices, blank=True)
    max_prets = models.PositiveSmallIntegerField("prêts simultanés")
    duree_jours = models.PositiveSmallIntegerField("durée (jours)")
    renouvellements = models.PositiveSmallIntegerField()

    class Meta:
        verbose_name = "règle de circulation"
        verbose_name_plural = "règles de circulation"
        ordering = ["categorie", "type_document"]
        constraints = [models.UniqueConstraint(fields=["categorie", "type_document"], name="regle_categorie_type_unique")]

    def __str__(self):
        return f"{self.get_categorie_display()} — {self.get_type_document_display() or 'tous documents'}"


class Pret(models.Model):
    exemplaire = models.ForeignKey(Exemplaire, on_delete=models.PROTECT, related_name="prets")
    # NULL une fois le prêt anonymisé (`conservation.anonymiser`, 12 mois après le retour).
    # PROTECT : un lecteur qui a des prêts ne se supprime pas (un prêt en cours perdrait son emprunteur).
    lecteur = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="prets")
    date_pret = models.DateTimeField(default=timezone.now)
    echeance = models.DateField("échéance")
    date_retour = models.DateTimeField(null=True, blank=True)
    renouvellements = models.PositiveSmallIntegerField(default=0)
    perdu = models.BooleanField(default=False)
    derniere_relance = models.DateField(null=True, blank=True)
    prete_par = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    rendu_par = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # Copiés du lecteur au moment du prêt : les statistiques gardent l'état de ce jour-là,
    # et survivent à l'anonymisation du prêt.
    categorie_lecteur = models.CharField("catégorie du lecteur", max_length=20, choices=Categorie.choices, blank=True)
    entite_code = models.CharField(max_length=50, blank=True)
    entite_libelle = models.CharField(max_length=200, blank=True)
    cycle = models.CharField(max_length=50, blank=True)
    # 1 tant que le prêt est en cours, NULL ensuite. MariaDB n'a pas d'index partiel (une
    # UniqueConstraint(condition=…) y serait ignorée) : l'unicité (exemplaire, en_cours_cle)
    # tient lieu de « un seul prêt en cours par exemplaire », les NULL ne se heurtant pas.
    en_cours_cle = models.GeneratedField(
        expression=Case(When(date_retour__isnull=True, then=Value(1)), default=None),
        output_field=models.SmallIntegerField(null=True),
        db_persist=True,
    )

    class Meta:
        verbose_name = "prêt"
        ordering = ["-date_pret", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["exemplaire", "en_cours_cle"], name="pret_en_cours_unique"),
        ]

    def __str__(self):
        return f"{self.exemplaire} → {self.lecteur or 'lecteur anonymisé'}"

    @property
    def en_cours(self) -> bool:
        return self.date_retour is None

    def jours_de_retard(self, jour=None) -> int:
        """Jours d'ouverture écoulés après l'échéance (0 si à l'heure) : une BU fermée ne crée pas de retard."""
        from .calendrier import echeance_effective, jours_ouverts_entre

        return jours_ouverts_entre(echeance_effective(self.echeance), jour or timezone.localdate())


class StatutReservation(models.TextChoices):
    EN_ATTENTE = "EN_ATTENTE", "En attente"
    MISE_DE_COTE = "MISE_DE_COTE", "Mise de côté"
    HONOREE = "HONOREE", "Honorée"
    ANNULEE = "ANNULEE", "Annulée"
    EXPIREE = "EXPIREE", "Expirée"


ACTIVES = (StatutReservation.EN_ATTENTE, StatutReservation.MISE_DE_COTE)


class Reservation(models.Model):
    notice = models.ForeignKey(Notice, on_delete=models.CASCADE, related_name="reservations")
    # NULL une fois la réservation close anonymisée (gardée pour les statistiques).
    lecteur = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="reservations")
    creee_le = models.DateTimeField(default=timezone.now)
    statut = models.CharField(max_length=15, choices=StatutReservation.choices, default=StatutReservation.EN_ATTENTE)
    exemplaire = models.ForeignKey(Exemplaire, null=True, blank=True, on_delete=models.SET_NULL, related_name="reservations")
    mise_de_cote_le = models.DateTimeField(null=True, blank=True)
    expire_le = models.DateField(null=True, blank=True)
    # 1 tant que la réservation est active, NULL ensuite (même raison que `Pret.en_cours_cle`).
    active_cle = models.GeneratedField(
        expression=Case(When(statut__in=list(ACTIVES), then=Value(1)), default=None),
        output_field=models.SmallIntegerField(null=True),
        db_persist=True,
    )

    class Meta:
        verbose_name = "réservation"
        ordering = ["creee_le", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["notice", "lecteur", "active_cle"], name="reservation_active_unique"),
        ]

    def __str__(self):
        return f"{self.notice} — {self.lecteur or 'lecteur anonymisé'} ({self.get_statut_display()})"

    @property
    def active(self) -> bool:
        return self.statut in ACTIVES


class Suspension(models.Model):
    lecteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="suspensions")
    debut = models.DateField("début")
    fin = models.DateField()
    motif = models.CharField(max_length=200)
    pret = models.ForeignKey(Pret, null=True, blank=True, on_delete=models.SET_NULL, related_name="suspensions")
    levee_le = models.DateTimeField("levée le", null=True, blank=True)
    levee_par = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    motif_levee = models.CharField("motif de la levée", max_length=200, blank=True)

    class Meta:
        ordering = ["-fin", "-pk"]

    def __str__(self):
        return f"{self.lecteur} du {self.debut:%d/%m/%Y} au {self.fin:%d/%m/%Y}"


class Fermeture(models.Model):
    """Période où la bibliothèque est fermée (férié, vacances), bornes comprises."""

    debut = models.DateField("début")
    fin = models.DateField()
    motif = models.CharField(max_length=150)

    class Meta:
        ordering = ["-debut", "-pk"]

    def __str__(self):
        return f"{self.motif} ({self.debut:%d/%m/%Y} – {self.fin:%d/%m/%Y})"
