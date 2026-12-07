"""Remplit une base vide avec les données de démonstration de la bibliothèque.

Tout passe par les services (journal, `texte_recherche`, codes-barres justes). Seules quelques dates sont
ensuite reculées pour donner un passé à la démo (prêts anciens, un retard) : c'est de la mise en scène,
jamais à reproduire hors de cette commande. Refusée en production et sur un catalogue déjà rempli.
Lancée par `scripts/demo.sh`, sur sa propre base (`demo.sqlite3`).
"""

from datetime import date, timedelta
from io import BytesIO

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from apps.acquisitions import services as acquisitions
from apps.catalogue import services as catalogue
from apps.catalogue.models import ModeAcces, Notice, Site, Visibilite
from apps.circulation import services as circulation
from apps.circulation.models import Pret
from apps.comptes.models import Categorie, Fournisseur, Habilitation, Lecteur, Module
from apps.depots import services as depots
from apps.depots.models import Diffusion, Licence
from apps.periodiques import services as periodiques
from apps.periodiques.models import Periodicite

ANNEE = "2026-2027"
BU = ("BU", "Bibliothèque universitaire", "", "", "")

# identifiant : (nom, catégorie, habilitations, (entité code, entité, section code, section, cycle) ou None)
COMPTES = {
    # Compte technique d'amorçage (amorcer_admin) : garde le droit de chef, mais n'est pas une personne.
    "admin": ("Administration de la bibliothèque", Categorie.TECHNIQUE, [Module.ADMIN_BU], None),
    # L'équipe : une cheffe à la tête, trois agents.
    "chef": ("Rakiatou Abdou", Categorie.PAT, [Module.ADMIN_BU], BU),
    "agent1": ("Mariama Souley", Categorie.PAT, [Module.BIBLIOTHECAIRE], BU),
    "agent2": ("Issaka Moussa", Categorie.PAT, [Module.BIBLIOTHECAIRE], BU),
    "agent3": ("Fati Garba", Categorie.PAT, [Module.BIBLIOTHECAIRE], ("FLSH", "Faculté des lettres et sciences humaines", "", "", "")),
    "etudiant": ("Aïcha Maman Sani", Categorie.ETUDIANT, [], ("FSA", "Faculté des sciences agronomiques", "AGRO", "Agronomie", "Master")),
    "etudiant2": ("Ɗanladi Issoufou", Categorie.ETUDIANT, [], ("FLSH", "Faculté des lettres et sciences humaines", "GEO", "Géographie", "Licence")),
    "enseignant": ("Zeinabou Hamani", Categorie.ENSEIGNANT, [], ("FSA", "Faculté des sciences agronomiques", "", "", "")),
}

# (titre, sous-titre, auteurs, éditeur, année, type, langue, cote, sujets, résumé, exemplaires {site: nombre})
NOTICES = [
    ("Hydrologie des bassins sahéliens", "crues, étiages et ressources en eau", ["Issa, Aïcha", "Garba, Moussa"],
     "Presses universitaires de Maradi", 2019, "LIVRE", "Français", "551.48 ISS", ["Hydrologie", "Sahel", "Ressources en eau"],
     "Synthèse des connaissances sur le régime des cours d'eau sahéliens, de la Maggia au Goulbi de Maradi.", {"BUC": 3, "FLSH": 1}),
    ("Agronomie du mil et du sorgho", "", ["Ƙaura, Ibrahim"], "Éditions du Sahel", 2021, "LIVRE", "Français", "633.17 KAU",
     ["Agronomie", "Mil", "Sorgho"], "Itinéraires techniques, variétés locales et adaptation aux pluies irrégulières.", {"BUC": 2}),
    ("Sols et fertilité en zone semi-aride", "", ["Hamani, Zeinabou"], "Presses universitaires de Maradi", 2018, "LIVRE",
     "Français", "631.4 HAM", ["Pédologie", "Fertilité des sols"], "", {"BUC": 1}),
    ("Introduction à la statistique", "pour les sciences de la vie", ["Moussa, Salissou"], "L'Harmattan", 2015, "COURS",
     "Français", "519.5 MOU", ["Statistique"], "Cours de première année : descriptive, probabilités, tests usuels.", {"BUC": 4}),
    ("Tarihin Ƙasar Katsina", "", ["Ɗanjuma, Hadiza"], "Gidan Dabino", 2010, "LIVRE", "Haoussa", "966.9 DAN",
     ["Histoire", "Katsina"], "", {"FLSH": 2}),
    ("تاريخ الممالك الإسلامية في السودان الأوسط", "", ["Abdou, Moustapha"], "Dar al-Kutub", 2005, "LIVRE", "Arabe",
     "966 ABD", ["Histoire", "Islam"], "", {"FLSH": 1}),
    ("Géographie du Niger", "", ["Boubacar, Nafissa"], "Karthala", 2012, "LIVRE", "Français", "916.626 BOU",
     ["Géographie", "Niger"], "Milieux, populations et territoires du Niger.", {"FLSH": 2, "BUC": 1}),
    ("Climate change and food security in West Africa", "", ["Sule, Ahmed", "Okafor, Grace"], "Springer", 2020, "LIVRE",
     "Anglais", "338.19 SUL", ["Climat", "Sécurité alimentaire"], "", {"BUC": 1}),
    ("Économie rurale du Sahel", "", ["Garba, Moussa"], "Presses universitaires de Maradi", 2016, "LIVRE", "Français",
     "338.1 GAR", ["Économie rurale", "Sahel"], "", {"BUC": 2}),
    ("Rapport annuel de la campagne agricole 2025", "", ["Ministère de l'Agriculture"], "Niamey", 2025, "RAPPORT",
     "Français", "630 RAP", ["Agriculture", "Statistiques agricoles"], "", {}),
    ("Méthodologie du mémoire de fin d'études", "", ["Hamani, Zeinabou", "Ƙaura, Ibrahim"], "UDDM", 2023, "COURS",
     "Français", "001.42 HAM", ["Méthodologie"], "Du choix du sujet à la soutenance : plan, bibliographie, rédaction.", {"BUC": 1}),
]

