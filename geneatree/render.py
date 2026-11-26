"""Rendu de l'arbre avec QPainter.

Le même code dessine la prévisualisation (widget), l'export PDF (vectoriel)
et l'export PNG (par bandes) : le résultat est donc identique, seule la
résolution change.
"""
from __future__ import annotations

import math
import os
from collections import defaultdict

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QImage, QImageReader, QPainter, QPainterPath,
                           QPainterPathStroker,
                           QPen, QTransform)

from .cardtext import (BOX_PAD_X, CARD_PAD_X, PHOTO_H, PHOTO_W, TEXT_SCALE, CardContent,
                       TextOptions, box_lines, card_content, text_area)
from .layout import Scene, SceneBox, SceneCard
from .model import Database
from .themes import Theme, ornament_paths

PAGE_MARGIN = 36.0
GRID = 512.0


class PhotoCache:
    """Photos chargées à la demande, à plusieurs résolutions."""

    LEVELS = (96, 256, 640, 1600)

    def __init__(self):
        self._cache: dict[tuple[str, int], QImage | None] = {}

    def get(self, path: str, need_px: float) -> QImage | None:
        level = next((lv for lv in self.LEVELS if lv >= need_px), self.LEVELS[-1])
        key = (path, level)
        if key in self._cache:
            return self._cache[key]
        img = None
        if os.path.isfile(path):
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid() and max(size.width(), size.height()) > level:
                size.scale(level, level, Qt.AspectRatioMode.KeepAspectRatio)
                reader.setScaledSize(size)
            im = reader.read()
            if not im.isNull():
                img = im.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        self._cache[key] = img
        return img

    def clear(self):
        self._cache.clear()


