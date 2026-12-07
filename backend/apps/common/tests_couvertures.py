"""Lot 8 : les couvertures des notices sont servies par l'application (aucune route ne les servait jusqu'ici)."""

import io
import shutil
import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.catalogue.services import creer_notice
from apps.catalogue.tests.fabriques import bibliothecaire


def png() -> bytes:
    tampon = io.BytesIO()
    Image.new("RGB", (1, 1), "white").save(tampon, "PNG")
    return tampon.getvalue()


class CouverturesTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        reglage = override_settings(MEDIA_ROOT=self.media)
        reglage.enable()
        self.addCleanup(reglage.disable)

    def test_couverture_televersee_affichee(self):
        notice = creer_notice(
            {"titre": "Les soleils des indépendances", "couverture": SimpleUploadedFile("c.png", png(), "image/png")},
            auteurs=[], sujets=[], par=bibliothecaire(),
        )
        r = self.client.get(notice.couverture.url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "image/png")
        self.assertIn("max-age=86400", r["Cache-Control"])
        self.assertEqual(b"".join(r.streaming_content), png())
        self.assertContains(self.client.get(reverse("catalogue:notice", args=[notice.pk])), notice.couverture.url)

    def test_chemins_forges_refuses(self):
        (Path(self.media) / "secret.png").write_bytes(png())
        (Path(self.media) / "couvertures").mkdir()
        (Path(self.media) / "couvertures" / ".htaccess").write_text("x")
        for chemin in (
            "/media/couvertures/..%2Fsecret.png",
            "/media/couvertures/.htaccess",
            "/media/secret.png",
            "/media/autre/x.png",
            "/media/couvertures/absent.png",
        ):
            with self.subTest(chemin=chemin):
                self.assertEqual(self.client.get(chemin).status_code, 404)

    def test_fichier_non_image_refuse(self):
        (Path(self.media) / "couvertures").mkdir()
        (Path(self.media) / "couvertures" / "x.txt").write_text("x")
        self.assertEqual(self.client.get("/media/couvertures/x.txt").status_code, 404)
