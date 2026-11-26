"""Modèle de données généalogiques (individus, familles, base)."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field

from .dates import GDate


@dataclass
class Event:
    date: GDate | None = None
    place: str = ""

    @property
    def is_empty(self) -> bool:
        return (self.date is None or (not self.date.is_known and not self.date.phrase)) \
            and not self.place


@dataclass
class Person:
    id: str
    given: str = ""
    surname: str = ""
    sex: str = "U"               # M, F ou U
    birth: Event | None = None
    baptism: Event | None = None
    death: Event | None = None
    burial: Event | None = None
    photos: list[str] = field(default_factory=list)   # chemins résolus
    photo_refs: list[str] = field(default_factory=list)  # références brutes
    famc: list[str] = field(default_factory=list)
    fams: list[str] = field(default_factory=list)

    @property
    def photo(self) -> str | None:
        return self.photos[0] if self.photos else None

    def full_name(self) -> str:
        return " ".join(p for p in (self.given, self.surname.upper()) if p) or "?"

    def list_label(self) -> str:
        """Libellé pour les listes : « NOM Prénom (1850–1920) »."""
        name = " ".join(p for p in (self.surname.upper(), self.given) if p) or "(sans nom)"
        by = self.birth_year()
        dy = self.death_year()
        if by or dy:
            name += f" ({by or '?'}–{dy or ''})"
        return name

    def _year(self, *events: Event | None) -> int | None:
        for ev in events:
            if ev and ev.date and ev.date.is_known:
                return ev.date.year()
        return None

    def birth_year(self) -> int | None:
        return self._year(self.birth, self.baptism)

    def death_year(self) -> int | None:
        return self._year(self.death, self.burial)

    def birth_sort_date(self):
        for ev in (self.birth, self.baptism):
            if ev and ev.date and ev.date.is_known:
                return ev.date.sort_key()
        return None

    def alpha_key(self) -> str:
        return _fold(f"{self.given} {self.surname}")

    def sort_key(self):
        """Tri chronologique ; à défaut de date, ordre alphabétique."""
        d = self.birth_sort_date()
        if d is None:
            return (1, (0, 0, 0), self.alpha_key())
        return (0, d, self.alpha_key())


@dataclass
class Family:
    id: str
    husband: str | None = None
    wife: str | None = None
    children: list[str] = field(default_factory=list)
    marriage: Event | None = None
    divorced: bool = False

    def spouses(self) -> list[str]:
        return [p for p in (self.husband, self.wife) if p]

    def other(self, pid: str) -> str | None:
        if self.husband == pid:
            return self.wife
        if self.wife == pid:
            return self.husband
        return None

    def has_marriage_info(self) -> bool:
        return self.marriage is not None and not self.marriage.is_empty


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


@dataclass
class Database:
    persons: dict[str, Person] = field(default_factory=dict)
    families: dict[str, Family] = field(default_factory=dict)
    source_path: str = ""
    media_dirs: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    software: str = ""

    # -- relations -----------------------------------------------------
    def parent_family(self, pid: str) -> Family | None:
        p = self.persons.get(pid)
        if not p:
            return None
        for fid in p.famc:
            fam = self.families.get(fid)
            if fam:
                return fam
        return None

    def parents(self, pid: str) -> tuple[str | None, str | None]:
        fam = self.parent_family(pid)
        if not fam:
            return None, None
        h = fam.husband if fam.husband in self.persons else None
        w = fam.wife if fam.wife in self.persons else None
        return h, w

    def unions(self, pid: str) -> list[Family]:
        """Unions d'une personne, triées par date de mariage (ou de 1re naissance)."""
        p = self.persons.get(pid)
        if not p:
            return []
        fams = [self.families[f] for f in p.fams if f in self.families]
        seen = set()
        uniq = []
        for f in fams:
            if f.id not in seen:
                seen.add(f.id)
                uniq.append(f)

        def key(f: Family):
            if f.marriage and f.marriage.date and f.marriage.date.is_known:
                return (0, f.marriage.date.sort_key())
            kids = [self.persons[c].birth_sort_date() for c in f.children if c in self.persons]
            kids = [k for k in kids if k]
            if kids:
                return (0, min(kids))
            return (1, (0, 0, 0))

        return sorted(uniq, key=key)

    def children(self, fam: Family) -> list[str]:
        kids = [c for c in dict.fromkeys(fam.children) if c in self.persons]
        return sorted(kids, key=lambda c: self.persons[c].sort_key())

    def full_siblings(self, pid: str) -> list[str]:
        """Fratrie : individus ayant exactement les deux mêmes parents connus."""
        fam = self.parent_family(pid)
        if not fam or not fam.husband or not fam.wife:
            return [pid]
        h, w = fam.husband, fam.wife
        out = []
        for c in self.children(fam):
            if self.parents(c) == (h, w):
                out.append(c)
        if pid not in out:
            out.append(pid)
        return sorted(out, key=lambda c: self.persons[c].sort_key())

    def stats(self) -> str:
        n_photos = sum(1 for p in self.persons.values() if p.photos)
        return (f"{len(self.persons)} individus, {len(self.families)} familles, "
                f"{n_photos} photos trouvées")


def fold(text: str) -> str:
    return _fold(text)
