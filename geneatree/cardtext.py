"""Contenu textuel des fiches et des cartouches de mariage.

Toutes les mesures sont exprimées en « unités d'arbre » (1 unité = 1 point
typographique à l'échelle 100 %). Les polices sont créées en taille pixel
multipliée par TEXT_SCALE puis dessinées avec une mise à l'échelle inverse :
les métriques sont ainsi indépendantes du périphérique (écran, PDF, PNG),
ce qui garantit que la prévisualisation est identique à l'export.
"""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QFont, QFontMetricsF

from .model import Database, Event, Family, Person

TEXT_SCALE = 16.0

# Géométrie des fiches (indépendante du thème)
CARD_W = 150.0
CARD_PAD_X = 9.0
CARD_PAD_Y = 7.0
PHOTO_W = 38.0
PHOTO_H = 48.0
PHOTO_GAP = 5.0
CARD_MIN_H = 34.0
NAME_GAP = 2.5

BOX_W = 108.0
BOX_PAD_X = 6.0
BOX_PAD_Y = 3.5
BOX_MIN_H = 15.0

STYLE_SIZES = {
    "name": 8.6,
    "detail": 6.9,
    "box": 6.6,
}


@dataclass
class TextOptions:
    place_mode: str = "city"      # "full", "city", "city_dept"
    show_photos: bool = True
    date_short: bool = False
    show_baptism_burial: bool = True


class FontSet:
    """Polices d'un thème, en taille pixel agrandie (voir TEXT_SCALE)."""

    def __init__(self, family: str, name_bold: bool = True, italic_places: bool = False):
        self.family = family
        self.fonts: dict[str, QFont] = {}
        self.metrics: dict[str, QFontMetricsF] = {}
        for style, size in STYLE_SIZES.items():
            f = QFont(family)
            f.setPixelSize(max(1, round(size * TEXT_SCALE)))
            f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
            f.setKerning(True)
            if style == "name" and name_bold:
                f.setWeight(QFont.Weight.Bold)
            self.fonts[style] = f
            self.metrics[style] = QFontMetricsF(f)

    def width(self, style: str, text: str) -> float:
        return self.metrics[style].horizontalAdvance(text) / TEXT_SCALE

    def line_height(self, style: str) -> float:
        return self.metrics[style].height() / TEXT_SCALE

    def ascent(self, style: str) -> float:
        return self.metrics[style].ascent() / TEXT_SCALE

    def elide(self, style: str, text: str, width: float) -> str:
        if self.width(style, text) <= width:
            return text
        ell = "…"
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.width(style, text[:mid].rstrip() + ell) <= width:
                lo = mid
            else:
                hi = mid - 1
        return text[:lo].rstrip() + ell

    def wrap(self, style: str, text: str, width: float, max_lines: int) -> list[str]:
        words = text.split()
        if not words:
            return []
        lines: list[str] = []
        cur = ""
        i = 0
        while i < len(words):
            w = words[i]
            cand = (cur + " " + w) if cur else w
            if self.width(style, cand) <= width:
                cur = cand
                i += 1
                continue
            if not cur:
                # mot trop long : coupure aux traits d'union si possible
                if "-" in w[1:]:
                    k = w.rfind("-", 0, len(w) - 1)
                    while k > 0 and self.width(style, w[: k + 1]) > width:
                        k = w.rfind("-", 0, k)
                    if k > 0:
                        lines.append(w[: k + 1])
                        words[i] = w[k + 1:]
                        continue
                lines.append(self.elide(style, w, width))
                i += 1
            else:
                lines.append(cur)
                cur = ""
            if len(lines) >= max_lines:
                break
        if cur and len(lines) < max_lines:
            lines.append(cur)
        rest = words[i:] if i < len(words) else []
        if len(lines) >= max_lines and (rest or cur and lines[-1] != cur):
            tail = lines[-1] + (" " + " ".join(rest) if rest else "")
            lines[-1] = self.elide(style, tail, width)
        return lines[:max_lines]