class TreeRenderer:
    def __init__(self, scene: Scene, db: Database, theme: Theme, opts: TextOptions,
                 photos: PhotoCache | None = None):
        self.scene = scene
        self.db = db
        self.opts = opts
        self.photos = photos or PhotoCache()
        self.theme = theme
        self._content: dict[tuple[str, bool], CardContent] = {}
        self._boxes: dict[str, list[str]] = {}
        self._orn_cache: dict[float, tuple] = {}
        self._build_index()

    # -- configuration ------------------------------------------------------
    def set_theme(self, theme: Theme):
        self.theme = theme
        self._content.clear()
        self._boxes.clear()

    @property
    def page_rect(self) -> QRectF:
        x, y, w, h = self.scene.bounds
        m = PAGE_MARGIN
        return QRectF(x - m, y - m, w + 2 * m, h + 2 * m)

    def content(self, pid: str, duplicate: bool = False) -> CardContent:
        key = (pid, duplicate)
        c = self._content.get(key)
        if c is None:
            c = self._content[key] = card_content(self.db.persons[pid], self.theme.fonts,
                                                  self.opts, duplicate)
        return c

    # -- index spatial ---------------------------------------------------------
    def _build_index(self):
        grid: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)

        def add(kind: int, idx: int, x0: float, y0: float, x1: float, y1: float):
            for i in range(int(math.floor(x0 / GRID)), int(math.floor(x1 / GRID)) + 1):
                for j in range(int(math.floor(y0 / GRID)), int(math.floor(y1 / GRID)) + 1):
                    grid[(i, j)].append((kind, idx))

        for i, c in enumerate(self.scene.cards):
            add(0, i, c.x - 3, c.y - 3, c.x + c.w + 3, c.y + c.h + 3)
        for i, b in enumerate(self.scene.boxes):
            add(1, i, b.x, b.y, b.x + b.w, b.y + b.h)
        for i, ln in enumerate(self.scene.lines):
            add(2, i, min(ln.x1, ln.x2) - 5, ln.y1 - 5, max(ln.x1, ln.x2) + 5, ln.y2 + 5)
        self._grid = grid

    def query(self, rect: QRectF | None) -> tuple[list[int], list[int], list[int]]:
        if rect is None:
            return (list(range(len(self.scene.cards))), list(range(len(self.scene.boxes))),
                    list(range(len(self.scene.lines))))
        found: tuple[set, set, set] = (set(), set(), set())
        for i in range(int(math.floor(rect.left() / GRID)), int(math.floor(rect.right() / GRID)) + 1):
            for j in range(int(math.floor(rect.top() / GRID)), int(math.floor(rect.bottom() / GRID)) + 1):
                for kind, idx in self._grid.get((i, j), ()):
                    found[kind].add(idx)
        return sorted(found[0]), sorted(found[1]), sorted(found[2])

    def card_at(self, x: float, y: float) -> SceneCard | None:
        cards, _, _ = self.query(QRectF(x - 1, y - 1, 2, 2))
        for i in cards:
            c = self.scene.cards[i]
            if c.x <= x <= c.x + c.w and c.y <= y <= c.y + c.h:
                return c
        return None

    # -- rendu -----------------------------------------------------------------
    def paint(self, p: QPainter, rect: QRectF | None, px_per_unit: float,
              draw_background: bool = True):
        """Dessine la portion ``rect`` (coordonnées de l'arbre) de l'arbre.
        ``px_per_unit`` sert uniquement à choisir la résolution des photos et à
        omettre les détails illisibles en prévisualisation très dézoomée."""
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        page = self.page_rect
        area = page if rect is None else rect.intersected(page)
        if draw_background:
            self.paint_background(p, area, px_per_unit)
        cards, boxes, lines = self.query(rect)
        self._paint_lines(p, lines)
        draw_text = px_per_unit * 6.9 >= 1.4
        draw_details = px_per_unit * 150 >= 24
        for i in cards:
            self._paint_card(p, self.scene.cards[i], px_per_unit, draw_text, draw_details)
        for i in boxes:
            self._paint_box(p, self.scene.boxes[i], draw_text)

    def paint_background(self, p: QPainter, area: QRectF, px_per_unit: float = 1e6):
        t = self.theme
        br = t.brush("background", px_per_unit)
        if br is not None:
            p.fillRect(area, t.background)
            p.fillRect(area, br)
        else:
            p.fillRect(area, t.background)

    def _paint_lines(self, p: QPainter, idxs: list[int]):
        t = self.theme
        path = QPainterPath()
        hop_r = 3.2
        for i in idxs:
            ln = self.scene.lines[i]
            if ln.hops:
                path.moveTo(ln.x1, ln.y1)
                for hx in ln.hops:
                    path.lineTo(hx - hop_r, ln.y1)
                    path.arcTo(QRectF(hx - hop_r, ln.y1 - hop_r, 2 * hop_r, 2 * hop_r), 180, -180)
                path.lineTo(ln.x2, ln.y2)
            else:
                path.moveTo(ln.x1, ln.y1)
                path.lineTo(ln.x2, ln.y2)
        # Le contour du trait est rempli d'un seul tenant : les jonctions en T ou
        # en L ne sont pas « doublées » (pas de points plus sombres).
        stroker = QPainterPathStroker()
        stroker.setWidth(t.line_width)
        stroker.setCapStyle(Qt.PenCapStyle.SquareCap)
        stroker.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        outline = stroker.createStroke(path)
        outline.setFillRule(Qt.FillRule.WindingFill)
        p.fillPath(outline, t.line_color)

    def _ornaments(self, size: float):
        key = round(size, 2)
        if key not in self._orn_cache:
            stroke, fill = ornament_paths()
            tr = QTransform.fromScale(size, size)
            self._orn_cache[key] = (tr.map(stroke), tr.map(fill))
        return self._orn_cache[key]

    def _paint_card(self, p: QPainter, c: SceneCard, px: float, draw_text: bool,
                    draw_details: bool):
        t = self.theme
        rect = QRectF(c.x, c.y, c.w, c.h)
        r = t.card_radius
        path = QPainterPath()
        path.addRoundedRect(rect, r, r)
        if t.shadow and draw_details:
            p.fillPath(path.translated(1.3, 1.8), QColor(40, 25, 10, 60))
        p.fillPath(path, t.card_fill)
        br = t.brush("card", px)
        if br is not None and draw_details:
            p.fillPath(path, br)
        if t.frame == "rococo" and draw_details:
            # Bords légèrement brunis (papier ancien). Traits concentriques à
            # alpha constant plutôt qu'un dégradé transparent, mal restitué en PDF.
            p.setBrush(Qt.BrushStyle.NoBrush)
            for k, alpha in ((0.9, 34), (2.4, 20), (4.2, 11), (6.4, 5)):
                p.setPen(QPen(QColor(120, 88, 46, alpha), 1.8))
                p.drawRoundedRect(rect.adjusted(k, k, -k, -k), max(0.0, r - k), max(0.0, r - k))
        is_root = c.role == "root"
        bw = t.root_border_width if is_root else t.card_border_width
        pen = QPen(t.card_border, bw)
        if c.duplicate:
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        if t.frame == "rococo" and draw_details:
            inner = rect.adjusted(3.2, 3.2, -3.2, -3.2)
            p.setPen(QPen(t.card_border, 0.35))
            p.drawRoundedRect(inner, max(0.0, r - 3), max(0.0, r - 3))
            self._paint_rococo(p, rect)
        content = self.content(c.pid, c.duplicate)
        if content.has_photo and draw_details:
            self._paint_photo(p, c, px)
        if draw_text:
            self._paint_card_text(p, c, content)

    def _paint_rococo(self, p: QPainter, rect: QRectF):
        t = self.theme
        size = min(26.0, rect.height() * 0.46, rect.width() * 0.2)
        stroke, fill = self._ornaments(size)
        pen = QPen(t.ornament_color, 0.95, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                   Qt.PenJoinStyle.RoundJoin)
        inset = 1.2
        corners = (
            (rect.left() + inset, rect.top() + inset, 1, 1),
            (rect.right() - inset, rect.top() + inset, -1, 1),
            (rect.left() + inset, rect.bottom() - inset, 1, -1),
            (rect.right() - inset, rect.bottom() - inset, -1, -1),
        )
        for x, y, sx, sy in corners:
            p.save()
            p.translate(x, y)
            p.scale(sx, sy)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(pen)
            p.drawPath(stroke)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(t.ornament_color)
            p.drawPath(fill)
            p.restore()

    def _paint_photo(self, p: QPainter, c: SceneCard, px: float):
        person = self.db.persons[c.pid]
        path = person.photo
        if not path:
            return
        img = self.photos.get(path, PHOTO_H * max(px, 0.5) * 1.5)
        if img is None:
            return
        target = QRectF(c.x + CARD_PAD_X, c.y + c.inset + (c.h - c.inset - PHOTO_H) / 2,
                        PHOTO_W, PHOTO_H)
        iw, ih = img.width(), img.height()
        ta = target.width() / target.height()
        if iw / ih > ta:
            sw = ih * ta
            src = QRectF((iw - sw) / 2, 0, sw, ih)
        else:
            sh = iw / ta
            src = QRectF(0, max(0.0, (ih - sh) * 0.25), iw, sh)
        clip = QPainterPath()
        clip.addRoundedRect(target, 2.0, 2.0)
        p.save()
        p.setClipPath(clip, Qt.ClipOperation.IntersectClip)
        p.drawImage(target, img, src)
        p.restore()
        p.setPen(QPen(self.theme.card_border, 0.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(target, 2.0, 2.0)

    def _paint_card_text(self, p: QPainter, c: SceneCard, cc: CardContent):
        t = self.theme
        fs = t.fonts
        ax, aw = text_area(cc.has_photo)
        lh_n = fs.line_height("name")
        lh_d = fs.line_height("detail")
        total = len(cc.name_lines) * lh_n
        if cc.detail_lines:
            total += 2.5 + len(cc.detail_lines) * lh_d
        y = c.inset + (c.h - c.inset - total) / 2
        S = TEXT_SCALE
        p.save()
        p.translate(c.x, c.y)
        p.scale(1 / S, 1 / S)
        p.setFont(fs.fonts["name"])
        p.setPen(t.name_color)
        for line in cc.name_lines:
            self._text_line(p, fs, "name", line, ax, aw, y + fs.ascent("name"))
            y += lh_n
        if cc.detail_lines:
            y += 2.5
            p.setFont(fs.fonts["detail"])
            p.setPen(t.text_color)
            for line in cc.detail_lines:
                self._text_line(p, fs, "detail", line, ax, aw, y + fs.ascent("detail"))
                y += lh_d
        p.restore()

    @staticmethod
    def _text_line(p: QPainter, fs, style: str, text: str, ax: float, aw: float, base: float):
        S = TEXT_SCALE
        w = fs.width(style, text)
        if w > aw:  # sécurité : compression horizontale plutôt que débordement
            p.save()
            p.translate(ax * S, base * S)
            p.scale(aw / w, 1.0)
            p.drawText(QPointF(0, 0), text)
            p.restore()
            return
        p.drawText(QPointF((ax + (aw - w) / 2) * S, base * S), text)

    def box_lines(self, fid: str) -> list[str]:
        lines = self._boxes.get(fid)
        if lines is None:
            lines = self._boxes[fid] = box_lines(self.db.families[fid], self.theme.fonts, self.opts)
        return lines

    def _paint_box(self, p: QPainter, b: SceneBox, draw_text: bool):
        t = self.theme
        rect = QRectF(b.x, b.y, b.w, b.h)
        p.setPen(QPen(t.box_border, 0.6))
        p.setBrush(t.box_fill)
        p.drawRoundedRect(rect, t.box_radius, t.box_radius)
        if not draw_text:
            return
        lines = self.box_lines(b.fid)
        if not lines:
            return
        fs = t.fonts
        lh = fs.line_height("box")
        y = (b.h - lh * len(lines)) / 2
        S = TEXT_SCALE
        p.save()
        p.translate(b.x, b.y)
        p.scale(1 / S, 1 / S)
        p.setFont(fs.fonts["box"])
        p.setPen(t.box_text)
        for line in lines:
            self._text_line(p, fs, "box", line, BOX_PAD_X, b.w - 2 * BOX_PAD_X, y + fs.ascent("box"))
            y += lh
        p.restore()
