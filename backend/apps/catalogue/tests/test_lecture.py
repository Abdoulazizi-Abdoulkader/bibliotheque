"""Lecture des documents numériques : fichier, téléchargement, liseuse, notice, gestion, recherche."""

import json
import re
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.catalogue.models import ConsultationJournaliere, ModeAcces, RessourceNumerique, Visibilite
from apps.catalogue.recherche import rechercher
from apps.catalogue.services import ajouter_ressource, retirer_ressource
from apps.comptes.models import Categorie, Fournisseur

from .fabriques import bibliothecaire, lecteur, notice
from .test_ressources import PDF
from .test_stockage import epub


def url(nom, ressource_ou_pk):
    pk = getattr(ressource_ou_pk, "pk", ressource_ou_pk)
    return reverse(f"catalogue:{nom}", args=[pk])


def consultations(ressource) -> int:
    return sum(ConsultationJournaliere.objects.filter(ressource=ressource).values_list("nombre", flat=True))


class Base(TestCase):
    def setUp(self):
        dossier = tempfile.mkdtemp(prefix="bu-lecture-")
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        reglage = override_settings(PROTEGE_ROOT=dossier)
        reglage.enable()
        self.addCleanup(reglage.disable)
        self.b = bibliothecaire()
        self.n = notice(titre="Hydrologie du Niger : crues et étiages")

    def ressource(self, visibilite=Visibilite.PUBLIC, mode=ModeAcces.LECTURE_SEULE, categories=(), contenu=PDF, nom="m.pdf", **champs):
        if "url" not in champs:
            champs["fichier"] = SimpleUploadedFile(nom, contenu)
        return ajouter_ressource(self.n, libelle=champs.pop("libelle", "Texte intégral"), visibilite=visibilite, mode=mode,
                                 categories=categories, par=self.b, **champs)

    def etudiant(self, inscrit=True):
        l = lecteur(categorie=Categorie.ETUDIANT, fournisseur=Fournisseur.ESCOLARITE)
        l.inscrit_annee_courante = inscrit
        l.save()
        return l


class FichierTests(Base):
    def test_refus_et_absence_indiscernables(self):
        restreinte = self.ressource(Visibilite.RESTREINT, categories=["ENSEIGNANT"])
        retiree = self.ressource()
        retirer_ressource(retiree, par=self.b)
        communaute = self.ressource(Visibilite.COMMUNAUTE)
        self.client.force_login(self.etudiant(inscrit=False))
        cibles = [url("fichier", restreinte), url("fichier", retiree), url("fichier", communaute), url("fichier", 99999),
                  url("liseuse", restreinte), url("liseuse", 99999), url("telecharger", communaute), url("telecharger", 99999)]
        reponses = [self.client.get(c) for c in cibles]
        self.assertEqual({r.status_code for r in reponses}, {404})
        self.assertEqual(len({r.content for r in reponses}), 1)
        for r in reponses:
            self.assertNotIn(b".pdf", r.content)

    def test_anonyme_refuse_sur_communaute(self):
        self.assertEqual(self.client.get(url("fichier", self.ressource(Visibilite.COMMUNAUTE))).status_code, 404)

    def test_public_lisible_par_un_anonyme(self):
        r = self.client.get(url("fichier", self.ressource()))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), PDF)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertEqual(r["Content-Disposition"], "inline")
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
        self.assertIn("no-store", r["Cache-Control"])
        self.assertIn("private", r["Cache-Control"])

    def test_lecture_seule_pas_de_telechargement(self):
        r = self.ressource(mode=ModeAcces.LECTURE_SEULE)
        self.assertEqual(self.client.get(url("telecharger", r)).status_code, 404)
        self.assertEqual(self.client.get(url("fichier", r)).status_code, 200)

    def test_telechargement_autorise(self):
        r = self.ressource(mode=ModeAcces.TELECHARGEABLE)
        reponse = self.client.get(url("telecharger", r))
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse["Content-Disposition"], 'attachment; filename="hydrologie-du-niger-crues-et-etiages.pdf"')
        self.assertEqual(consultations(r), 1)

    def test_fichier_disparu_du_disque(self):
        r = self.ressource()
        (Path(settings.PROTEGE_ROOT) / r.fichier.name).unlink()
        self.assertEqual(self.client.get(url("fichier", r)).status_code, 404)

    def test_personnel_lit_une_ressource_retiree(self):
        r = self.ressource()
        retirer_ressource(r, par=self.b)
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(url("fichier", r)).status_code, 200)


