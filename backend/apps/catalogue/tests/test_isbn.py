from django.test import SimpleTestCase

from apps.catalogue.isbn import isbn_valide, normaliser_isbn


class IsbnTests(SimpleTestCase):
    def test_isbn13_valide(self):
        self.assertTrue(isbn_valide(normaliser_isbn("978-2-07-036822-8")))

    def test_isbn10_avec_x(self):
        self.assertEqual(normaliser_isbn("0-8044-2957-x"), "080442957X")
        self.assertTrue(isbn_valide("080442957X"))

    def test_isbn10_valide(self):
        self.assertTrue(isbn_valide("207036822X"))

    def test_isbn_faux(self):
        self.assertFalse(isbn_valide("9782070368229"))
        self.assertFalse(isbn_valide("2070368221"))

    def test_isbn13_mauvais_prefixe(self):
        self.assertFalse(isbn_valide("1234567890128"))

    def test_isbn_longueur(self):
        self.assertFalse(isbn_valide("12345"))
        self.assertFalse(isbn_valide(""))

    def test_x_seulement_en_cle(self):
        self.assertFalse(isbn_valide("X80442957X"))
