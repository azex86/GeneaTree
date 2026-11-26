"""Analyse et mise en forme (en français) des dates GEDCOM.

Gère les qualificatifs (ABT, BEF, AFT, CAL, EST, BET…AND, FROM…TO),
les calendriers grégorien, julien et républicain, ainsi que les dates
partielles (année seule, mois + année).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

MONTHS_GREG = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}
# Variantes françaises parfois rencontrées dans des fichiers non conformes.
MONTHS_GREG_FR = {
    "JANV": 1, "FEV": 2, "FÉV": 2, "MARS": 3, "AVR": 4, "MAI": 5, "JUIN": 6,
    "JUIL": 7, "AOUT": 8, "AOÛT": 8, "SEPT": 9, "NOVE": 11, "DECE": 12,
}
MONTH_NAMES_FR = [
    "", "janvier", "février", "mars", "avril", "mai", "juin", "juillet",
    "août", "septembre", "octobre", "novembre", "décembre",
]
SHORT_MONTHS_FR = [
    "", "janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.",
    "août", "sept.", "oct.", "nov.", "déc.",
]
MONTHS_FRENCH_R = {
    "VEND": 1, "BRUM": 2, "FRIM": 3, "NIVO": 4, "PLUV": 5, "VENT": 6,
    "GERM": 7, "FLOR": 8, "PRAI": 9, "MESS": 10, "THER": 11, "FRUC": 12,
    "COMP": 13,
}
MONTH_NAMES_FRENCH_R = [
    "", "vendémiaire", "brumaire", "frimaire", "nivôse", "pluviôse", "ventôse",
    "germinal", "floréal", "prairial", "messidor", "thermidor", "fructidor",
    "jour complémentaire",
]

QUALIFIERS = {
    "ABT": "vers", "CAL": "vers", "EST": "vers",
    "BEF": "avant", "AFT": "après",
    "INT": "",
}


def _roman(n: int) -> str:
    vals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"),
            (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"),
            (5, "V"), (4, "IV"), (1, "I")]
    out = []
    for v, s in vals:
        while n >= v:
            out.append(s)
            n -= v
    return "".join(out)


def _julian_day(y: int, m: int, d: int) -> int:
    a = (14 - m) // 12
    yy = y + 4800 - a
    mm = m + 12 * a - 3
    return d + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - yy // 100 + yy // 400 - 32045


def _gregorian_from_jd(jd: int) -> tuple[int, int, int]:
    a = jd + 32044
    b = (4 * a + 3) // 146097
    c = a - 146097 * b // 4
    d = (4 * c + 3) // 1461
    e = c - 1461 * d // 4
    m = (5 * e + 2) // 153
    day = e - (153 * m + 2) // 5 + 1
    month = m + 3 - 12 * (m // 10)
    year = 100 * b + d - 4800 + m // 10
    return year, month, day


# Premier jour (1er vendémiaire) de chaque année républicaine, en grégorien.
_FR_YEAR_START = {
    1: (1792, 9, 22), 2: (1793, 9, 22), 3: (1794, 9, 22), 4: (1795, 9, 23),
    5: (1796, 9, 22), 6: (1797, 9, 22), 7: (1798, 9, 22), 8: (1799, 9, 23),
    9: (1800, 9, 23), 10: (1801, 9, 23), 11: (1802, 9, 23), 12: (1803, 9, 24),
    13: (1804, 9, 23), 14: (1805, 9, 23),
}


def french_republican_to_gregorian(year: int, month: int | None, day: int | None):
    start = _FR_YEAR_START.get(year)
    if start is None:
        start = (1791 + year, 9, 22)
    jd = _julian_day(*start)
    jd += ((month or 1) - 1) * 30 + ((day or 1) - 1)
    return _gregorian_from_jd(jd)


@dataclass
class SimpleDate:
    calendar: str = "G"      # G, J (julien), F (républicain)
    year: int | None = None
    month: int | None = None
    day: int | None = None
    bc: bool = False

    def sort_tuple(self) -> tuple[int, int, int]:
        if self.year is None:
            return (0, 0, 0)
        if self.calendar == "F":
            y, m, d = french_republican_to_gregorian(self.year, self.month, self.day)
            if self.month is None:
                return (y, 0, 0)
            return (y, m, d if self.day else 0)
        y = -self.year if self.bc else self.year
        return (y, self.month or 0, self.day or 0)

    def format(self, short: bool = False) -> str:
        if self.year is None:
            return ""
        if self.calendar == "F":
            parts = []
            if self.day:
                parts.append("1er" if self.day == 1 else str(self.day))
            if self.month:
                parts.append(MONTH_NAMES_FRENCH_R[self.month])
            parts.append("an " + _roman(self.year))
            return " ".join(parts)
        parts = []
        if self.day:
            parts.append("1er" if self.day == 1 else str(self.day))
        if self.month:
            name = MONTH_NAMES_FR[self.month]
            if short:
                name = SHORT_MONTHS_FR[self.month]
            parts.append(name)
        parts.append(str(self.year) + (" av. J.-C." if self.bc else ""))
        txt = " ".join(parts)
        if self.calendar == "J":
            txt += " (julien)"
        return txt


@dataclass
class GDate:
    raw: str
    qualifier: str = ""          # ABT, BEF, AFT, BET, FROM, ...
    date1: SimpleDate | None = None
    date2: SimpleDate | None = None
    phrase: str = ""

    @property
    def is_known(self) -> bool:
        return self.date1 is not None and self.date1.year is not None

    def sort_key(self) -> tuple[int, int, int] | None:
        if not self.is_known:
            return None
        return self.date1.sort_tuple()

    def year(self) -> int | None:
        if not self.is_known:
            return None
        return self.date1.sort_tuple()[0]

    def format(self, short: bool = False) -> str:
        if not self.is_known:
            return self.phrase
        d1 = self.date1.format(short)
        q = self.qualifier
        if q in ("BET", "FROM") and self.date2 is not None:
            d2 = self.date2.format(short)
            return f"entre {d1} et {d2}" if q == "BET" else f"de {d1} à {d2}"
        if q == "FROM":
            return f"depuis {d1}"
        if q == "TO":
            return f"jusqu'à {d1}"
        prefix = QUALIFIERS.get(q, "")
        return f"{prefix} {d1}".strip()

    def __str__(self) -> str:
        return self.format()


_CAL_RE = re.compile(r"@#D(GREGORIAN|JULIAN|FRENCH R|HEBREW|ROMAN|UNKNOWN)@\s*", re.I)


def _parse_simple(text: str) -> SimpleDate | None:
    text = text.strip()
    if not text:
        return None
    cal = "G"
    m = _CAL_RE.match(text)
    if m:
        c = m.group(1).upper()
        cal = {"JULIAN": "J", "FRENCH R": "F"}.get(c, "G")
        text = text[m.end():]
    bc = False
    up = text.upper()
    for suffix in ("B.C.", "BC", "(B.C.)"):
        if up.endswith(suffix):
            bc = True
            up = up[: -len(suffix)].strip()
            break
    # Formats numériques non standard : 12/03/1900 ou 1900-03-12
    m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{3,4})", up)
    if m:
        return SimpleDate("G", int(m.group(3)), int(m.group(2)) or None, int(m.group(1)) or None)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", up)
    if m:
        return SimpleDate("G", int(m.group(1)), int(m.group(2)) or None, int(m.group(3)) or None)
    tokens = up.replace(",", " ").split()
    day = month = year = None
    months = MONTHS_FRENCH_R if cal == "F" else MONTHS_GREG
    for tok in tokens:
        if tok in months:
            month = months[tok]
        elif cal != "F" and tok in MONTHS_GREG_FR:
            month = MONTHS_GREG_FR[tok]
        elif re.fullmatch(r"\d{1,4}(/\d{1,2})?", tok):
            val = int(tok.split("/")[0])
            if month is None and day is None and year is None and val <= 31 and len(tokens) > 1 \
                    and tokens.index(tok) < len(tokens) - 1:
                day = val
            else:
                year = val
        elif cal == "G" and tok.startswith("AN") and tok[2:].isdigit():
            year = int(tok[2:])
    if year is None:
        return None
    return SimpleDate(cal, year, month, day, bc)


def parse_date(text: str | None) -> GDate | None:
    if not text:
        return None
    raw = text.strip()
    if not raw:
        return None
    up = raw.upper()
    phrase = ""
    m = re.search(r"\((.*)\)\s*$", raw)
    if m and not up.startswith("("):
        phrase = m.group(1)
        up = up[: m.start()].strip()
    elif up.startswith("("):
        return GDate(raw, phrase=raw.strip("() "))
    q = ""
    d1 = d2 = None
    m = re.match(r"^(BET|BETWEEN)\s+(.*?)\s+AND\s+(.*)$", up)
    if m:
        q = "BET"
        d1, d2 = _parse_simple(m.group(2)), _parse_simple(m.group(3))
    else:
        m = re.match(r"^FROM\s+(.*?)(?:\s+TO\s+(.*))?$", up)
        if m:
            q = "FROM"
            d1 = _parse_simple(m.group(1))
            d2 = _parse_simple(m.group(2)) if m.group(2) else None
        else:
            m = re.match(r"^(ABT|ABOUT|CAL|EST|BEF|BEFORE|AFT|AFTER|INT|TO|CIRCA|CA|VERS|AVANT|APRES|APRÈS)\.?\s+(.*)$", up)
            if m:
                q = {"ABOUT": "ABT", "CIRCA": "ABT", "CA": "ABT", "VERS": "ABT",
                     "BEFORE": "BEF", "AVANT": "BEF", "AFTER": "AFT",
                     "APRES": "AFT", "APRÈS": "AFT"}.get(m.group(1), m.group(1))
                d1 = _parse_simple(m.group(2))
            else:
                d1 = _parse_simple(up)
    if d1 is None:
        return GDate(raw, phrase=phrase or raw)
    return GDate(raw, q, d1, d2, phrase)
