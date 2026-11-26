"""Thèmes graphiques.

Un thème ne modifie QUE l'apparence (couleurs, textures, cadres, police
d'affichage) : la géométrie des fiches est fixée par ``cardtext`` et la
disposition par ``layout``. Les textures sont générées procéduralement
(aucun fichier externe) et les ornements sont vectoriels, ce qui garantit
leur netteté à l'export PDF.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QBrush, QColor, QImage, QPainterPath, QTransform

from .cardtext import FontSet


@dataclass
class Theme:
    key: str
    label: str
    font_family: str
    background: QColor
    card_fill: QColor
    card_border: QColor
    card_border_width: float
    root_border_width: float
    card_radius: float
    text_color: QColor
    name_color: QColor
    line_color: QColor
    line_width: float
    box_fill: QColor
    box_border: QColor
    box_text: QColor
    box_radius: float
    frame: str = "simple"            # "simple" ou "rococo"
    ornament_color: QColor | None = None
    background_texture: str | None = None
    card_texture: str | None = None
    shadow: bool = False
    _fonts: FontSet | None = None
    _brushes: dict | None = None

    @property
    def fonts(self) -> FontSet:
        if self._fonts is None:
            self._fonts = FontSet(self.font_family)
        return self._fonts

    def brush(self, which: str, px_per_unit: float = 1e6) -> QBrush | None:
        """Brosse texturée adaptée à la résolution de sortie.

        Une pyramide d'images pré-réduites (« mipmaps ») évite le moiré
        lorsque la texture est fortement réduite (vue dézoomée)."""
        name = self.background_texture if which == "background" else self.card_texture
        if not name:
            return None
        if self._brushes is None:
            self._brushes = {}
        levels = _mip_levels(name)
        units = levels[0][1]
        # plus petit niveau dont la densité (px/unité) couvre la sortie
        chosen = 0
        for i, (img, _) in enumerate(levels):
            if img.width() / units >= px_per_unit:
                chosen = i
        key = (which, chosen)
        br = self._brushes.get(key)
        if br is None:
            img = levels[chosen][0]
            br = QBrush(img)
            sc = units / img.width()
            br.setTransform(QTransform.fromScale(sc, sc))
            self._brushes[key] = br
        return br


# ---------------------------------------------------------------------------
# Textures procédurales (raccordables)
# ---------------------------------------------------------------------------
def _periodic_noise(n: int, scale: float, rng: np.random.Generator) -> np.ndarray:
    """Bruit basse fréquence périodique (filtrage dans l'espace de Fourier)."""
    white = rng.normal(size=(n, n))
    f = np.fft.fft2(white)
    fy = np.fft.fftfreq(n)[:, None]
    fx = np.fft.fftfreq(n)[None, :]
    r = np.sqrt(fx * fx + fy * fy)
    filt = np.exp(-(r * scale) ** 2)
    out = np.real(np.fft.ifft2(f * filt))
    out -= out.mean()
    sd = out.std() or 1.0
    return out / sd


def _to_qimage(rgb: np.ndarray) -> QImage:
    rgb = np.clip(rgb, 0, 255).astype(np.uint8)
    h, w, _ = rgb.shape
    rgba = np.empty((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = rgb
    rgba[..., 3] = 255
    img = QImage(rgba.tobytes(), w, h, 4 * w, QImage.Format.Format_RGBA8888)
    return img.copy()


_TEX_CACHE: dict[str, tuple[QImage, float]] = {}


def linen_texture() -> tuple[QImage, float]:
    """Toile de lin / jute tissée. Retourne (image, taille en unités)."""
    if "linen" in _TEX_CACHE:
        return _TEX_CACHE["linen"]
    n = 512
    rng = np.random.default_rng(1789)
    p = 8  # largeur d'un fil en pixels
    k = n // p
    yy, xx = np.mgrid[0:n, 0:n]
    # irrégularités par fil (teinte et épaisseur)
    row_var = np.repeat(rng.normal(0, 1, k), p)[:, None]
    col_var = np.repeat(rng.normal(0, 1, k), p)[None, :]
    # profil arrondi des fils
    prof_h = np.sin(np.pi * ((yy % p) + 0.5) / p) ** 0.7
    prof_v = np.sin(np.pi * ((xx % p) + 0.5) / p) ** 0.7
    # armure toile : alternance dessus / dessous
    over = ((xx // p + yy // p) % 2) == 0
    # légère modulation le long des fils
    along_h = np.sin(2 * np.pi * (xx % (2 * p)) / (2 * p))
    along_v = np.sin(2 * np.pi * (yy % (2 * p)) / (2 * p))
    shade_h = 0.74 + 0.30 * prof_h + 0.06 * along_h + 0.018 * row_var
    shade_v = 0.74 + 0.30 * prof_v + 0.06 * along_v + 0.018 * col_var
    shade = np.where(over, shade_h, shade_v)
    # ombre portée d'un fil sur l'autre au croisement
    edge = np.where(over, (yy % p == 0) | (yy % p == p - 1), (xx % p == 0) | (xx % p == p - 1))
    shade = shade - 0.06 * edge
    # « slubs » : irrégularités le long de quelques fils
    slub_h = np.repeat(rng.normal(0, 1, k), p)[:, None] * (_periodic_noise(n, 90, rng) > 1.2)
    slub = np.where(over, slub_h, slub_h.T) * 0.03
    grain = rng.normal(0, 0.02, (n, n))
    mott = _periodic_noise(n, 6, rng) * 0.012
    v = shade + slub + grain + mott
    base = np.array([214, 184, 136], dtype=np.float64)
    rgb = base[None, None, :] * v[..., None]
    # légère variation de teinte (fils plus gris / plus dorés)
    tint = np.where(over, row_var, col_var) * 2.0
    rgb[..., 0] += tint
    rgb[..., 2] -= tint * 0.6
    img = _to_qimage(rgb)
    _TEX_CACHE["linen"] = (img, 120.0)
    return _TEX_CACHE["linen"]


def paper_texture() -> tuple[QImage, float]:
    """Papier ancien légèrement marbré."""
    if "paper" in _TEX_CACHE:
        return _TEX_CACHE["paper"]
    n = 512
    rng = np.random.default_rng(1515)
    mott = _periodic_noise(n, 40, rng) * 0.018 + _periodic_noise(n, 12, rng) * 0.010
    fibers = _periodic_noise(n, 2.5, rng) * 0.010
    grain = rng.normal(0, 0.008, (n, n))
    v = 1.0 + mott + fibers + grain
    base = np.array([248, 241, 222], dtype=np.float64)
    rgb = base[None, None, :] * v[..., None]
    rgb[..., 2] -= np.clip(mott, 0, None) * 160
    img = _to_qimage(rgb)
    _TEX_CACHE["paper"] = (img, 180.0)
    return _TEX_CACHE["paper"]


TEXTURES = {"linen": linen_texture, "paper": paper_texture}
_MIPS: dict[str, list[tuple[QImage, float]]] = {}


def _mip_levels(name: str) -> list[tuple[QImage, float]]:
    """Niveaux de la texture, du plus détaillé au plus réduit (moyenne par blocs)."""
    if name not in _MIPS:
        img, units = TEXTURES[name]()
        levels = [(img, units)]
        arr = _from_qimage(img).astype(np.float32)
        while arr.shape[0] > 16:
            arr = (arr[0::2, 0::2] + arr[1::2, 0::2] + arr[0::2, 1::2] + arr[1::2, 1::2]) / 4
            levels.append((_to_qimage(arr), units))
        _MIPS[name] = levels
    return _MIPS[name]


def _from_qimage(img: QImage) -> np.ndarray:
    img = img.convertToFormat(QImage.Format.Format_RGBA8888)
    h, w = img.height(), img.width()
    arr = np.frombuffer(img.constBits(), dtype=np.uint8).reshape(h, img.bytesPerLine())
    return arr[:, : w * 4].reshape(h, w, 4)[..., :3].copy()


# ---------------------------------------------------------------------------
# Ornement rococo (coin supérieur gauche, dans un carré de 1 × 1)
# ---------------------------------------------------------------------------
def _spiral(cx, cy, r0, r1, a0, turns, ccw=True, steps=40) -> list[QPointF]:
    pts = []
    total = 2 * math.pi * turns
    for i in range(steps + 1):
        t = i / steps
        a = a0 + (total * t if ccw else -total * t)
        r = r0 * (r1 / r0) ** t
        pts.append(QPointF(cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _poly(path: QPainterPath, pts: list[QPointF]):
    path.moveTo(pts[0])
    for p in pts[1:]:
        path.lineTo(p)


def rococo_corner_path() -> QPainterPath:
    """Volutes en C et en S formant un coin décoratif (traits à épaissir)."""
    path = QPainterPath()
    # volute principale enroulée dans le coin
    _poly(path, _spiral(0.30, 0.30, 0.21, 0.035, math.radians(135), 1.25, ccw=True))
    # rinceau le long du bord supérieur (S)
    path.moveTo(QPointF(0.30 - 0.21 * math.cos(math.radians(45)), 0.30 - 0.21 * math.sin(math.radians(45))))
    path.cubicTo(QPointF(0.35, 0.02), QPointF(0.62, 0.02), QPointF(0.72, 0.10))
    path.cubicTo(QPointF(0.80, 0.16), QPointF(0.92, 0.12), QPointF(0.96, 0.05))
    _poly(path, _spiral(0.86, 0.13, 0.065, 0.02, math.radians(-20), 0.9, ccw=False, steps=18))
    # rinceau le long du bord gauche (S)
    path.moveTo(QPointF(0.30 - 0.21 * math.cos(math.radians(45)), 0.30 - 0.21 * math.sin(math.radians(45))))
    path.cubicTo(QPointF(0.02, 0.35), QPointF(0.02, 0.62), QPointF(0.10, 0.72))
    path.cubicTo(QPointF(0.16, 0.80), QPointF(0.12, 0.92), QPointF(0.05, 0.96))
    _poly(path, _spiral(0.13, 0.86, 0.065, 0.02, math.radians(110), 0.9, ccw=True, steps=18))
    # petite contre-volute intérieure
    path.moveTo(QPointF(0.47, 0.30))
    path.cubicTo(QPointF(0.55, 0.36), QPointF(0.52, 0.48), QPointF(0.44, 0.47))
    path.moveTo(QPointF(0.30, 0.47))
    path.cubicTo(QPointF(0.36, 0.55), QPointF(0.48, 0.52), QPointF(0.47, 0.44))
    return path


def rococo_corner_fill() -> QPainterPath:
    """Feuilles d'acanthe et perles pleines complétant l'ornement."""
    path = QPainterPath()

    def leaf(x0, y0, x1, y1, w):
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * w, dx / ln * w
        path.moveTo(QPointF(x0, y0))
        path.quadTo(QPointF((x0 + x1) / 2 + nx, (y0 + y1) / 2 + ny), QPointF(x1, y1))
        path.quadTo(QPointF((x0 + x1) / 2 - nx * 0.4, (y0 + y1) / 2 - ny * 0.4), QPointF(x0, y0))
        path.closeSubpath()

    leaf(0.50, 0.08, 0.64, 0.17, 0.06)
    leaf(0.08, 0.50, 0.17, 0.64, -0.06)
    leaf(0.58, 0.05, 0.47, 0.13, 0.04)
    leaf(0.05, 0.58, 0.13, 0.47, -0.04)
    for (x, y, r) in ((0.30, 0.30, 0.035), (0.60, 0.22, 0.022), (0.22, 0.60, 0.022),
                      (0.98, 0.03, 0.018), (0.03, 0.98, 0.018)):
        path.addEllipse(QPointF(x, y), r, r)
    return path


_ORN: dict[str, QPainterPath] = {}


def ornament_paths() -> tuple[QPainterPath, QPainterPath]:
    if not _ORN:
        _ORN["stroke"] = rococo_corner_path()
        _ORN["fill"] = rococo_corner_fill()
    return _ORN["stroke"], _ORN["fill"]


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------
def make_themes() -> dict[str, Theme]:
    black = QColor(0, 0, 0)
    default = Theme(
        key="default", label="Classique (fond blanc)", font_family="DejaVu Sans",
        background=QColor(255, 255, 255),
        card_fill=QColor(255, 255, 255), card_border=black,
        card_border_width=0.8, root_border_width=2.0, card_radius=3.0,
        text_color=black, name_color=black,
        line_color=black, line_width=0.8,
        box_fill=QColor(255, 255, 255), box_border=black, box_text=black, box_radius=2.0,
    )
    linen = Theme(
        key="linen", label="Vieux lin", font_family="DejaVu Serif",
        background=QColor(214, 184, 136),
        card_fill=QColor(248, 241, 222), card_border=QColor(92, 66, 38),
        card_border_width=0.7, root_border_width=1.6, card_radius=7.0,
        text_color=QColor(58, 40, 22), name_color=QColor(40, 26, 12),
        line_color=QColor(96, 78, 56), line_width=0.9,
        box_fill=QColor(201, 176, 128, 235), box_border=QColor(120, 92, 56),
        box_text=QColor(45, 30, 14), box_radius=1.5,
        frame="rococo", ornament_color=QColor(64, 44, 24),
        background_texture="linen", card_texture="paper", shadow=True,
    )
    return {t.key: t for t in (default, linen)}


THEMES = make_themes()
