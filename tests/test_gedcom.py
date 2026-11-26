import os
import tempfile
import unittest
import zipfile

from helpers import SAMPLE  # noqa: F401  (initialise Qt et sys.path)

from geneatree.dates import parse_date
from geneatree.gedcom import decode_ansel, decode_gedcom_bytes, load_gedcom, parse_nodes


class DatesTest(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(parse_date("12 JAN 1900").format(), "12 janvier 1900")
        self.assertEqual(parse_date("1 MAY 1900").format(), "1er mai 1900")
        self.assertEqual(parse_date("ABT 1850").format(), "vers 1850")
        self.assertEqual(parse_date("BEF 1868").format(), "avant 1868")
        self.assertEqual(parse_date("AFT 1900").format(), "après 1900")
        self.assertEqual(parse_date("BET 1835 AND 1840").format(), "entre 1835 et 1840")
        self.assertEqual(parse_date("SEP 1870").format(True), "sept. 1870")
        self.assertEqual(parse_date("12/03/1901").sort_key(), (1901, 3, 12))

    def test_republican(self):
        d = parse_date("@#DFRENCH R@ 12 VEND 0003")
        self.assertEqual(d.format(), "12 vendémiaire an III")
        self.assertEqual(d.sort_key(), (1794, 10, 3))

    def test_sort(self):
        a = parse_date("ABT 1850").sort_key()
        b = parse_date("3 FEB 1850").sort_key()
        self.assertLess(a, b)

    def test_invalid(self):
        self.assertFalse(parse_date("(inconnue)").is_known)
        self.assertIsNone(parse_date(""))


class EncodingTest(unittest.TestCase):
    def test_ansel(self):
        # ANSEL : diacritique AVANT la lettre de base
        self.assertEqual(decode_ansel(b"Ren\xe2e Fran\xf0cois"), "René François")

    def test_declared_ansi(self):
        raw = "0 HEAD\n1 CHAR ANSI\n0 @I1@ INDI\n1 NAME Hélène /Gérard/\n".encode("cp1252")
        text, enc = decode_gedcom_bytes(raw)
        self.assertIn("Hélène", text)
        self.assertIn("1252", enc)

    def test_utf8_mislabelled(self):
        raw = "0 HEAD\n1 CHAR ANSEL\n0 @I1@ INDI\n1 NAME Émile /Noël/\n".encode("utf-8")
        text, _ = decode_gedcom_bytes(raw)
        self.assertIn("Émile", text)

    def test_conc_cont(self):
        nodes = parse_nodes("0 @N1@ NOTE Début\n1 CONC  suite\n1 CONT ligne 2\n")
        self.assertEqual(nodes[0].value, "Début suite\nligne 2")


class LoadTest(unittest.TestCase):
    def test_sample(self):
        db = load_gedcom(SAMPLE)
        self.assertEqual(len(db.persons), 56)
        self.assertEqual(len(db.families), 22)
        lucas = db.persons["I1"]
        self.assertEqual((lucas.given, lucas.surname, lucas.sex), ("Lucas", "Martin", "M"))
        self.assertTrue(lucas.birth.place.startswith("Lyon"))
        # photo relative et photo en chemin Windows absolu (résolue par nom)
        self.assertTrue(lucas.photo and os.path.isfile(lucas.photo))
        self.assertTrue(db.persons["I4"].photo and db.persons["I4"].photo.endswith("chloe.png"))
        self.assertEqual(db.full_siblings("I1"), ["I2", "I1", "I3"])
        self.assertEqual([f.id for f in db.unions("I1")], ["F1", "F2"])

    def test_zip(self):
        with tempfile.TemporaryDirectory() as d:
            z = os.path.join(d, "export.zip")
            sample_dir = os.path.dirname(SAMPLE)
            with zipfile.ZipFile(z, "w") as zf:
                zf.write(SAMPLE, "export/famille.ged")
                zf.write(os.path.join(sample_dir, "photos", "lucas.png"), "export/photos/lucas.png")
            db = load_gedcom(z)
            self.assertEqual(len(db.persons), 56)
            self.assertTrue(db.persons["I1"].photo)

    def test_not_gedcom(self):
        with tempfile.NamedTemporaryFile("w", suffix=".ged", delete=False) as fh:
            fh.write("bonjour\n")
        try:
            with self.assertRaises(ValueError):
                load_gedcom(fh.name)
        finally:
            os.remove(fh.name)


if __name__ == "__main__":
    unittest.main()