REVUE = ("Revue sahélienne des sciences agronomiques", "", [], "UDDM", 2024, "REVUE", "Français", "REV AGRO",
         ["Agronomie", "Revue"], "", {})


def pdf(titre: str, pages: int = 6) -> ContentFile:
    """Un vrai PDF de quelques pages, lisible dans la liseuse (couche de texte comprise)."""
    tampon = BytesIO()
    c = Canvas(tampon, pagesize=A4)
    c.setTitle(titre)
    for n in range(1, pages + 1):
        c.setFont("Helvetica-Bold", 20)
        c.drawString(25 * mm, 265 * mm, titre[:60])
        c.setFont("Helvetica", 12)
        c.drawString(25 * mm, 255 * mm, f"Page {n} sur {pages} : document de démonstration de la bibliothèque UDDM.")
        for ligne in range(1, 30):
            c.drawString(25 * mm, (240 - ligne * 7) * mm, f"Paragraphe {ligne} : texte d'exemple pour la consultation en ligne.")
        c.showPage()
    c.save()
    return ContentFile(tampon.getvalue(), name="demo.pdf")


class Command(BaseCommand):
    help = "Remplit une base vide avec les données de démonstration (comptes locaux, catalogue, prêts, dépôts…)."

    def add_arguments(self, parser):
        parser.add_argument("--mot-de-passe", default="demo-uddm", dest="mot_de_passe",
                            help="Mot de passe commun des comptes de démo (défaut : demo-uddm).")

    def handle(self, *args, mot_de_passe, **options):
        if getattr(settings, "DJANGO_ENV", "") == "prod":
            raise CommandError("Données de démonstration refusées en production.")
        if Notice.objects.exists():
            raise CommandError("Le catalogue n'est pas vide : la démo se charge sur une base neuve (scripts/demo.sh).")
        with transaction.atomic():
            comptes = self.comptes(mot_de_passe)
            notices = self.catalogue(comptes)
        # Hors de la transaction : les e-mails partent en on_commit (console en dev).
        self.circulation(comptes, notices)
        self.depots_et_suggestions(comptes)
        self.periodiques(comptes)
        self.stdout.write(self.style.SUCCESS("Données de démonstration chargées."))

    # -- Comptes ---------------------------------------------------------------------------------------

    def comptes(self, mot_de_passe):
        comptes = {}
        for identifiant, (nom, categorie, modules, rattachement) in COMPTES.items():
            lecteur = Lecteur(fournisseur=Fournisseur.LOCAL, sub=identifiant, nom_complet=nom, categorie=categorie,
                              email=f"{identifiant}@demo.invalid", derniere_synchro=timezone.now())
            if rattachement:
                (lecteur.entite_code, lecteur.entite_libelle, lecteur.section_code, lecteur.section_libelle,
                 lecteur.cycle) = rattachement
            if categorie == Categorie.ETUDIANT:
                lecteur.annee_academique, lecteur.inscrit_annee_courante = ANNEE, True
            lecteur.is_staff = lecteur.is_superuser = identifiant == "admin"
            lecteur.set_password(mot_de_passe)
            lecteur.save()
            for module in modules:
                Habilitation.objects.create(lecteur=lecteur, module=module)
            comptes[identifiant] = lecteur
        return comptes

    # -- Catalogue et documents numériques -------------------------------------------------------------

    def catalogue(self, comptes):
        chef, biblio = comptes["chef"], comptes["agent1"]
        sites = {"BUC": Site.objects.get(code="BUC")}
        sites["FLSH"] = catalogue.creer_site("FLSH", "Bibliothèque de la Faculté des lettres", par=chef)
        notices = {}
        for (titre, sous_titre, auteurs, editeur, annee, type_doc, langue, cote, sujets, resume, exemplaires) in NOTICES + [REVUE]:
            notice = catalogue.creer_notice(
                {"titre": titre, "sous_titre": sous_titre, "editeur": editeur, "annee": annee, "type_document": type_doc,
                 "langue": langue, "cote": cote, "resume": resume},
                auteurs=auteurs, sujets=sujets, par=biblio,
            )
            for code, nombre in exemplaires.items():
                catalogue.ajouter_exemplaires(notice, nombre, site=sites[code], cote=cote, par=biblio)
            notices[titre] = notice

        catalogue.ajouter_ressource(notices["Hydrologie des bassins sahéliens"], libelle="Texte intégral",
                                    visibilite=Visibilite.PUBLIC, mode=ModeAcces.LECTURE_SEULE,
                                    fichier=pdf("Hydrologie des bassins sahéliens", 8), par=biblio)
        catalogue.ajouter_ressource(notices["Introduction à la statistique"], libelle="Support de cours",
                                    visibilite=Visibilite.COMMUNAUTE, mode=ModeAcces.TELECHARGEABLE,
                                    fichier=pdf("Introduction à la statistique", 5), par=biblio)
        catalogue.ajouter_ressource(notices["Méthodologie du mémoire de fin d'études"], libelle="Guide (enseignants)",
                                    visibilite=Visibilite.RESTREINT, categories=[Categorie.ENSEIGNANT],
                                    mode=ModeAcces.LECTURE_SEULE, fichier=pdf("Guide du directeur de mémoire", 4), par=biblio)
        catalogue.ajouter_ressource(notices["Rapport annuel de la campagne agricole 2025"], libelle="Rapport complet",
                                    visibilite=Visibilite.PUBLIC, mode=ModeAcces.TELECHARGEABLE,
                                    fichier=pdf("Rapport de la campagne agricole 2025", 6), par=biblio)
        catalogue.ajouter_ressource(notices["Climate change and food security in West Africa"], libelle="Version en ligne",
                                    visibilite=Visibilite.COMMUNAUTE, mode=ModeAcces.LECTURE_SEULE,
                                    url="https://www.fao.org/", par=biblio)
        return notices

    # -- Circulation -----------------------------------------------------------------------------------

    def circulation(self, comptes, notices):
        biblio, etudiant, etudiant2, enseignant = (comptes[k] for k in ("agent2", "etudiant", "etudiant2", "enseignant"))
        aujourdhui = timezone.localdate()

        def exemplaire(titre, rang=0):
            return notices[titre].exemplaires.order_by("code_barres")[rang]

        # Un passé de prêts rendus, répartis sur six mois, pour les statistiques.
        historique = [
            ("Hydrologie des bassins sahéliens", etudiant), ("Agronomie du mil et du sorgho", etudiant),
            ("Introduction à la statistique", etudiant2), ("Géographie du Niger", etudiant2),
            ("Économie rurale du Sahel", enseignant), ("Sols et fertilité en zone semi-aride", enseignant),
            ("Introduction à la statistique", etudiant), ("Tarihin Ƙasar Katsina", etudiant2),
            ("Agronomie du mil et du sorgho", enseignant), ("Hydrologie des bassins sahéliens", etudiant2),
        ]
        for i, (titre, lecteur) in enumerate(historique):
            ex = exemplaire(titre)
            pret = circulation.preter(ex, lecteur, par=biblio)
            circulation.rendre(ex, par=biblio)
            debut = timezone.now() - timedelta(days=170 - i * 15)
            Pret.objects.filter(pk=pret.pk).update(date_pret=debut, echeance=(debut + timedelta(days=14)).date(),
                                                   date_retour=debut + timedelta(days=9))

        # Prêts en cours.
        circulation.preter(exemplaire("Agronomie du mil et du sorgho"), etudiant, par=biblio)
        circulation.preter(exemplaire("Introduction à la statistique", 1), etudiant, par=biblio)
        circulation.preter(exemplaire("Économie rurale du Sahel"), enseignant, par=biblio)
        circulation.preter(exemplaire("Géographie du Niger"), enseignant, par=biblio)
        # Un retard : le lecteur est bloqué tant qu'il n'a pas rendu (ligne rouge au guichet et dans son compte).
        retard = circulation.preter(exemplaire("Géographie du Niger", 1), etudiant2, par=biblio)
        Pret.objects.filter(pk=retard.pk).update(date_pret=timezone.now() - timedelta(days=20),
                                                  echeance=aujourdhui - timedelta(days=6))

        # Une réservation : le seul exemplaire est prêté, l'étudiante se met dans la file.
        circulation.preter(exemplaire("Sols et fertilité en zone semi-aride"), enseignant, par=biblio)
        circulation.reserver(notices["Sols et fertilité en zone semi-aride"], etudiant, par=etudiant)

        # Une fermeture annoncée.
        debut = aujourdhui + timedelta(days=20)
        circulation.enregistrer_fermeture(debut, debut + timedelta(days=2), "Inventaire annuel", par=comptes["chef"])

    # -- Dépôts et suggestions -------------------------------------------------------------------------

    def depots_et_suggestions(self, comptes):
        biblio, etudiant, etudiant2 = comptes["agent3"], comptes["etudiant"], comptes["etudiant2"]
        valide = depots.deposer(etudiant, {
            "type_document": "MEMOIRE", "titre": "Irrigation goutte à goutte dans la vallée de la Maggia",
            "resume": "Ce mémoire compare le rendement de l'oignon irrigué au goutte à goutte et à la raie "
                      "sur trois exploitations de la vallée de la Maggia, campagne 2025.",
            "mots_cles": ["Irrigation", "Oignon", "Maggia"], "date_soutenance": date(2026, 7, 10),
            "directeur": "Zeinabou Hamani", "diffusion": Diffusion.PUBLIC, "licence": Licence.CC_BY,
        }, pdf("Irrigation goutte à goutte dans la vallée de la Maggia", 10), attestations=True)
        depots.valider(valide, par=biblio)
        depots.deposer(etudiant2, {
            "type_document": "MEMOIRE", "titre": "Dynamique de l'occupation des sols autour de Maradi (2000-2025)",
            "resume": "Analyse diachronique d'images satellitaires : extension urbaine, recul des jachères "
                      "et pression sur les zones de pâture autour de la ville de Maradi.",
            "mots_cles": ["Occupation des sols", "Télédétection", "Maradi"], "date_soutenance": date(2026, 9, 25),
            "directeur": "Nafissa Boubacar",
        }, pdf("Dynamique de l'occupation des sols autour de Maradi", 7), attestations=True)

        acceptee = acquisitions.suggerer(etudiant, titre="Manuel d'irrigation au Sahel", auteur="Diallo, Oumar",
                                         motif="Indispensable pour les mémoires d'hydraulique agricole.")
        acquisitions.accepter(acceptee, par=biblio, reponse="Commande passée, arrivée prévue au prochain trimestre.")
        acquisitions.suggerer(etudiant2, titre="Atlas du Niger", editeur="Éditions J.A.",
                              motif="Aucun atlas récent en salle de lecture.")

    # -- Périodiques -----------------------------------------------------------------------------------

    def periodiques(self, comptes):
        biblio = comptes["agent1"]
        revue = Notice.objects.get(titre=REVUE[0])
        aujourdhui = timezone.localdate()
        abonnement = periodiques.creer_abonnement(revue, periodicite=Periodicite.MENSUELLE,
                                                  debut=aujourdhui - timedelta(days=75),
                                                  site=Site.objects.get(code="BUC"), fournisseur="UDDM", par=biblio)
        # Le numéro du mois est arrivé et mis en rayon ; les suivants restent attendus.
        for numero in abonnement.numeros.filter(date_prevue__lte=aujourdhui):
            periodiques.recevoir(numero, par=biblio, le=aujourdhui, creer_exemplaire=True)
