"""Sélection des personnes à afficher selon les paramètres de génération.

Produit une structure arborescente indépendante de toute géométrie :

* ``Lineage`` : un couple de parents (chacun décrit par son propre
  ``Lineage``) et la fratrie qui descend de leur union ;
* ``DescNode`` : une personne représentée « en fourche » avec ses unions
  (conjoint affiché sous elle, enfants sous le conjoint) ;
* ``DirectMember`` : un ascendant direct, avec ses unions secondaires.

Conventions de générations : 0 = racine, positif = ascendants,
négatif = descendants.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .model import Database, Family


@dataclass
class Params:
    root_ids: list[str]
    ascending: int = 3
    descending: int = 2
    parallel: int = 0
    secondary_unions: bool = True     # conjoints secondaires des ascendants

    def expanded(self, gen: int) -> bool:
        """Un ascendant de génération ``gen`` est-il un ancêtre commun dont
        tous les descendants doivent être affichés ?"""
        if self.parallel < 1 or gen < 1:
            return False
        return gen <= min(self.parallel + 1, self.ascending)


@dataclass
class UnionNode:
    family: Family | None
    spouse: str | None
    children: list["DescNode"] = field(default_factory=list)


@dataclass
class DescNode:
    pid: str
    gen: int
    unions: list[UnionNode] = field(default_factory=list)
    role: str = "other"            # "root" ou "other"
    duplicate: bool = False        # déjà représenté ailleurs (implexe) : non redéveloppé


@dataclass
class DirectMember:
    pid: str
    gen: int
    side: str                       # "L" (conjoint de gauche) ou "R"
    secondary: list[UnionNode] = field(default_factory=list)
    duplicate: bool = False


@dataclass
class Sibship:
    members: list  # DescNode | DirectMember


@dataclass
class Lineage:
    gen: int                        # génération de la fratrie
    family: Family | None           # famille des parents
    father: "Lineage | None"
    mother: "Lineage | None"
    sibship: Sibship
    direct: str | None = None       # personne de la lignée directe (None pour la racine)


@dataclass
class Selection:
    root: Lineage
    root_ids: list[str]
    persons: set[str]
    min_gen: int
    max_gen: int


class _Builder:
    def __init__(self, db: Database, params: Params):
        self.db = db
        self.p = params
        self.min_gen = -max(0, params.descending)
        self.persons: set[str] = set()
        # personnes déjà développées (descendance ou ascendance) : en cas
        # d'implexe, les occurrences suivantes ne sont pas redéveloppées.
        self.expanded: set[str] = set()
        self.max_gen = 0
        self.min_seen = 0

    def _touch(self, pid: str | None, gen: int):
        if pid:
            self.persons.add(pid)
            self.max_gen = max(self.max_gen, gen)
            self.min_seen = min(self.min_seen, gen)

    # -- descendants en fourche -------------------------------------------
    def desc_node(self, pid: str, gen: int, path: frozenset, role: str = "other") -> DescNode:
        self._touch(pid, gen)
        node = DescNode(pid, gen, role=role)
        if pid in self.expanded:
            node.duplicate = True
            return node
        self.expanded.add(pid)
        path = path | {pid}
        for fam in self.db.unions(pid):
            node_union = self.union(pid, fam, gen, path, with_children=True)
            if node_union:
                node.unions.append(node_union)
        return node

    def union(self, pid: str, fam: Family, gen: int, path: frozenset,
              with_children: bool) -> UnionNode | None:
        spouse = fam.other(pid)
        if spouse not in self.db.persons or spouse in path:
            spouse = None
        kids: list[DescNode] = []
        if with_children and gen - 1 >= self.min_gen:
            for c in self.db.children(fam):
                if c in path or c == spouse:
                    continue
                kids.append(self.desc_node(c, gen - 1, path))
        if spouse is None and not kids:
            return None
        self._touch(spouse, gen)
        return UnionNode(fam, spouse, kids)

    # -- ascendants -------------------------------------------------------
    def ancestor(self, pid: str, gen: int, side: str, principal: Family,
                 path: frozenset) -> Lineage:
        """Lignée d'un ascendant direct ``pid`` (génération ``gen`` ≥ 1)."""
        self._touch(pid, gen)
        path = path | {pid}
        member = DirectMember(pid, gen, side)
        if pid in self.expanded:
            member.duplicate = True
            return Lineage(gen, None, None, None, Sibship([member]), pid)
        self.expanded.add(pid)
        if self.p.secondary_unions:
            for fam in self.db.unions(pid):
                if fam.id == principal.id:
                    continue
                u = self.union(pid, fam, gen, path, with_children=self.p.expanded(gen))
                if u:
                    member.secondary.append(u)
        return self._lineage_above(pid, gen, member, side, path)

    def _lineage_above(self, pid: str, gen: int, member, side: str,
                       path: frozenset) -> Lineage:
        pf = self.db.parent_family(pid)
        if pf is None or gen + 1 > self.p.ascending:
            return Lineage(gen, None, None, None, Sibship([member]), pid)
        father = pf.husband if pf.husband in self.db.persons and pf.husband not in path else None
        mother = pf.wife if pf.wife in self.db.persons and pf.wife not in path else None
        if father is None and mother is None:
            return Lineage(gen, None, None, None, Sibship([member]), pid)
        sibs = []
        if self.p.expanded(gen + 1):
            for c in self.db.children(pf):
                if c != pid and c not in path:
                    sibs.append(self.desc_node(c, gen, path))
        members = sibs + [member] if side == "L" else [member] + sibs
        fl = self.ancestor(father, gen + 1, "L", pf, path) if father else None
        ml = self.ancestor(mother, gen + 1, "R", pf, path) if mother else None
        return Lineage(gen, pf, fl, ml, Sibship(members), pid)

    # -- racine -----------------------------------------------------------
    def root(self) -> Lineage:
        roots = [r for r in self.p.root_ids if r in self.db.persons]
        if not roots:
            raise ValueError("Aucune racine valide.")
        first = roots[0]
        pf = self.db.parent_family(first)
        members_ids = list(roots)
        father = mother = None
        if pf is not None and self.p.ascending >= 1:
            father = pf.husband if pf.husband in self.db.persons else None
            mother = pf.wife if pf.wife in self.db.persons else None
            if self.p.expanded(1):
                for c in self.db.children(pf):
                    if c not in members_ids:
                        members_ids.append(c)
        members_ids = sorted(dict.fromkeys(members_ids),
                             key=lambda c: self.db.persons[c].sort_key())
        root_set = set(roots)
        members = [self.desc_node(c, 0, frozenset(), "root" if c in root_set else "other")
                   for c in members_ids]
        path = frozenset(members_ids)
        if father is None and mother is None:
            return Lineage(0, None, None, None, Sibship(members), None)
        fl = self.ancestor(father, 1, "L", pf, path) if father else None
        ml = self.ancestor(mother, 1, "R", pf, path) if mother else None
        return Lineage(0, pf, fl, ml, Sibship(members), None)


def build_selection(db: Database, params: Params) -> Selection:
    b = _Builder(db, params)
    root = b.root()
    return Selection(root, list(params.root_ids), b.persons, b.min_seen, b.max_gen)
