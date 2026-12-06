"""OAI-PMH 2.0 et Dublin Core (lot 6c, tâche 3)."""

import time
import xml.etree.ElementTree as ET
from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.depots import dublin_core, services
from apps.depots.models import Depot

from .fabriques import bibliothecaire, depot, etudiant

NS = {"o": "http://www.openarchives.org/OAI/2.0/", "oai_dc": "http://www.openarchives.org/OAI/2.0/oai_dc/",
      "dc": "http://purl.org/dc/elements/1.1/"}
URL = "/oai/"


class OaiBase(TestCase):
    def setUp(self):
        self.b = bibliothecaire()

    def valide(self, **champs):
        d = depot(**champs)
        services.valider(d, par=self.b)
        d.refresh_from_db()
        return d

    def oai(self, methode="get", **params):
        r = getattr(self.client, methode)(URL, params)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "text/xml; charset=utf-8")
        return ET.fromstring(r.content)

    def erreur(self, racine):
        e = racine.find("o:error", NS)
        return e.get("code") if e is not None else None


class VerbesTests(OaiBase):
    def test_identify(self):
        self.valide()
        r = self.oai(verb="Identify")
        i = r.find("o:Identify", NS)
        self.assertEqual(i.findtext("o:protocolVersion", namespaces=NS), "2.0")
        self.assertEqual(i.findtext("o:deletedRecord", namespaces=NS), "no")
        self.assertEqual(i.findtext("o:granularity", namespaces=NS), "YYYY-MM-DD")
        self.assertEqual(i.findtext("o:baseURL", namespaces=NS), "http://testserver/oai/")
        self.assertEqual(i.findtext("o:earliestDatestamp", namespaces=NS), f"{timezone.now():%Y-%m-%d}")
        self.assertIn("UDDM", i.findtext("o:repositoryName", namespaces=NS))
        self.assertTrue(r.findtext("o:responseDate", namespaces=NS).endswith("Z"))
        self.assertEqual(r.find("o:request", NS).get("verb"), "Identify")

    def test_list_metadata_formats_et_sets(self):
        r = self.oai(verb="ListMetadataFormats")
        self.assertEqual([f.findtext("o:metadataPrefix", namespaces=NS) for f in r.iter(f"{{{NS['o']}}}metadataFormat")], ["oai_dc"])
        r = self.oai(verb="ListSets")
        self.assertEqual([s.findtext("o:setSpec", namespaces=NS) for s in r.iter(f"{{{NS['o']}}}set")], ["memoires", "theses"])

    def test_get_record_dublin_core(self):
        d = self.valide(diffusion="PUBLIC", embargo_mois=6, motif_embargo="Brevet", co_auteurs=["Moussa Garba"])
        identifiant = f"oai:bibliotheque.uddm.edu.ne:depot/{d.pk}"
        r = self.oai(verb="GetRecord", identifier=identifiant, metadataPrefix="oai_dc")
        rec = r.find("o:GetRecord/o:record", NS)
        self.assertEqual(rec.findtext("o:header/o:identifier", namespaces=NS), identifiant)
        self.assertEqual(rec.findtext("o:header/o:setSpec", namespaces=NS), "memoires")
        dc = rec.find("o:metadata/oai_dc:dc", NS)
        obtenu = [(e.tag.split("}")[1], e.text) for e in dc]
        attendu = dublin_core.elements(d, base_url="http://testserver/")
        self.assertEqual(obtenu, attendu)
        valeurs = dict()
        for k, v in attendu:
            valeurs.setdefault(k, []).append(v)
        self.assertEqual(valeurs["creator"], [d.deposant.nom_complet, "Moussa Garba"])
        self.assertEqual(valeurs["contributor"], ["Pr Ibrahim Moussa (directeur)"])
        self.assertEqual(valeurs["type"], ["info:eu-repo/semantics/masterThesis", "Text"])
        self.assertEqual(valeurs["language"], ["fra"])
        self.assertEqual(valeurs["date"], ["2026-07-15"])
        self.assertEqual(valeurs["format"], ["application/pdf"])
        self.assertIn("info:eu-repo/semantics/embargoedAccess", valeurs["rights"])
        self.assertEqual(valeurs["identifier"], [f"http://testserver/catalogue/notice/{d.notice_id}/"])

    def test_droits_selon_la_diffusion(self):
        cas = {"PUBLIC": "openAccess", "COMMUNAUTE": "restrictedAccess", "SIGNALEMENT": "closedAccess"}
        for diffusion, acces in cas.items():
            with self.subTest(diffusion):
                elements = dublin_core.elements(self.valide(diffusion=diffusion), base_url="http://x/")
                self.assertIn(("rights", f"info:eu-repo/semantics/{acces}"), elements)
                self.assertEqual(("format", "application/pdf") in elements, diffusion != "SIGNALEMENT")

    def test_list_records_pagination(self):
        for _ in range(105):
            self.valide(diffusion="SIGNALEMENT")
        r = self.oai(verb="ListRecords", metadataPrefix="oai_dc")
        self.assertEqual(len(r.findall("o:ListRecords/o:record", NS)), 100)
        jeton = r.find("o:ListRecords/o:resumptionToken", NS)
        self.assertEqual(jeton.get("completeListSize"), "105")
        r = self.oai(verb="ListRecords", resumptionToken=jeton.text)
        self.assertEqual(len(r.findall("o:ListRecords/o:record", NS)), 5)
        fin = r.find("o:ListRecords/o:resumptionToken", NS)
        self.assertEqual((fin.text, fin.get("cursor")), (None, "100"))
        r = self.oai(verb="ListIdentifiers", metadataPrefix="oai_dc")
        self.assertEqual(len(r.findall("o:ListIdentifiers/o:header", NS)), 100)

    def test_filtre_from_until_et_set(self):
        ancien = self.valide()
        Depot.objects.filter(pk=ancien.pk).update(modifie_le=timezone.now() - timedelta(days=30))
        these = self.valide(type_document="THESE")
        jour = f"{timezone.now():%Y-%m-%d}"
        def ids(**p):
            r = self.oai(verb="ListIdentifiers", metadataPrefix="oai_dc", **p)
            return [h.findtext("o:identifier", namespaces=NS).rsplit("/", 1)[1] for h in r.iter(f"{{{NS['o']}}}header")]
        self.assertEqual(ids(**{"from": jour}), [str(these.pk)])
        self.assertEqual(ids(until=f"{timezone.now() - timedelta(days=1):%Y-%m-%d}"), [str(ancien.pk)])
        self.assertEqual(ids(set="theses"), [str(these.pk)])
        self.assertEqual(self.erreur(self.oai(verb="ListIdentifiers", metadataPrefix="oai_dc", set="inconnu")), "noRecordsMatch")

    def test_seuls_les_depots_valides(self):
        d = depot()
        r = self.oai(verb="GetRecord", identifier=f"oai:bibliotheque.uddm.edu.ne:depot/{d.pk}", metadataPrefix="oai_dc")
        self.assertEqual(self.erreur(r), "idDoesNotExist")
        self.assertEqual(self.erreur(self.oai(verb="ListRecords", metadataPrefix="oai_dc")), "noRecordsMatch")

    def test_erreurs_oai(self):
        self.valide()
        d = Depot.objects.get()
        jeton = self.oai(verb="ListRecords", metadataPrefix="oai_dc").find("o:ListRecords/o:resumptionToken", NS)
        cas = [
            ({}, "badVerb"),
            ({"verb": "Bonjour"}, "badVerb"),
            ({"verb": "Identify", "en_trop": "1"}, "badArgument"),
            ({"verb": "ListRecords"}, "badArgument"),
            ({"verb": "ListRecords", "metadataPrefix": "oai_dc", "from": "2026-13-01"}, "badArgument"),
            ({"verb": "ListRecords", "metadataPrefix": "oai_dc", "from": "2026-12-06T10:00:00Z"}, "badArgument"),
            ({"verb": "ListRecords", "metadataPrefix": "oai_dc", "from": "2026-12-10", "until": "2026-12-01"}, "badArgument"),
            ({"verb": "ListRecords", "metadataPrefix": "marc"}, "cannotDisseminateFormat"),
            ({"verb": "GetRecord", "identifier": f"oai:bibliotheque.uddm.edu.ne:depot/{d.pk}", "metadataPrefix": "marc"}, "cannotDisseminateFormat"),
            ({"verb": "GetRecord", "identifier": "nimporte", "metadataPrefix": "oai_dc"}, "idDoesNotExist"),
            ({"verb": "GetRecord", "identifier": "oai:bibliotheque.uddm.edu.ne:depot/abc", "metadataPrefix": "oai_dc"}, "idDoesNotExist"),
            ({"verb": "GetRecord", "identifier": "oai:bibliotheque.uddm.edu.ne:depot/" + "9" * 25, "metadataPrefix": "oai_dc"}, "idDoesNotExist"),
            ({"verb": "ListRecords", "resumptionToken": "falsifie"}, "badResumptionToken"),
            ({"verb": "ListRecords", "resumptionToken": "x", "metadataPrefix": "oai_dc"}, "badArgument"),
            ({"verb": "ListSets", "resumptionToken": "x"}, "badResumptionToken"),
            ({"verb": "ListMetadataFormats", "identifier": "oai:bibliotheque.uddm.edu.ne:depot/99999"}, "idDoesNotExist"),
        ]
        self.assertIsNone(jeton)  # un seul enregistrement : pas de jeton
        for params, code in cas:
            with self.subTest(params=params):
                r = self.oai(**params)
                self.assertEqual(self.erreur(r), code)
                if code in ("badVerb", "badArgument"):
                    self.assertEqual(r.find("o:request", NS).attrib, {})
        # argument répété
        r = ET.fromstring(self.client.get(URL + "?verb=Identify&verb=Identify").content)
        self.assertEqual(self.erreur(r), "badArgument")

    def test_jeton_expire(self):
        for _ in range(101):
            self.valide(diffusion="SIGNALEMENT")
        jeton = self.oai(verb="ListIdentifiers", metadataPrefix="oai_dc").find("o:ListIdentifiers/o:resumptionToken", NS).text
        with mock.patch("django.core.signing.time.time", return_value=time.time() + 86401):
            self.assertEqual(self.erreur(self.oai(verb="ListIdentifiers", resumptionToken=jeton)), "badResumptionToken")

    def test_post_accepte(self):
        r = self.oai("post", verb="Identify")
        self.assertIsNotNone(r.find("o:Identify", NS))
