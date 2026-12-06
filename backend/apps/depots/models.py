"""Dépôt d'un mémoire ou d'une thèse par son auteur, validé par la BU.

Toute écriture passe par `services.py`. Le PDF est rangé dans le stockage protégé, sous un nom
aléatoire ; seuls le déposant et le personnel de la BU le lisent avant validation.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.catalogue.models import Notice
from apps.catalogue.stockage import obtenir_stockage_protege


class TypeDepot(models.TextChoices):
    MEMOIRE = "MEMOIRE", "Mémoire"
    THESE = "THESE", "Thèse"


class Diffusion(models.TextChoices):
    PUBLIC = "PUBLIC", "Accès libre sur Internet"
    COMMUNAUTE = "COMMUNAUTE", "Communauté UDDM"
    SIGNALEMENT = "SIGNALEMENT", "Notice seule : texte non diffusé en ligne"


# Du plus fermé au plus ouvert : la BU peut restreindre la diffusion choisie, jamais l'élargir.
ORDRE_DIFFUSION = (Diffusion.SIGNALEMENT, Diffusion.COMMUNAUTE, Diffusion.PUBLIC)


class Licence(models.TextChoices):
    TOUS_DROITS = "TOUS_DROITS", "Tous droits réservés"
    CC_BY = "CC_BY", "Creative Commons BY (attribution)"
    CC_BY_SA = "CC_BY_SA", "Creative Commons BY-SA (partage dans les mêmes conditions)"
    CC_BY_NC = "CC_BY_NC", "Creative Commons BY-NC (pas d'utilisation commerciale)"
    CC_BY_NC_ND = "CC_BY_NC_ND", "Creative Commons BY-NC-ND (pas d'utilisation commerciale ni de modification)"


class StatutDepot(models.TextChoices):
    SOUMIS = "SOUMIS", "Soumis, en attente de la BU"
    A_CORRIGER = "A_CORRIGER", "À corriger"
    VALIDE = "VALIDE", "Validé"
    REFUSE = "REFUSE", "Refusé"
    RETIRE = "RETIRE", "Retiré"


MODIFIABLES = (StatutDepot.SOUMIS, StatutDepot.A_CORRIGER)
EMBARGOS_MOIS = (0, 6, 12, 24, 60)


class Depot(models.Model):
    deposant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="depots")
    type_document = models.CharField("type", max_length=10, choices=TypeDepot.choices)
    titre = models.CharField(max_length=300)
    sous_titre = models.CharField(max_length=300, blank=True)
    resume = models.TextField("résumé")
    mots_cles = models.JSONField("mots-clés", default=list)
    langue = models.CharField(max_length=30, default="Français")
    date_soutenance = models.DateField("date de soutenance")
    directeur = models.CharField(max_length=200)
    co_auteurs = models.JSONField("co-auteurs", default=list, blank=True)
    # Copiés du lecteur au dépôt.
    entite_code = models.CharField(max_length=50, blank=True)
    entite_libelle = models.CharField(max_length=200, blank=True)
    section_libelle = models.CharField(max_length=200, blank=True)
    cycle = models.CharField(max_length=50, blank=True)
    fichier = models.FileField(storage=obtenir_stockage_protege, upload_to="depots/", max_length=200)
    taille = models.PositiveBigIntegerField(default=0)
    diffusion = models.CharField(max_length=15, choices=Diffusion.choices, default=Diffusion.COMMUNAUTE)
    licence = models.CharField(max_length=15, choices=Licence.choices, default=Licence.TOUS_DROITS)
    embargo_mois = models.PositiveSmallIntegerField("embargo (mois)", default=0)
    motif_embargo = models.CharField("motif de l'embargo", max_length=300, blank=True)
    consentement_version = models.CharField(max_length=20)
    consenti_le = models.DateTimeField(default=timezone.now)
    statut = models.CharField(max_length=15, choices=StatutDepot.choices, default=StatutDepot.SOUMIS)
    motif_decision = models.TextField("motif de la décision", blank=True)
    traite_par = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    notice = models.ForeignKey(Notice, null=True, blank=True, on_delete=models.SET_NULL, related_name="depots")
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "dépôt"
        ordering = ["-cree_le", "-pk"]

    def __str__(self):
        return f"{self.titre} ({self.get_statut_display()})"

    @property
    def modifiable(self) -> bool:
        return self.statut in MODIFIABLES