class LiseuseTests(Base):
    def test_liseuse_compte_et_passe_l_url_par_json_script(self):
        r = self.ressource()
        reponse = self.client.get(url("liseuse", r))
        self.assertEqual(reponse.status_code, 200)
        bloc = re.search(r'<script id="liseuse-donnees" type="application/json">(.*?)</script>', reponse.content.decode(), re.S)
        donnees = json.loads(bloc.group(1))
        self.assertEqual(donnees["url"], url("fichier", r))
        self.assertTrue(donnees["pdfjs"].endswith("vendor/pdfjs/pdf.min.mjs"))
        self.assertTrue(donnees["worker"].endswith("vendor/pdfjs/pdf.worker.min.mjs"))
        self.assertContains(reponse, "js/liseuse.js")
        self.assertEqual(consultations(r), 1)

    def test_liseuse_sans_bouton_telecharger_en_lecture_seule(self):
        r = self.ressource()
        reponse = self.client.get(url("liseuse", r))
        self.assertNotContains(reponse, url("telecharger", r))
        self.assertNotContains(reponse, "Télécharger")
        self.assertNotContains(reponse, "Imprimer")
        permis = self.ressource(mode=ModeAcces.TELECHARGEABLE)
        self.assertContains(self.client.get(url("liseuse", permis)), url("telecharger", permis))

    def test_lien_externe_redirige_apres_controle(self):
        r = self.ressource(Visibilite.COMMUNAUTE, url="https://revues.uddm.edu.ne/a/1")
        self.assertEqual(self.client.get(url("liseuse", r)).status_code, 404)
        self.client.force_login(self.etudiant())
        reponse = self.client.get(url("liseuse", r))
        self.assertRedirects(reponse, "https://revues.uddm.edu.ne/a/1", fetch_redirect_response=False)
        self.assertEqual(consultations(r), 1)

    def test_epub_pas_de_liseuse(self):
        r = self.ressource(mode=ModeAcces.TELECHARGEABLE, contenu=epub(), nom="l.epub")
        self.assertEqual(self.client.get(url("liseuse", r)).status_code, 404)
        self.assertEqual(self.client.get(url("fichier", r)).status_code, 404)
        reponse = self.client.get(url("telecharger", r))
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse["Content-Type"], "application/epub+zip")
        self.assertTrue(reponse["Content-Disposition"].endswith('.epub"'))

    def test_pdfjs_embarque(self):
        dossier = Path(settings.BASE_DIR) / "static" / "vendor" / "pdfjs"
        for nom in ("pdf.min.mjs", "pdf.worker.min.mjs", "LICENSE"):
            self.assertTrue((dossier / nom).stat().st_size > 0, nom)
        self.assertEqual((dossier / "VERSION").read_text().strip(), "6.5.438")


