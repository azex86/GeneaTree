"""Algorithme de disposition graphique.

Principe : chaque sous-structure (fiche, union, fratrie, lignée…) est
calculée comme un « bloc » dans son propre repère horizontal. Un bloc
mémorise, pour chaque bande verticale, l'étendue horizontale occupée
(contours gauche et droit, fiches ET connecteurs). Deux blocs sont
juxtaposés en les rapprochant au maximum sans que leurs contours se
chevauchent (principe de Reingold-Tilford généralisé). On obtient ainsi un
espacement dynamique qui dépend de la largeur réelle de chaque branche.

Chaque génération ``g`` est découpée en quatre bandes :

0. les fiches des personnes ;
1. le canal des couples (trait horizontal entre conjoints de la lignée
   directe + cartouche de mariage) et la barre de fourche vers les conjoints ;
2. les conjoints affichés « en fourche » sous leur partenaire ;
3. la barre horizontale qui dessert les enfants.

Les ordonnées réelles ne sont calculées qu'à la fin, à partir des hauteurs
effectives des fiches et cartouches de chaque génération.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .cardtext import BOX_W, CARD_W
from .model import Database, Family
from .selection import DescNode, DirectMember, Lineage, Selection, UnionNode

INF = float("inf")

GAP_SIB = 14.0        # entre frères et sœurs
GAP_UNION = 16.0      # entre deux unions d'une même personne
GAP_FAMILY = 30.0     # entre familles distinctes
BOX_MARGIN = 12.0     # marge entre un cartouche de couple et les fiches
SPOUSE_BOX_ABOVE = 0.62   # part du cartouche de mariage située au-dessus de la fiche du conjoint
STUB_INSET = 0.25     # position du départ de fourche secondaire (fraction de largeur)

# Position verticale symbolique des points d'ancrage : (sous-bande, fraction)
ANCHORS = {
    "card_top": (0, 0.0),
    "card_bottom": (0, 1.0),
    "couple": (1, 0.45),
    "ubar": (1, 0.85),
    "spouse_top": (2, 0.0),
    "spouse_card_top": (2, 0.0),
    "spouse_bottom": (2, 1.0),
    "cbar": (3, 0.5),
}


class Block:
    __slots__ = ("items", "children", "left", "right", "hooks", "meta")

    def __init__(self):
        self.items: list[tuple] = []
        self.children: list[tuple["Block", float]] = []
        self.left: dict[int, float] = {}
        self.right: dict[int, float] = {}
        self.hooks: dict[str, float] = {}
        self.meta: dict[str, str] = {}

    def span(self, band: int, x1: float, x2: float):
        if x1 > x2:
            x1, x2 = x2, x1
        lv = self.left.get(band)
        if lv is None or x1 < lv:
            self.left[band] = x1
        rv = self.right.get(band)
        if rv is None or x2 > rv:
            self.right[band] = x2

    def add_block(self, child: "Block", dx: float):
        self.children.append((child, dx))
        self.merge_contour(child, dx)

    def merge_contour(self, child: "Block", dx: float):
        left, right = self.left, self.right
        for b, v in child.left.items():
            v += dx
            cur = left.get(b)
            if cur is None or v < cur:
                left[b] = v
        for b, v in child.right.items():
            v += dx
            cur = right.get(b)
            if cur is None or v > cur:
                right[b] = v

    def extent(self) -> tuple[float, float]:
        if not self.left:
            return 0.0, 0.0
        return min(self.left.values()), max(self.right.values())


def pack_offset(a: Block, b: Block, gap: float) -> float:
    """Décalage minimal de ``b`` pour qu'il soit à droite de ``a`` sur
    toutes les bandes communes (−inf s'il n'y a aucune bande commune)."""
    best = -INF
    ar = a.right
    for band, bl in b.left.items():
        r = ar.get(band)
        if r is not None:
            v = r + gap - bl
            if v > best:
                best = v
    return best


# ---------------------------------------------------------------------------
# Résultat
# ---------------------------------------------------------------------------
@dataclass
class SceneCard:
    pid: str
    gen: int
    kind: str          # "person" ou "spouse"
    role: str          # "root", "direct", "other", "spouse"
    x: float
    y: float
    w: float
    h: float
    inset: float = 0.0     # hauteur masquée en haut par un cartouche de mariage
    duplicate: bool = False  # personne déjà représentée ailleurs dans l'arbre


@dataclass
class SceneBox:
    fid: str
    gen: int
    kind: str          # "couple" ou "spouse"
    x: float
    y: float
    w: float
    h: float


@dataclass
class SceneLine:
    x1: float
    y1: float
    x2: float
    y2: float
    kind: str = "line"          # "line" ou "couple"
    hops: list[float] = field(default_factory=list)


@dataclass
class Scene:
    cards: list[SceneCard]
    boxes: list[SceneBox]
    lines: list[SceneLine]
    bounds: tuple[float, float, float, float]   # x, y, w, h
    root_ids: list[str]

    @property
    def width(self) -> float:
        return self.bounds[2]

    @property
    def height(self) -> float:
        return self.bounds[3]


# ---------------------------------------------------------------------------
# Moteur
# ---------------------------------------------------------------------------
class LayoutEngine:
    def __init__(self, db: Database, selection: Selection,
                 card_height: Callable[[str, bool], float],
                 box_height: Callable[[Family], float]):
        self.db = db
        self.sel = selection
        self.top_gen = selection.max_gen
        self.card_height = card_height
        self.box_height = box_height

    # -- utilitaires -------------------------------------------------------
    def band(self, gen: int, sub: int) -> int:
        return (self.top_gen - gen) * 4 + sub

    def apos(self, gen: int, name: str) -> float:
        sub, frac = ANCHORS[name]
        return self.band(gen, sub) + frac

    def card(self, blk: Block, pid: str, gen: int, kind: str, x: float, role: str,
             box_fid: str | None = None, dup: bool = False):
        blk.items.append(("card", pid, gen, kind, x, role, box_fid, dup))
        blk.span(self.band(gen, 0 if kind == "person" else 2), x, x + CARD_W)

    def box(self, blk: Block, fam: Family, gen: int, kind: str, xc: float):
        blk.items.append(("box", fam.id, gen, kind, xc))
        if kind == "couple":
            blk.span(self.band(gen, 1), xc - BOX_W / 2, xc + BOX_W / 2)

    def vline(self, blk: Block, x: float, a: tuple[int, str], b: tuple[int, str]):
        blk.items.append(("v", x, a, b))
        p1 = self.apos(*a)
        p2 = self.apos(*b)
        if p1 > p2:
            p1, p2 = p2, p1
        band = int(p1)
        while band < p2:
            if band + 1 > p1 and band < p2:
                blk.span(band, x, x)
            band += 1

    def hline(self, blk: Block, y: tuple[int, str], x1: float, x2: float, kind: str = "line"):
        if abs(x2 - x1) < 1e-6:
            return
        blk.items.append(("h", y, min(x1, x2), max(x1, x2), kind))
        blk.span(int(self.apos(*y)), x1, x2)

    def pack_row(self, blocks: list[Block], gap: float) -> tuple[Block, list[float]]:
        row = Block()
        offs: list[float] = []
        for b in blocks:
            if not offs:
                dx = 0.0
            else:
                dx = pack_offset(row, b, gap)
                if dx == -INF:
                    dx = row.extent()[1] + gap - b.extent()[0]
            row.add_block(b, dx)
            offs.append(dx)
        return row, offs

    @staticmethod
    def _has_box(fam: Family | None) -> bool:
        return fam is not None and fam.has_marriage_info()

    # -- descendants en fourche ---------------------------------------------
    def lay_member(self, m) -> Block:
        if isinstance(m, DirectMember):
            return self.lay_direct(m)
        return self.lay_desc(m)

    def lay_children(self, kids: list[DescNode], parent_gen: int) -> Block:
        blocks = [self.lay_desc(k) for k in kids]
        row, offs = self.pack_row(blocks, GAP_SIB)
        xs = [o + b.hooks["anchor"] for b, o in zip(blocks, offs)]
        for x in xs:
            self.vline(row, x, (parent_gen, "cbar"), (parent_gen - 1, "card_top"))
        if len(xs) > 1:
            self.hline(row, (parent_gen, "cbar"), xs[0], xs[-1])
        row.hooks["anchor"] = (xs[0] + xs[-1]) / 2
        return row

    def lay_union(self, u: UnionNode, gen: int) -> Block:
        blk = Block()
        a = CARD_W / 2
        if u.children:
            kb = self.lay_children(u.children, gen)
            blk.add_block(kb, 0.0)
            a = kb.hooks["anchor"]
        if u.spouse:
            has_box = self._has_box(u.family)
            self.card(blk, u.spouse, gen, "spouse", a - CARD_W / 2, "spouse",
                      u.family.id if has_box else None)
            if has_box:
                self.box(blk, u.family, gen, "spouse", a)
            if u.children:
                self.vline(blk, a, (gen, "spouse_bottom"), (gen, "cbar"))
            blk.meta["top"] = "spouse_top" if has_box else "spouse_card_top"
        else:
            self.vline(blk, a, (gen, "spouse_top"), (gen, "cbar"))
            blk.meta["top"] = "spouse_top"
        blk.hooks["top"] = a
        return blk

    def _fork_to_unions(self, blk: Block, gen: int, sx: float, ubs: list[Block], tops: list[float]):
        if len(tops) == 1:
            if abs(tops[0] - sx) < 1e-6:
                self.vline(blk, sx, (gen, "card_bottom"), (gen, ubs[0].meta["top"]))
            else:
                self.vline(blk, sx, (gen, "card_bottom"), (gen, "ubar"))
                self.hline(blk, (gen, "ubar"), sx, tops[0])
                self.vline(blk, tops[0], (gen, "ubar"), (gen, ubs[0].meta["top"]))
            return
        self.vline(blk, sx, (gen, "card_bottom"), (gen, "ubar"))
        self.hline(blk, (gen, "ubar"), min(tops[0], sx), max(tops[-1], sx))
        for t, ub in zip(tops, ubs):
            self.vline(blk, t, (gen, "ubar"), (gen, ub.meta["top"]))

    def lay_desc(self, n: DescNode) -> Block:
        g = n.gen
        blk = Block()
        if not n.unions:
            self.card(blk, n.pid, g, "person", 0.0, n.role, dup=n.duplicate)
            blk.hooks["anchor"] = CARD_W / 2
            return blk
        ubs = [self.lay_union(u, g) for u in n.unions]
        row, offs = self.pack_row(ubs, GAP_UNION)
        tops = [o + ub.hooks["top"] for ub, o in zip(ubs, offs)]
        center = (tops[0] + tops[-1]) / 2
        blk.add_block(row, 0.0)
        self.card(blk, n.pid, g, "person", center - CARD_W / 2, n.role)
        self._fork_to_unions(blk, g, center, ubs, tops)
        blk.hooks["anchor"] = center
        return blk

    def lay_direct(self, m: DirectMember) -> Block:
        g = m.gen
        blk = Block()
        self.card(blk, m.pid, g, "person", 0.0, "direct", dup=m.duplicate)
        blk.hooks["anchor"] = CARD_W / 2
        blk.hooks["direct"] = CARD_W / 2
        if not m.secondary:
            return blk
        ubs = [self.lay_union(u, g) for u in m.secondary]
        row, offs = self.pack_row(ubs, GAP_UNION)
        tops = [o + ub.hooks["top"] for ub, o in zip(ubs, offs)]
        if m.side == "L":
            sx = CARD_W * STUB_INSET
            dx = sx - tops[-1]
        else:
            sx = CARD_W * (1 - STUB_INSET)
            dx = sx - tops[0]
        blk.add_block(row, dx)
        tops = [t + dx for t in tops]
        self._fork_to_unions(blk, g, sx, ubs, tops)
        return blk

    # -- fratries et lignées ------------------------------------------------
    def lay_sibship(self, L: Lineage) -> Block:
        g = L.gen
        gp = g + 1
        blocks = [self.lay_member(m) for m in L.sibship.members]
        row, offs = self.pack_row(blocks, GAP_SIB)
        xs = [o + b.hooks["anchor"] for b, o in zip(blocks, offs)]
        for b, o in zip(blocks, offs):
            if "direct" in b.hooks:
                row.hooks["direct"] = o + b.hooks["direct"]
        if L.father or L.mother:
            for x in xs:
                self.vline(row, x, (gp, "cbar"), (g, "card_top"))
            if len(xs) > 1:
                self.hline(row, (gp, "cbar"), xs[0], xs[-1])
            anchor = (xs[0] + xs[-1]) / 2
            self.vline(row, anchor, (gp, "couple"), (gp, "cbar"))
            if L.father and L.mother and self._has_box(L.family):
                self.box(row, L.family, gp, "couple", anchor)
            row.hooks["anchor"] = anchor
        return row

    def lay_lineage(self, L: Lineage) -> Block:
        sib = self.lay_sibship(L)
        if not L.father and not L.mother:
            return sib
        gp = L.gen + 1
        LH = self.lay_lineage(L.father) if L.father else None
        LW = self.lay_lineage(L.mother) if L.mother else None
        blk = Block()
        a = sib.hooks["anchor"]
        has_box = self._has_box(L.family) and LH is not None and LW is not None
        hb = (BOX_W / 2 + BOX_MARGIN) if has_box else BOX_MARGIN
        if LH is not None and LW is not None:
            h = LH.hooks["direct"]
            s_lo = max(pack_offset(LH, sib, GAP_FAMILY), h + hb - a)
            tmp = Block()
            tmp.merge_contour(LH, 0.0)
            tmp.merge_contour(sib, s_lo)
            w_off = pack_offset(tmp, LW, GAP_FAMILY)
            w_off = max(w_off, s_lo + a + hb - LW.hooks["direct"])
            w = w_off + LW.hooks["direct"]
            p = pack_offset(sib, LW, GAP_FAMILY)
            s_hi = w - hb - a
            if p > -INF:
                s_hi = min(s_hi, w_off - p)
            s = min(max((h + w) / 2 - a, s_lo), max(s_hi, s_lo))
            blk.add_block(LH, 0.0)
            blk.add_block(sib, s)
            blk.add_block(LW, w_off)
            self.vline(blk, h, (gp, "card_bottom"), (gp, "couple"))
            self.vline(blk, w, (gp, "card_bottom"), (gp, "couple"))
            self.hline(blk, (gp, "couple"), h, w, "couple")
        elif LH is not None:
            h = LH.hooks["direct"]
            s = h - a
            lo = pack_offset(LH, sib, GAP_FAMILY)
            if lo > -INF:
                s = max(s, lo)
            blk.add_block(LH, 0.0)
            blk.add_block(sib, s)
            self.vline(blk, h, (gp, "card_bottom"), (gp, "couple"))
            self.hline(blk, (gp, "couple"), h, s + a, "couple")
        else:
            w = LW.hooks["direct"]
            s = w - a
            p = pack_offset(sib, LW, GAP_FAMILY)
            if p > -INF:
                s = min(s, -p)
            blk.add_block(LW, 0.0)
            blk.add_block(sib, s)
            self.vline(blk, w, (gp, "card_bottom"), (gp, "couple"))
            self.hline(blk, (gp, "couple"), s + a, w, "couple")
        if "direct" in sib.hooks:
            blk.hooks["direct"] = s + sib.hooks["direct"]
        return blk

    # -- aplatissement et ordonnées ----------------------------------------
    def run(self) -> Scene:
        root_blk = self.lay_lineage(self.sel.root)
        flat: list[tuple] = []
        stack = [(root_blk, 0.0)]
        while stack:
            blk, dx = stack.pop()
            for it in blk.items:
                flat.append((it, dx))
            for child, cdx in blk.children:
                stack.append((child, dx + cdx))
        return self._to_scene(flat)

    def _to_scene(self, flat: list[tuple]) -> Scene:
        gens = range(self.top_gen, self.sel.min_gen - 1, -1)
        card_h = {g: 0.0 for g in gens}
        spouse_h = {g: 0.0 for g in gens}
        couple_box_h = {g: 0.0 for g in gens}
        spouse_box_h = {g: 0.0 for g in gens}
        uses_ubar = {g: False for g in gens}
        uses_cbar = {g: False for g in gens}
        heights: dict[tuple[str, bool], float] = {}
        fam_h: dict[str, float] = {}

        for it, _ in flat:
            kind = it[0]
            if kind == "box":
                _, fid, g, bk, _ = it
                bh = fam_h.get(fid)
                if bh is None:
                    bh = fam_h[fid] = self.box_height(self.db.families[fid])
                if bk == "couple":
                    couple_box_h[g] = max(couple_box_h[g], bh)
                else:
                    spouse_box_h[g] = max(spouse_box_h[g], bh)
            elif kind == "h":
                g, name = it[1]
                if name == "ubar":
                    uses_ubar[g] = True
                elif name == "cbar":
                    uses_cbar[g] = True
            elif kind == "v":
                for g, name in (it[2], it[3]):
                    if name == "cbar":
                        uses_cbar[g] = True
                    elif name == "ubar":
                        uses_ubar[g] = True

        def inset_of(g: int, box_fid: str | None) -> float:
            if not box_fid:
                return 0.0
            return max(0.0, fam_h[box_fid] - SPOUSE_BOX_ABOVE * spouse_box_h[g]) + 2.0

        # Occurrences multiples d'une même personne (implexe, mariage entre
        # cousins…) : une seule est l'occurrence principale, les autres sont
        # signalées « déjà représentée ».
        primary: dict[str, int] = {}
        for i, (it, _) in enumerate(flat):
            if it[0] == "card" and it[3] == "person" and not it[7]:
                primary.setdefault(it[1], i)
        for i, (it, _) in enumerate(flat):
            if it[0] == "card":
                primary.setdefault(it[1], i)
        dup_of: dict[int, bool] = {}
        for i, (it, _) in enumerate(flat):
            if it[0] == "card":
                dup_of[i] = primary[it[1]] != i

        for i, (it, _) in enumerate(flat):
            if it[0] == "card":
                _, pid, g, ck, _, _, bf, _ = it
                key = (pid, dup_of[i])
                h = heights.get(key)
                if h is None:
                    h = heights[key] = self.card_height(pid, dup_of[i])
                if ck == "person":
                    card_h[g] = max(card_h[g], h)
                else:
                    spouse_h[g] = max(spouse_h[g], h + inset_of(g, bf))

        ypos: dict[tuple[int, str], float] = {}
        y = 0.0
        for g in gens:
            ch = card_h[g] or 40.0
            ypos[(g, "card_top")] = y
            y += ch
            ypos[(g, "card_bottom")] = y
            cb = couple_box_h[g]
            if cb > 0:
                ypos[(g, "couple")] = y + cb / 2 + 8
                y = y + cb + 16
            else:
                ypos[(g, "couple")] = y + 12
                y += 12
            if uses_ubar[g]:
                ypos[(g, "ubar")] = y + 8
                y += 14
            else:
                ypos[(g, "ubar")] = y
                y += 4
            # bande des conjoints
            sh = spouse_h[g]
            sb = spouse_box_h[g]
            ypos[(g, "spouse_top")] = y
            if sh > 0:
                overlap = sb * SPOUSE_BOX_ABOVE if sb > 0 else 0.0
                ypos[(g, "spouse_card_top")] = y + overlap
                y += overlap + sh
            else:
                ypos[(g, "spouse_card_top")] = y
            ypos[(g, "spouse_bottom")] = y
            if uses_cbar[g]:
                ypos[(g, "cbar")] = y + 16
                y += 34
            else:
                ypos[(g, "cbar")] = y + 8
                y += 26

        cards: list[SceneCard] = []
        boxes: list[SceneBox] = []
        lines: list[SceneLine] = []
        for i, (it, dx) in enumerate(flat):
            kind = it[0]
            if kind == "card":
                _, pid, g, ck, x, role, bf, _ = it
                top = ypos[(g, "card_top")] if ck == "person" else ypos[(g, "spouse_card_top")]
                h = card_h[g] if ck == "person" else spouse_h[g]
                ins = inset_of(g, bf) if ck == "spouse" else 0.0
                cards.append(SceneCard(pid, g, ck, role, x + dx, top, CARD_W, h, ins, dup_of[i]))
            elif kind == "box":
                _, fid, g, bk, xc = it
                bh = fam_h[fid]
                if bk == "couple":
                    cy = ypos[(g, "couple")]
                    boxes.append(SceneBox(fid, g, bk, xc + dx - BOX_W / 2, cy - bh / 2, BOX_W, bh))
                else:
                    top = ypos[(g, "spouse_top")]
                    boxes.append(SceneBox(fid, g, bk, xc + dx - BOX_W / 2, top, BOX_W, bh))
            elif kind == "v":
                _, x, a, b = it
                y1, y2 = ypos[a], ypos[b]
                if abs(y2 - y1) > 1e-6:
                    lines.append(SceneLine(x + dx, min(y1, y2), x + dx, max(y1, y2)))
            elif kind == "h":
                _, ya, x1, x2, lk = it
                yy = ypos[ya]
                lines.append(SceneLine(x1 + dx, yy, x2 + dx, yy, lk))

        self._compute_hops(lines)
        xs = [c.x for c in cards] + [b.x for b in boxes] + [min(l.x1, l.x2) for l in lines]
        xe = [c.x + c.w for c in cards] + [b.x + b.w for b in boxes] + [max(l.x1, l.x2) for l in lines]
        ys = [c.y for c in cards] + [b.y for b in boxes] + [l.y1 for l in lines]
        ye = [c.y + c.h for c in cards] + [b.y + b.h for b in boxes] + [l.y2 for l in lines]
        x0, x1 = min(xs), max(xe)
        y0, y1 = min(ys), max(ye)
        # normalisation : origine en (0, 0)
        for c in cards:
            c.x -= x0
            c.y -= y0
        for b in boxes:
            b.x -= x0
            b.y -= y0
        for ln in lines:
            ln.x1 -= x0
            ln.x2 -= x0
            ln.y1 -= y0
            ln.y2 -= y0
            ln.hops = [h - x0 for h in ln.hops]
        return Scene(cards, boxes, lines, (0.0, 0.0, x1 - x0, y1 - y0), list(self.sel.root_ids))

    @staticmethod
    def _compute_hops(lines: list[SceneLine]):
        """Petits ponts là où un trait de couple croise un trait vertical."""
        import bisect
        verts = sorted((l for l in lines if l.x1 == l.x2), key=lambda l: l.x1)
        vx = [l.x1 for l in verts]
        for ln in lines:
            if ln.kind != "couple" or ln.y1 != ln.y2:
                continue
            lo = bisect.bisect_right(vx, ln.x1 + 2.0)
            hi = bisect.bisect_left(vx, ln.x2 - 2.0)
            hops = []
            for v in verts[lo:hi]:
                if v.y1 + 1.0 < ln.y1 < v.y2 - 1.0:
                    hops.append(v.x1)
            ln.hops = sorted(set(hops))


def compute_layout(db: Database, selection: Selection,
                   card_height: Callable[[str, bool], float],
                   box_height: Callable[[Family], float]) -> Scene:
    return LayoutEngine(db, selection, card_height, box_height).run()
