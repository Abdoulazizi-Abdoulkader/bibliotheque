"""Le lecteur : toute personne qui se connecte à la bibliothèque.

Un lecteur est identifié par le couple **(fournisseur, sub)**, jamais par le
matricule seul : l'eScolarité et l'ENT emploient tous deux le matricule comme
`sub`, et rien ne garantit qu'un étudiant et un agent n'en partagent pas un.
"""

from django.contrib.auth.models import AbstractUser
from django.db import models


class Fournisseur(models.TextChoices):
    ESCOLARITE = "escolarite", "eScolarité"
    ENT = "ent", "ENT (SysUDDM)"
    LOCAL = "local", "Compte local"


class Categorie(models.TextChoices):
    ETUDIANT = "ETUDIANT", "Étudiant"
    ENSEIGNANT = "ENSEIGNANT", "Enseignant"
    PAT = "PAT", "Personnel administratif et technique"
    EXTERIEUR = "EXTERIEUR", "Lecteur extérieur"
    TECHNIQUE = "TECHNIQUE", "Compte technique"


class Lecteur(AbstractUser):
    fournisseur = models.CharField(max_length=20, choices=Fournisseur.choices)
    sub = models.CharField("identifiant chez le fournisseur", max_length=64)
    nom_complet = models.CharField(max_length=200, blank=True)
    categorie = models.CharField(max_length=20, choices=Categorie.choices)
    entite_code = models.CharField(max_length=50, blank=True)
    entite_libelle = models.CharField(max_length=200, blank=True)
    section_code = models.CharField(max_length=50, blank=True)
    section_libelle = models.CharField(max_length=200, blank=True)
    cycle = models.CharField(max_length=50, blank=True)
    annee_academique = models.CharField(max_length=9, blank=True)
    inscrit_annee_courante = models.BooleanField(default=False)
    derniere_synchro = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "lecteur"
        constraints = [
            models.UniqueConstraint(fields=["fournisseur", "sub"], name="lecteur_fournisseur_sub_unique"),
        ]

    def save(self, *args, **kwargs):
        self.username = f"{self.fournisseur}:{self.sub}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nom_complet or self.username

    @property
    def peut_emprunter(self) -> bool:
        """Un étudiant n'emprunte que s'il est inscrit à l'année courante."""
        if not self.is_active or self.categorie == Categorie.TECHNIQUE:
            return False
        return self.categorie != Categorie.ETUDIANT or self.inscrit_annee_courante


class Module(models.TextChoices):
    BIBLIOTHECAIRE = "bibliothecaire", "Agent de la bibliothèque"
    ADMIN_BU = "admin_bu", "Chef de la bibliothèque"


class Habilitation(models.Model):
    """Droit octroyé localement par l'administration de la bibliothèque.

    Aucune fonction transmise par l'ENT (recteur, doyen…) ne confère de droit
    ici : seul un octroi explicite compte. Voir `habilitations.py`.
    """

    lecteur = models.ForeignKey(Lecteur, on_delete=models.CASCADE, related_name="habilitations")
    module = models.CharField(max_length=20, choices=Module.choices)
    accorde_par = models.ForeignKey(
        Lecteur, null=True, blank=True, on_delete=models.SET_NULL, related_name="habilitations_accordees"
    )
    accorde_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "habilitation"
        constraints = [
            models.UniqueConstraint(fields=["lecteur", "module"], name="habilitation_lecteur_module_unique"),
        ]

    def __str__(self):
        return f"{self.lecteur} — {self.get_module_display()}"


class CodeEchange(models.Model):
    """Code à usage unique remis à une app mobile par le courtier, échangé contre des jetons.

    Seule l'empreinte SHA-256 du code est gardée ; `defi` est le défi PKCE (S256) envoyé
    par l'app au départ : sans le vérificateur correspondant, le code ne sert à rien.
    """

    empreinte = models.CharField(max_length=64, unique=True)
    lecteur = models.ForeignKey(Lecteur, on_delete=models.CASCADE, related_name="codes_echange")
    app = models.CharField(max_length=20)
    fournisseur = models.CharField(max_length=20, choices=Fournisseur.choices)
    defi = models.CharField(max_length=43)
    cree_le = models.DateTimeField(auto_now_add=True)
    expire_le = models.DateTimeField()
    utilise_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "code d'échange mobile"
