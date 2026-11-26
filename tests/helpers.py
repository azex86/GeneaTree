"""Outils communs aux tests (application Qt hors écran, vérifications géométriques)."""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from PySide6.QtGui import QGuiApplication  # noqa: E402

APP = QGuiApplication.instance() or QGuiApplication([])
SAMPLE = os.path.join(ROOT, "samples", "famille_exemple.ged")

EPS = 0.5


def card_overlaps(scene):
    """Paires de fiches qui se chevauchent (balayage trié)."""
    cards = sorted(scene.cards, key=lambda c: c.x)
    bad = []
    active = []
    for c in cards:
        active = [a for a in active if a.x + a.w > c.x + EPS]
        for a in active:
            if a.y < c.y + c.h - EPS and c.y < a.y + a.h - EPS:
                bad.append((a, c))
        active.append(c)
    return bad


def lines_through_cards(scene):
    """Connecteurs qui traversent l'intérieur d'une fiche."""
    bad = []
    cards = sorted(scene.cards, key=lambda c: c.x)
    xs = [c.x for c in cards]
    import bisect
    maxw = max((c.w for c in cards), default=0)
    for ln in scene.lines:
        x0, x1 = min(ln.x1, ln.x2), max(ln.x1, ln.x2)
        lo = bisect.bisect_left(xs, x0 - maxw)
        hi = bisect.bisect_right(xs, x1)
        for c in cards[lo:hi]:
            cx0, cy0, cx1, cy1 = c.x + EPS, c.y + EPS, c.x + c.w - EPS, c.y + c.h - EPS
            if ln.x1 == ln.x2:   # vertical
                if cx0 < ln.x1 < cx1 and ln.y1 < cy1 and ln.y2 > cy0:
                    bad.append((ln, c))
            else:                # horizontal
                if cy0 < ln.y1 < cy1 and x0 < cx1 and x1 > cx0:
                    bad.append((ln, c))
    return bad


def box_overlaps(scene):
    """Cartouches de couple qui chevauchent une fiche ou un autre cartouche."""
    bad = []
    boxes = [b for b in scene.boxes if b.kind == "couple"]
    for b in boxes:
        for c in scene.cards:
            if b.x < c.x + c.w - EPS and c.x < b.x + b.w - EPS and b.y < c.y + c.h - EPS and c.y < b.y + b.h - EPS:
                bad.append((b, c))
    for i, a in enumerate(scene.boxes):
        for b in scene.boxes[i + 1:]:
            if a.x < b.x + b.w - EPS and b.x < a.x + a.w - EPS and a.y < b.y + b.h - EPS and b.y < a.y + a.h - EPS:
                bad.append((a, b))
    return bad
