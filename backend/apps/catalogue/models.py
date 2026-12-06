"""Le catalogue : notices (ouvrages) et exemplaires papier.

Toute écriture passe par `services.py`, qui tient `Notice.texte_recherche` à jour.
"""

import uuid

from django.conf import settings
from django.db import models

from apps.common.texte import normaliser


class TypeDocument(models.TextChoices):
    LIVRE = "LIVRE", "Livre"
    MEMOIRE = "MEMOIRE", "Mémoire"
    THESE = "THESE", "Thèse"
    COURS = "COURS", "Cours"
    REVUE = "REVUE", "Revue"
    ARTICLE = "ARTICLE", "Article"
    RAPPORT = "RAPPORT", "Rapport"


class StatutExemplaire(models.TextChoices):
    DISPONIBLE = "DISPONIBLE", "Disponible"
    PRETE = "PRETE", "Prêté"
    RESERVE = "RESERVE", "Réservé"
    EN_REPARATION = "EN_REPARATION", "En réparation"
    PERDU = "PERDU", "Perdu"
    RETIRE = "RETIRE", "Retiré"


# Exemplaires qui ne font plus partie du fonds : jamais comptés.
HORS_FONDS = (StatutExemplaire.PERDU, StatutExemplaire.RETIRE)


class Site(models.Model):
    code = models.CharField(max_length=10, unique=True)
    libelle = models.CharField(max_length=150)
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ["libelle"]

    def __str__(self):
        return self.libelle


class Auteur(models.Model):
    nom = models.CharField(max_length=200)
    nom_normalise = models.CharField(max_length=200, unique=True, editable=False)

    class Meta:
        ordering = ["nom"]

    def save(self, *args, **kwargs):
        self.nom_normalise = normaliser(self.nom)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nom


class Sujet(models.Model):
    libelle = models.CharField(max_length=150)
    libelle_normalise = models.CharField(max_length=150, unique=True, editable=False)

    class Meta:
        ordering = ["libelle"]

    def save(self, *args, **kwargs):
        self.libelle_normalise = normaliser(self.libelle)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.libelle


class Notice(models.Model):
    titre = models.CharField(max_length=300)
    sous_titre = models.CharField(max_length=300, blank=True)
    auteurs = models.ManyToManyField(Auteur, through="NoticeAuteur", blank=True, related_name="notices")
    editeur = models.CharField("éditeur", max_length=200, blank=True)
    annee = models.PositiveSmallIntegerField("année", null=True, blank=True)
    isbn = models.CharField("ISBN", max_length=13, blank=True, db_index=True)
    langue = models.CharField(max_length=30, default="Français")
    type_document = models.CharField("type de document", max_length=10, choices=TypeDocument.choices, default=TypeDocument.LIVRE)
    cote = models.CharField(max_length=50, blank=True)
    resume = models.TextField("résumé", blank=True)
    couverture = models.ImageField(upload_to="couvertures/", blank=True)
    sujets = models.ManyToManyField(Sujet, blank=True, related_name="notices")
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)
    texte_recherche = models.TextField(blank=True, editable=False)

    class Meta:
        ordering = ["titre"]

    def __str__(self):
        return self.titre

    def auteurs_ordonnes(self) -> list:
        return [lien.auteur for lien in self.auteurs_lies.select_related("auteur").order_by("rang")]

    def recalculer_texte_recherche(self) -> None:
        morceaux = [self.titre, self.sous_titre, self.editeur, self.isbn, self.cote, self.resume]
        morceaux += [a.nom for a in self.auteurs_ordonnes()]
        morceaux += [s.libelle for s in self.sujets.all()]
        self.texte_recherche = " ".join(m for m in (normaliser(x) for x in morceaux) if m)
        Notice.objects.filter(pk=self.pk).update(texte_recherche=self.texte_recherche)


class NoticeAuteur(models.Model):
    notice = models.ForeignKey(Notice, on_delete=models.CASCADE, related_name="auteurs_lies")
    auteur = models.ForeignKey(Auteur, on_delete=models.PROTECT, related_name="+")
    rang = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["rang"]
        constraints = [models.UniqueConstraint(fields=["notice", "rang"], name="notice_auteur_rang_unique")]


class Exemplaire(models.Model):
    notice = models.ForeignKey(Notice, on_delete=models.CASCADE, related_name="exemplaires")
    code_barres = models.CharField("code-barres", max_length=20, unique=True)
    site = models.ForeignKey(Site, on_delete=models.PROTECT, related_name="exemplaires")
    cote = models.CharField(max_length=50, blank=True)
    etat = models.CharField("état", max_length=200, blank=True)
    statut = models.CharField(max_length=15, choices=StatutExemplaire.choices, default=StatutExemplaire.DISPONIBLE)
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code_barres"]

    def __str__(self):
        return self.code_barres

    @property
    def cote_effective(self) -> str:
        return self.cote or self.notice.cote


class Compteur(models.Model):
    """Compteur nommé, incrémenté sous verrou (`select_for_update`) par les services."""

    nom = models.CharField(max_length=30, unique=True)
    valeur = models.PositiveIntegerField(default=0)


class ImportEnAttente(models.Model):
    """Aperçu d'import validé, en attente de confirmation.

    Le jeton est consommé (ligne supprimée sous verrou) avant d'importer : deux clics sur
    « Confirmer », ou deux onglets, n'importent le fichier qu'une fois. Purgé après 24 h.
    """

    jeton = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    cree_le = models.DateTimeField(auto_now_add=True)
    donnees = models.JSONField()
