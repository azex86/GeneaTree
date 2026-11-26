"""Export PDF (vectoriel) et PNG (haute résolution, rendu par bandes).

Unités : 1 unité d'arbre = 1 point (1/72 de pouce) à l'échelle 100 %.

* PDF : texte, cadres et connecteurs restent vectoriels ; les photos sont
  intégrées à leur meilleure résolution disponible (plafonnée à 1600 px).
* PNG : l'image est calculée par bandes horizontales et compressée au fil
  de l'eau, ce qui permet des fichiers de plusieurs gigapixels sans saturer
  la mémoire. La résolution (DPI) est inscrite dans le fichier (bloc pHYs).
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from typing import Callable

import numpy as np
from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen

from .render import TreeRenderer

MM_PER_PT = 25.4 / 72.0

PAPER_FORMATS = {
    "A4": (210.0, 297.0),
    "A3": (297.0, 420.0),
    "A2": (420.0, 594.0),
    "A1": (594.0, 841.0),
    "A0": (841.0, 1189.0),
    "2A0": (1189.0, 1682.0),
    "B1": (707.0, 1000.0),
    "Lettre US": (215.9, 279.4),
    "Tabloïd": (279.4, 431.8),
}

PDF_MAX_MM = 5080.0   # 200 pouces : limite usuelle des lecteurs PDF

Progress = Callable[[float], bool]   # renvoie False pour annuler


class ExportCancelled(Exception):
    pass


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
@dataclass
class PdfOptions:
    mode: str = "custom"        # "custom" (taille libre), "fit" (ajusté au format), "tile" (mosaïque)
    width_mm: float = 0.0       # mode custom : largeur finale de l'arbre (0 = échelle)
    scale: float = 1.0          # mode custom / tile : échelle (1 = 100 %)
    paper: str = "A0"
    orientation: str = "auto"   # auto, portrait, landscape
    margin_mm: float = 10.0
    overlap_mm: float = 10.0
    custom_paper: tuple[float, float] | None = None


def tree_size_mm(renderer: TreeRenderer) -> tuple[float, float]:
    r = renderer.page_rect
    return r.width() * MM_PER_PT, r.height() * MM_PER_PT


def pdf_plan(renderer: TreeRenderer, o: PdfOptions) -> dict:
    """Calcule les pages : liste de (taille page mm, rectangle source, échelle)."""
    tw, th = tree_size_mm(renderer)
    page = renderer.page_rect
    if o.mode == "custom":
        scale = (o.width_mm / tw) if o.width_mm > 0 else o.scale
        pw, ph = tw * scale + 2 * o.margin_mm, th * scale + 2 * o.margin_mm
        return {"pages": [((pw, ph), page, scale, (o.margin_mm, o.margin_mm))],
                "scale": scale, "final_mm": (tw * scale, th * scale)}
    pw, ph = o.custom_paper if o.paper == "custom" and o.custom_paper else PAPER_FORMATS.get(o.paper, PAPER_FORMATS["A0"])
    if o.mode == "fit":
        cands = []
        orients = {"portrait": [(min(pw, ph), max(pw, ph))],
                   "landscape": [(max(pw, ph), min(pw, ph))]}.get(
            o.orientation, [(min(pw, ph), max(pw, ph)), (max(pw, ph), min(pw, ph))])
        for (w, h) in orients:
            s = min((w - 2 * o.margin_mm) / tw, (h - 2 * o.margin_mm) / th)
            cands.append((s, w, h))
        s, w, h = max(cands)
        ox = (w - tw * s) / 2
        oy = (h - th * s) / 2
        return {"pages": [((w, h), page, s, (ox, oy))], "scale": s, "final_mm": (tw * s, th * s)}
    # mosaïque
    if o.orientation == "landscape":
        pw, ph = max(pw, ph), min(pw, ph)
    else:
        pw, ph = min(pw, ph), max(pw, ph)
    s = o.scale
    uw = pw - 2 * o.margin_mm         # zone imprimable (mm)
    uh = ph - 2 * o.margin_mm
    step_w = uw - o.overlap_mm
    step_h = uh - o.overlap_mm
    fw, fh = tw * s, th * s
    cols = max(1, int(np.ceil((fw - o.overlap_mm) / step_w))) if fw > uw else 1
    rows = max(1, int(np.ceil((fh - o.overlap_mm) / step_h))) if fh > uh else 1
    pages = []
    unit_per_mm = 1.0 / (MM_PER_PT * s)
    for r in range(rows):
        for c in range(cols):
            x_mm = c * step_w
            y_mm = r * step_h
            src = QRectF(page.left() + x_mm * unit_per_mm, page.top() + y_mm * unit_per_mm,
                         uw * unit_per_mm, uh * unit_per_mm)
            pages.append(((pw, ph), src, s, (o.margin_mm, o.margin_mm), (r + 1, c + 1, rows, cols)))
    return {"pages": pages, "scale": s, "final_mm": (fw, fh), "grid": (rows, cols)}


def export_pdf(renderer: TreeRenderer, path: str, o: PdfOptions,
               progress: Progress | None = None, title: str = "Arbre généalogique") -> int:
    plan = pdf_plan(renderer, o)
    pages = plan["pages"]
    writer = QPdfWriter(path)
    writer.setTitle(title)
    writer.setCreator("GeneaTree")
    writer.setResolution(1200)
    dpi = writer.resolution()

    def page_layout(w_mm, h_mm):
        size = QPageSize(QSizeF(w_mm, h_mm), QPageSize.Unit.Millimeter, "Arbre",
                         QPageSize.SizeMatchPolicy.ExactMatch)
        orient = QPageLayout.Orientation.Portrait
        return QPageLayout(size, orient, QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)

    first = pages[0]
    writer.setPageLayout(page_layout(*first[0]))
    painter = QPainter()
    if not painter.begin(writer):
        raise IOError(f"Impossible d'écrire « {path} ».")
    try:
        for i, pg in enumerate(pages):
            (w_mm, h_mm), src, s, (ox_mm, oy_mm) = pg[:4]
            if i > 0:
                writer.setPageLayout(page_layout(w_mm, h_mm))
                writer.newPage()
            dev_per_mm = dpi / 25.4
            px_per_unit = s * MM_PER_PT * dev_per_mm
            painter.save()
            # fond de page complet (y compris marges) en mode « custom » et « fit »
            full = QRectF(0, 0, w_mm * dev_per_mm, h_mm * dev_per_mm)
            if o.mode != "tile":
                painter.save()
                painter.translate(ox_mm * dev_per_mm, oy_mm * dev_per_mm)
                painter.scale(px_per_unit, px_per_unit)
                painter.translate(-src.left(), -src.top())
                inv = painter.transform().inverted()[0]
                renderer.paint_background(painter, inv.mapRect(full))
                painter.restore()
            painter.translate(ox_mm * dev_per_mm, oy_mm * dev_per_mm)
            clip = QRectF(0, 0, src.width() * px_per_unit, src.height() * px_per_unit)
            painter.setClipRect(clip)
            painter.scale(px_per_unit, px_per_unit)
            painter.translate(-src.left(), -src.top())
            renderer.paint(painter, src, 1e6, draw_background=(o.mode == "tile"))
            painter.restore()
            if o.mode == "tile" and len(pg) > 4:
                r, c, rows, cols = pg[4]
                _tile_marks(painter, w_mm, h_mm, ox_mm, oy_mm, dev_per_mm, r, c, rows, cols)
            if progress and not progress((i + 1) / len(pages)):
                raise ExportCancelled()
    finally:
        painter.end()
    return len(pages)


def _tile_marks(p: QPainter, w_mm, h_mm, m_x, m_y, k, r, c, rows, cols):
    p.save()
    pen = QPen(QColor(120, 120, 120), 0.2 * k)
    p.setPen(pen)
    x0, y0 = m_x * k, m_y * k
    x1, y1 = (w_mm - m_x) * k, (h_mm - m_y) * k
    L = 4 * k
    for (x, y, dx, dy) in ((x0, y0, -1, -1), (x1, y0, 1, -1), (x0, y1, -1, 1), (x1, y1, 1, 1)):
        p.drawLine(int(x), int(y), int(x + dx * L), int(y))
        p.drawLine(int(x), int(y), int(x), int(y + dy * L))
    f = QFont("DejaVu Sans")
    f.setPixelSize(max(1, int(2.6 * k)))
    p.setFont(f)
    p.drawText(QRectF(x0, (h_mm - m_y + 1) * k, x1 - x0, 5 * k),
               Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop,
               f"Page ligne {r}/{rows}, colonne {c}/{cols}")
    p.restore()


# ---------------------------------------------------------------------------
# PNG
# ---------------------------------------------------------------------------
@dataclass
class PngOptions:
    dpi: float = 300.0
    scale: float = 1.0          # échelle d'impression (1 = 100 %)
    width_mm: float = 0.0       # si > 0, impose la largeur imprimée


def png_size(renderer: TreeRenderer, o: PngOptions) -> tuple[int, int, float]:
    tw, th = tree_size_mm(renderer)
    scale = (o.width_mm / tw) if o.width_mm > 0 else o.scale
    px_per_mm = o.dpi / 25.4
    return (max(1, int(round(tw * scale * px_per_mm))),
            max(1, int(round(th * scale * px_per_mm))), scale)


class _PngWriter:
    def __init__(self, fh, w: int, h: int, dpi: float):
        self.fh = fh
        fh.write(b"\x89PNG\r\n\x1a\n")
        self._chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        ppm = int(round(dpi / 0.0254))
        self._chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1))
        self.z = zlib.compressobj(6)

    def _chunk(self, kind: bytes, data: bytes):
        self.fh.write(struct.pack(">I", len(data)))
        self.fh.write(kind)
        self.fh.write(data)
        self.fh.write(struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    def rows(self, rgb: np.ndarray):
        h = rgb.shape[0]
        filt = np.zeros((h, 1), dtype=np.uint8)
        raw = np.hstack([filt, rgb.reshape(h, -1)])
        data = self.z.compress(raw.tobytes())
        if data:
            self._chunk(b"IDAT", data)

    def close(self):
        data = self.z.flush()
        if data:
            self._chunk(b"IDAT", data)
        self._chunk(b"IEND", b"")


def render_region(renderer: TreeRenderer, x0: int, y0: int, w: int, h: int,
                  px_per_unit: float) -> np.ndarray:
    """Rend un rectangle de pixels (x0, y0, w, h) de l'image finale → tableau RGB."""
    page = renderer.page_rect
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(255, 255, 255))
    p = QPainter(img)
    p.translate(-x0, -y0)
    p.scale(px_per_unit, px_per_unit)
    p.translate(-page.left(), -page.top())
    src = QRectF(page.left() + x0 / px_per_unit, page.top() + y0 / px_per_unit,
                 w / px_per_unit, h / px_per_unit)
    renderer.paint(p, src.adjusted(-2, -2, 2, 2), px_per_unit)
    p.end()
    ptr = img.constBits()
    arr = np.frombuffer(ptr, dtype=np.uint8).reshape(h, img.bytesPerLine())[:, : w * 4]
    arr = arr.reshape(h, w, 4)
    return arr[..., [2, 1, 0]].copy()   # BGRA (petit-boutiste) → RGB


def export_png(renderer: TreeRenderer, path: str, o: PngOptions,
               progress: Progress | None = None) -> tuple[int, int]:
    W, H, scale = png_size(renderer, o)
    px_per_unit = o.dpi / 72.0 * scale
    tile_w = 8192
    strip_h = int(max(16, min(H, 2048, 64_000_000 // (min(W, tile_w) * 4))))
    with open(path, "wb") as fh:
        wr = _PngWriter(fh, W, H, o.dpi)
        y = 0
        while y < H:
            sh = min(strip_h, H - y)
            parts = []
            x = 0
            while x < W:
                tw = min(tile_w, W - x)
                parts.append(render_region(renderer, x, y, tw, sh, px_per_unit))
                x += tw
            wr.rows(parts[0] if len(parts) == 1 else np.hstack(parts))
            y += sh
            if progress and not progress(y / H):
                raise ExportCancelled()
        wr.close()
    return W, H