class NoticeTests(Base):
    def test_etudiant_non_inscrit_voit_pourquoi(self):
        r = self.ressource(Visibilite.COMMUNAUTE, libelle="Mémoire complet")
        self.client.force_login(self.etudiant(inscrit=False))
        page = self.client.get(reverse("catalogue:notice", args=[self.n.pk]))
        self.assertContains(page, "Mémoire complet")
        self.assertContains(page, "inscrits cette année")
        self.assertNotContains(page, url("liseuse", r))

    def test_anonyme_invite_a_se_connecter(self):
        self.ressource(Visibilite.COMMUNAUTE)
        page = self.client.get(reverse("catalogue:notice", args=[self.n.pk]))
        self.assertContains(page, "Connectez-vous")
        self.assertContains(page, f'{reverse("comptes:connexion")}?next=/catalogue/notice/{self.n.pk}/')

    def test_boutons_selon_le_document(self):
        lecture = self.ressource(libelle="PDF en ligne")
        telechargeable = self.ressource(mode=ModeAcces.TELECHARGEABLE, libelle="PDF libre")
        lien = self.ressource(url="https://exemple.ne/doc", libelle="Article")
        page = self.client.get(reverse("catalogue:notice", args=[self.n.pk]))
        self.assertContains(page, url("liseuse", lecture))
        self.assertNotContains(page, url("telecharger", lecture))
        self.assertContains(page, url("telecharger", telechargeable))
        self.assertContains(page, "Ouvrir le lien")
        self.assertContains(page, url("liseuse", lien))

    def test_document_retire_absent_de_la_notice(self):
        r = self.ressource(libelle="Version retirée")
        retirer_ressource(r, par=self.b)
        self.assertNotContains(self.client.get(reverse("catalogue:notice", args=[self.n.pk])), "Version retirée")


class GestionTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.b)
        self.page = reverse("gestion:notice", args=[self.n.pk])

    def test_gestion_ajoute_un_pdf_par_formulaire(self):
        reponse = self.client.post(
            reverse("gestion:ressource_ajouter", args=[self.n.pk]),
            {"libelle": "Thèse", "fichier": SimpleUploadedFile("t.pdf", PDF), "visibilite": "RESTREINT",
             "categories": ["ENSEIGNANT", "PAT"], "mode": "LECTURE_SEULE"},
            follow=True,
        )
        r = RessourceNumerique.objects.get()
        self.assertEqual((r.libelle, r.categories, r.nature), ("Thèse", ["ENSEIGNANT", "PAT"], "PDF"))
        self.assertContains(reponse, "Document ajouté")

    def test_gestion_refus_affiche_le_message(self):
        reponse = self.client.post(
            reverse("gestion:ressource_ajouter", args=[self.n.pk]),
            {"libelle": "Faux", "fichier": SimpleUploadedFile("t.pdf", b"MZ exe"), "visibilite": "PUBLIC", "mode": "LECTURE_SEULE"},
            follow=True,
        )
        self.assertContains(reponse, "Seuls les fichiers PDF et EPUB")
        self.assertEqual(RessourceNumerique.objects.count(), 0)

    def test_gestion_affiche_l_avertissement_lecture_seule(self):
        self.ressource()
        page = self.client.get(self.page)
        self.assertContains(page, "La lecture en ligne seule décourage la copie sans l'empêcher.")
        self.assertContains(page, 'enctype="multipart/form-data"')
        self.assertContains(page, "Texte intégral")

    def test_gestion_retirer_puis_retablir(self):
        r = self.ressource()
        cible = reverse("gestion:ressource", args=[r.pk])
        self.client.post(cible, {"action": "retirer"})
        r.refresh_from_db()
        self.assertTrue(r.retiree)
        self.client.post(cible, {"action": "retablir"})
        r.refresh_from_db()
        self.assertFalse(r.retiree)

    def test_gestion_modifier_l_acces(self):
        r = self.ressource()
        cible = reverse("gestion:ressource", args=[r.pk])
        self.assertEqual(self.client.get(cible).status_code, 200)
        self.client.post(cible, {"action": "modifier", "libelle": "Nouveau", "visibilite": "COMMUNAUTE", "mode": "TELECHARGEABLE"})
        r.refresh_from_db()
        self.assertEqual((r.libelle, r.visibilite, r.mode), ("Nouveau", "COMMUNAUTE", "TELECHARGEABLE"))

    def test_gestion_reservee_au_personnel(self):
        r = self.ressource()
        self.client.force_login(self.etudiant())
        self.client.post(reverse("gestion:ressource", args=[r.pk]), {"action": "retirer"})
        r.refresh_from_db()
        self.assertFalse(r.retiree)


