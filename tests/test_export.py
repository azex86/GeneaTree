import os
import struct
import tempfile
import unittest
import zlib

import numpy as np
from helpers import SAMPLE

from geneatree.cardtext import TextOptions
from geneatree.export import (PdfOptions, PngOptions, export_pdf, export_png, pdf_plan,
                              png_size, render_region)
from geneatree.gedcom import load_gedcom
from geneatree.pipeline import build_scene
from geneatree.render import TreeRenderer
from geneatree.selection import Params
from geneatree.themes import THEMES


def read_png(path):
    with open(path, "rb") as fh:
        data = fh.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    chunks = {}
    idat = b""
    while pos < len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + n]
        crc = struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])[0]
        assert crc == zlib.crc32(kind + body) & 0xFFFFFFFF
        if kind == b"IDAT":
            idat += body
        else:
            chunks[kind] = body
        pos += 12 + n
    w, h = struct.unpack(">II", chunks[b"IHDR"][:8])
    raw = zlib.decompress(idat)
    arr = np.frombuffer(raw, dtype=np.uint8).reshape(h, 1 + 3 * w)[:, 1:].reshape(h, w, 3)
    return w, h, chunks, arr


class ExportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db = load_gedcom(SAMPLE)
        _, scene = build_scene(db, Params(["I1"], 3, 1, 1), TextOptions())
        cls.r = TreeRenderer(scene, db, THEMES["linen"], TextOptions())

    def test_png_dpi_and_tiles(self):
        o = PngOptions(dpi=150)
        W, H, _ = png_size(self.r, o)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.png")
            self.assertEqual(export_png(self.r, path, o), (W, H))
            w, h, chunks, arr = read_png(path)
            self.assertEqual((w, h), (W, H))
            ppm = struct.unpack(">II", chunks[b"pHYs"][:8])[0]
            self.assertAlmostEqual(ppm * 0.0254, 150, delta=0.5)
            # le rendu par bandes est identique au rendu d'un seul bloc
            whole = render_region(self.r, 0, 0, W, H, 150 / 72)
            diff = np.abs(arr.astype(int) - whole.astype(int))
            self.assertLessEqual(np.percentile(diff, 99.9), 8)

    def test_png_width(self):
        W, H, s = png_size(self.r, PngOptions(dpi=300, width_mm=500))
        self.assertAlmostEqual(W / 300 * 25.4, 500, delta=0.2)

    def test_pdf_modes(self):
        with tempfile.TemporaryDirectory() as d:
            for o, pages in ((PdfOptions(mode="custom", width_mm=1000), 1),
                             (PdfOptions(mode="fit", paper="A4"), 1),
                             (PdfOptions(mode="tile", paper="A4", scale=1.0), None)):
                path = os.path.join(d, f"{o.mode}.pdf")
                n = export_pdf(self.r, path, o)
                plan = pdf_plan(self.r, o)
                self.assertEqual(n, len(plan["pages"]))
                if pages:
                    self.assertEqual(n, pages)
                with open(path, "rb") as fh:
                    head = fh.read(5)
                self.assertEqual(head, b"%PDF-")
                if o.mode == "custom":
                    self.assertAlmostEqual(plan["final_mm"][0], 1000, delta=0.01)


if __name__ == "__main__":
    unittest.main()
