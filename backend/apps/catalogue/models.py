"""Le catalogue : notices (ouvrages) et exemplaires papier.

Toute écriture passe par `services.py`, qui tient `Notice.texte_recherche` à jour.
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Case, Value, When

from apps.common.texte import normaliser

from .stockage import obtenir_stockage_protege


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


class Visibilite(models.TextChoices):
    PUBLIC = "PUBLIC", "Public"
    COMMUNAUTE = "COMMUNAUTE", "Communauté UDDM"
    RESTREINT = "RESTREINT", "Restreint"


class ModeAcces(models.TextChoices):
    LECTURE_SEULE = "LECTURE_SEULE", "Lecture en ligne seulement"
    TELECHARGEABLE = "TELECHARGEABLE", "Téléchargeable"


class NatureRessource(models.TextChoices):
    PDF = "PDF", "PDF"
    EPUB = "EPUB", "EPUB"
    LIEN = "LIEN", "Lien externe"


class RessourceNumerique(models.Model):
    """Document numérique d'une notice : fichier protégé (PDF, EPUB) ou lien externe.

    Qui le lit : `selectors.peut_lire`, seule règle. Écritures par `services.py`.
    """

    notice = models.ForeignKey(Notice, on_delete=models.CASCADE, related_name="ressources")
    libelle = models.CharField(max_length=150, default="Texte intégral")
    nature = models.CharField(max_length=10, choices=NatureRessource.choices)
    fichier = models.FileField(storage=obtenir_stockage_protege, upload_to="ressources/", max_length=200, blank=True)
    url = models.URLField(max_length=500, blank=True)
    taille = models.PositiveBigIntegerField(default=0)
    visibilite = models.CharField(max_length=15, choices=Visibilite.choices, default=Visibilite.COMMUNAUTE)
    categories = models.JSONField(default=list, blank=True)  # codes de comptes.Categorie, pour RESTREINT
    mode = models.CharField(max_length=15, choices=ModeAcces.choices, default=ModeAcces.LECTURE_SEULE)
    retiree = models.BooleanField(default=False)
    # Texte illisible (sauf personnel de la BU) jusqu'à cette date exclue ; la notice reste visible.
    embargo_jusqua = models.DateField("embargo jusqu'au", null=True, blank=True)
    ajoutee_le = models.DateTimeField(auto_now_add=True)
    ajoutee_par = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["notice", "pk"]
        verbose_name = "ressource numérique"
        verbose_name_plural = "ressources numériques"

    def __str__(self):
        return f"{self.libelle} — {self.notice}"

    @property
    def est_pdf(self) -> bool:
        return self.nature == NatureRessource.PDF


class ConsultationJournaliere(models.Model):
    """Compteur anonyme : ni identité ni adresse, un nombre par document et par jour."""

    ressource = models.ForeignKey(RessourceNumerique, on_delete=models.CASCADE, related_name="consultations")
    jour = models.DateField()
    nombre = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["ressource", "jour"], name="consultation_ressource_jour_unique")]


class Recolement(models.Model):
    """Campagne d'inventaire d'un site : on pointe à la douchette ce qui est en rayon. Écritures par `recolement.py`."""

    site = models.ForeignKey(Site, on_delete=models.PROTECT, related_name="recolements")
    ouvert_le = models.DateTimeField(auto_now_add=True)
    ouvert_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    clos_le = models.DateTimeField(null=True, blank=True)
    clos_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    manquants_declares_perdus = models.BooleanField(default=False)
    bilan_cloture = models.JSONField(default=dict, blank=True)  # bilan figé : les manquants passés PERDU n'y disparaissent pas
    # 1 tant que la campagne est ouverte, NULL ensuite (MariaDB ignore les contraintes conditionnelles, cf. Pret.en_cours_cle).
    ouvert_cle = models.GeneratedField(
        expression=Case(When(clos_le__isnull=True, then=Value(1)), default=None),
        output_field=models.SmallIntegerField(null=True),
        db_persist=True,
    )

    class Meta:
        verbose_name = "récolement"
        ordering = ["-ouvert_le", "-pk"]
        constraints = [models.UniqueConstraint(fields=["site", "ouvert_cle"], name="recolement_ouvert_unique")]

    def __str__(self):
        return f"Récolement {self.site} du {self.ouvert_le:%d/%m/%Y}"

    @property
    def ouvert(self) -> bool:
        return self.clos_le is None


class PointageRecolement(models.Model):
    recolement = models.ForeignKey(Recolement, on_delete=models.CASCADE, related_name="pointages")
    exemplaire = models.ForeignKey(Exemplaire, on_delete=models.CASCADE, related_name="+")
    vu_le = models.DateTimeField(auto_now_add=True)
    par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["recolement", "exemplaire"], name="pointage_recolement_unique")]