def format_place(place: str, mode: str) -> str:
    parts = [p.strip() for p in place.split(",")]
    parts = [p for p in parts if p]
    if not parts:
        return ""
    if mode == "full":
        return ", ".join(parts)
    city = parts[0]
    if mode == "city_dept":
        for p in parts[1:]:
            if not any(ch.isdigit() for ch in p) and p != city:
                return f"{city} ({p})"
    return city


def event_text(symbol: str, ev: Event | None, opts: TextOptions) -> str:
    if ev is None:
        return ""
    date = ev.date.format(opts.date_short) if ev.date else ""
    place = format_place(ev.place, opts.place_mode) if ev.place else ""
    if not date and not place:
        return ""
    if date and place:
        return f"{symbol} {date} à {place}"
    if date:
        return f"{symbol} {date}"
    return f"{symbol} {place}"


@dataclass
class CardContent:
    name_lines: list[str]
    detail_lines: list[str]
    has_photo: bool
    height: float


def text_area(has_photo: bool) -> tuple[float, float]:
    """(x, largeur) de la zone de texte dans une fiche."""
    if has_photo:
        x = CARD_PAD_X + PHOTO_W + PHOTO_GAP
        return x, CARD_W - x - CARD_PAD_X + 2.0
    return CARD_PAD_X, CARD_W - 2 * CARD_PAD_X


def duplicate_note(p: Person) -> str:
    return {"M": "(déjà représenté)", "F": "(déjà représentée)"}.get(p.sex, "(déjà représenté·e)")


def card_content(p: Person, fs: FontSet, opts: TextOptions,
                 duplicate: bool = False) -> CardContent:
    has_photo = bool(opts.show_photos and p.photo)
    _, width = text_area(has_photo)
    given = p.given.strip()
    surname = p.surname.strip().upper()
    full = " ".join(x for x in (given, surname) if x) or "?"
    if fs.width("name", full) <= width:
        name_lines = [full]
    else:
        name_lines = fs.wrap("name", given, width, 2) if given else []
        if surname:
            name_lines += fs.wrap("name", surname, width, 2)
    details: list[str] = []
    birth = event_text("°", p.birth, opts)
    if not birth and opts.show_baptism_burial:
        birth = event_text("bapt.", p.baptism, opts)
    death = event_text("†", p.death, opts)
    if not death and opts.show_baptism_burial:
        death = event_text("inh.", p.burial, opts)
    for txt in (birth, death):
        if txt:
            details += fs.wrap("detail", txt, width, 3)
    if duplicate:
        details.append(duplicate_note(p))
    h = CARD_PAD_Y * 2 + len(name_lines) * fs.line_height("name")
    if details:
        h += NAME_GAP + len(details) * fs.line_height("detail")
    if has_photo:
        h = max(h, PHOTO_H + 2 * CARD_PAD_Y)
    h = max(h, CARD_MIN_H)
    return CardContent(name_lines, details, has_photo, h)


def box_lines(fam: Family, fs: FontSet, opts: TextOptions) -> list[str]:
    ev = fam.marriage
    if ev is None or ev.is_empty:
        return []
    width = BOX_W - 2 * BOX_PAD_X
    lines: list[str] = []
    date = ev.date.format(True) if ev.date else ""
    place = format_place(ev.place, opts.place_mode) if ev.place else ""
    first = "× " + date if date else "×"
    if place and fs.width("box", f"{first} à {place}") <= width:
        return [f"{first} à {place}"]
    lines.append(fs.elide("box", first, width))
    if place:
        lines += fs.wrap("box", place, width, 2)
    return lines


def box_height(n_lines: int, fs: FontSet) -> float:
    return max(BOX_MIN_H, 2 * BOX_PAD_Y + n_lines * fs.line_height("box"))


def person_label(db: Database, pid: str) -> str:
    p = db.persons.get(pid)
    return p.full_name() if p else "?"