class RechercheTests(Base):
    def test_recherche_filtre_numerique(self):
        sans = notice(titre="Hydrologie papier")
        self.ressource()
        retiree_seule = notice(titre="Hydrologie retirée")
        r = ajouter_ressource(retiree_seule, libelle="x", visibilite="PUBLIC", mode="LECTURE_SEULE",
                              url="https://exemple.ne/", par=self.b)
        retirer_ressource(r, par=self.b)
        self.assertEqual(list(rechercher("hydrologie", numerique=True)), [self.n])
        self.assertEqual(len(rechercher("hydrologie")), 3)
        page = self.client.get(reverse("catalogue:recherche"), {"q": "hydrologie", "numerique": "1"})
        self.assertContains(page, "Document numérique")
        self.assertContains(page, self.n.titre)
        self.assertNotContains(page, sans.titre)


CONTENU_LONG = PDF + bytes(range(256)) * 8  # 2 083 octets


class PlageTests(Base):
    def setUp(self):
        super().setUp()
        self.res = self.ressource(contenu=CONTENU_LONG)

    def plage(self, valeur, cible=None):
        return self.client.get(cible or url("fichier", self.res), HTTP_RANGE=valeur)

    def corps(self, r):
        return b"".join(r.streaming_content)

    def test_plage_simple_206(self):
        r = self.plage("bytes=10-19")
        self.assertEqual(r.status_code, 206)
        self.assertEqual(self.corps(r), CONTENU_LONG[10:20])
        self.assertEqual((r["Content-Range"], r["Content-Length"]), (f"bytes 10-19/{len(CONTENU_LONG)}", "10"))
        self.assertEqual((r["Accept-Ranges"], r["Cache-Control"], r["X-Content-Type-Options"]), ("bytes", "private, no-store", "nosniff"))
        self.assertEqual(r["Content-Type"], "application/pdf")

    def test_entier_annonce_les_plages(self):
        r = self.client.get(url("fichier", self.res))
        self.assertEqual((r.status_code, r["Accept-Ranges"]), (200, "bytes"))
        self.assertEqual(self.corps(r), CONTENU_LONG)

    def test_plage_ouverte(self):
        r = self.plage("bytes=2000-")
        self.assertEqual(r.status_code, 206)
        self.assertEqual(self.corps(r), CONTENU_LONG[2000:])
        self.assertEqual(r["Content-Range"], f"bytes 2000-{len(CONTENU_LONG) - 1}/{len(CONTENU_LONG)}")

    def test_plage_suffixe(self):
        r = self.plage("bytes=-50")
        self.assertEqual(r.status_code, 206)
        self.assertEqual(self.corps(r), CONTENU_LONG[-50:])
        r = self.plage("bytes=0-999999")
        self.assertEqual((r.status_code, self.corps(r)), (206, CONTENU_LONG))

    def test_plages_invalides(self):
        for valeur in ("bytes=999999-", "bytes=-0"):
            with self.subTest(valeur):
                r = self.plage(valeur)
                self.assertEqual(r.status_code, 416)
                self.assertEqual(r["Content-Range"], f"bytes */{len(CONTENU_LONG)}")
        for valeur in ("bytes=abc", "bytes=5-2", "bytes=0-1,4-5", "octets=0-1", "bytes=-", "", "bytes=0-" + "9" * 5000):
            with self.subTest(valeur):
                r = self.plage(valeur)
                self.assertEqual(r.status_code, 200)
                self.assertEqual(self.corps(r), CONTENU_LONG)

    def test_plage_refusee_sans_droit(self):
        communaute = self.ressource(Visibilite.COMMUNAUTE, contenu=CONTENU_LONG)
        with mock.patch("apps.catalogue.views_lecture._ouvrir") as ouvrir:
            r = self.plage("bytes=0-9", url("fichier", communaute))
        self.assertEqual(r.status_code, 404)
        ouvrir.assert_not_called()

    def test_telechargement_accepte_les_plages(self):
        res = self.ressource(mode=ModeAcces.TELECHARGEABLE, contenu=CONTENU_LONG)
        r = self.plage("bytes=0-3", url("telecharger", res))
        self.assertEqual((r.status_code, self.corps(r)), (206, b"%PDF"))
        self.assertTrue(r["Content-Disposition"].startswith("attachment"))
