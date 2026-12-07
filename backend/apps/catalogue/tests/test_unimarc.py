"""Export UNIMARC ISO 2709 (lot 6d, tâche 2)."""

from datetime import date

from django.test import TestCase
from django.urls import reverse

from apps.catalogue import services, unimarc
from apps.catalogue.models import Notice, StatutExemplaire, TypeDocument

from .fabriques import bibliothecaire, etudiant, exemplaire, notice

FT, FR, FS = b"\x1d", b"\x1e", b"\x1f"


def lire(enregistrement: bytes) -> list[tuple[str, bytes]]:
    """Petit lecteur ISO 2709 indépendant du code testé : renvoie [(zone, données sans le \\x1e final)]."""
    guide = enregistrement[:24]
    assert len(enregistrement) == int(guide[:5]), "longueur du guide"
    assert guide[5:10] == b"nam  " and guide[10:12] == b"22" and guide[20:24] == b"450 ", guide
    base = int(guide[12:17])
    assert enregistrement[base - 1:base] == FR and enregistrement.endswith(FT)
    repertoire = enregistrement[24:base - 1]
    assert len(repertoire) % 12 == 0
    zones = []
    for i in range(0, len(repertoire), 12):
        e = repertoire[i:i + 12]
        tag, longueur, debut = e[:3].decode(), int(e[3:7]), int(e[7:12])
        champ = enregistrement[base + debut:base + debut + longueur]
        assert champ.endswith(FR), (tag, champ)
        zones.append((tag, champ[:-1]))
    assert base + sum(int(repertoire[i + 3:i + 7]) for i in range(0, len(repertoire), 12)) + 1 == len(enregistrement)
    return zones


def sous_zones(champ: bytes) -> list[tuple[str, str]]:
    return [(s[:1].decode(), s[1:].decode()) for s in champ.split(FS)[1:]]


class EnregistrementTests(TestCase):
    def setUp(self):
        self.n = services.creer_notice(
            {"titre": "Le petit prince", "sous_titre": "conte", "editeur": "Gallimard", "annee": 2007,
             "isbn": "9782070612758", "langue": "Français", "type_document": TypeDocument.LIVRE, "cote": "843.912 SAI",
             "resume": "Un aviateur dans le désert."},
            auteurs=["Saint-Exupéry, Antoine de", "Dupont, Jean"], sujets=["Contes", "Aviation"], par=bibliothecaire(),
        )
        self.ex = exemplaire(self.n, code_barres="EX0000001", cote="843 SAI")
        exemplaire(self.n, code_barres="EX0000002", statut=StatutExemplaire.PERDU)
        exemplaire(self.n, code_barres="EX0000003", statut=StatutExemplaire.RETIRE)

    def zones(self):
        return lire(unimarc.enregistrement(Notice.objects.get(pk=self.n.pk)))

    def test_structure_iso2709(self):
        tags = [t for t, _ in self.zones()]
        self.assertEqual(tags[0], "001")
        self.assertEqual(tags, sorted(tags))
        for attendu in ("001", "010", "100", "101", "200", "210", "330", "606", "676", "700", "701", "995"):
            self.assertIn(attendu, tags)
        z = dict(self.zones())
        self.assertEqual(z["001"], str(self.n.pk).encode())
        cent = sous_zones(z["100"])[0][1]
        self.assertEqual(len(cent), 36)
        self.assertEqual(cent[26:30], "50  ")
        self.assertEqual(cent[9:13], "2007")

    def test_zones_et_sous_zones(self):
        z = self.zones()
        champ = lambda tag: [c for t, c in z if t == tag]
        deux_cents = champ("200")[0]
        self.assertEqual(deux_cents[:2], b"1 ")
        self.assertEqual(sous_zones(deux_cents), [("a", "Le petit prince"), ("e", "conte"), ("f", "Antoine de Saint-Exupéry ; Jean Dupont")])
        self.assertEqual(sous_zones(champ("010")[0]), [("a", "9782070612758")])
        self.assertEqual(sous_zones(champ("101")[0]), [("a", "fre")])
        self.assertEqual(sous_zones(champ("210")[0]), [("c", "Gallimard"), ("d", "2007")])
        self.assertEqual(sous_zones(champ("700")[0]), [("a", "Saint-Exupéry"), ("b", "Antoine de")])
        self.assertEqual(sous_zones(champ("701")[0]), [("a", "Dupont"), ("b", "Jean")])
        self.assertEqual([sous_zones(c)[0][1] for c in champ("606")], ["Aviation", "Contes"])  # ordre du modèle Sujet
        self.assertEqual(sous_zones(champ("676")[0]), [("a", "843.912 SAI")])
        self.assertEqual(sous_zones(champ("330")[0]), [("a", "Un aviateur dans le désert.")])
        self.assertEqual(sous_zones(champ("995")[0]), [("b", "BUC"), ("f", "EX0000001"), ("k", "843 SAI"), ("o", "DISPONIBLE")])

    def test_hors_fonds_exclus(self):
        codes = [dict(sous_zones(c))["f"] for t, c in self.zones() if t == "995"]
        self.assertEqual(codes, ["EX0000001"])

    def test_longueurs_en_octets(self):
        n = notice(titre="Œuvres d'Aïcha — الماء", resume="x" * 20000)
        brut = unimarc.enregistrement(n)
        z = dict(lire(brut))  # le lecteur vérifie chaque longueur du répertoire en octets
        self.assertEqual(sous_zones(z["200"])[0][1], "Œuvres d'Aïcha — الماء")
        self.assertLessEqual(len(z["330"]) + 1, 9999)

    def test_separateurs_retires_des_donnees(self):
        n = notice(titre="Titre\x1epiégé\x1d\x1fa")
        self.assertEqual(sous_zones(dict(lire(unimarc.enregistrement(n)))["200"])[0][1], "Titrepiégéa")

    def test_exporter_flux(self):
        for i in range(3):
            notice(titre=f"Autre {i}")
        flux = list(unimarc.exporter(Notice.objects.all()))
        self.assertEqual(len(flux), 4)
        for e in flux:
            lire(e)


class VueExportTests(TestCase):
    def setUp(self):
        self.url = reverse("gestion:export")
        self.livre = notice(titre="Un livre", type_document=TypeDocument.LIVRE)
        self.these = notice(titre="Une thèse", type_document=TypeDocument.THESE)

    def test_export_filtre_et_telechargement(self):
        self.client.force_login(bibliothecaire())
        r = self.client.get(self.url)
        self.assertContains(r, 'name="type"')
        r = self.client.get(self.url, {"format": "mrc", "type": TypeDocument.THESE})
        self.assertEqual(r.status_code, 200)
        self.assertIn(f'catalogue-uddm-{date.today():%Y-%m-%d}.mrc', r["Content-Disposition"])
        contenu = b"".join(r.streaming_content)
        self.assertEqual(contenu.count(FT), 1)
        self.assertIn("Une thèse".encode(), contenu)
        tout = b"".join(self.client.get(self.url, {"format": "mrc", "type": ""}).streaming_content)
        self.assertEqual(tout.count(FT), 2)
        self.assertEqual(self.client.get(self.url, {"format": "mrc", "type": "BIDON"}).status_code, 400)

    def test_reserve_au_personnel(self):
        r = self.client.get(self.url, {"format": "mrc"})
        self.assertEqual(r.status_code, 302)
        self.client.force_login(etudiant())
        self.assertEqual(self.client.get(self.url, {"format": "mrc"}).status_code, 403)
