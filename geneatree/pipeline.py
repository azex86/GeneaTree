"""Enchaînement sélection → mesure des fiches → disposition."""
from __future__ import annotations

from .cardtext import TextOptions, box_height, box_lines, card_content
from .layout import Scene, compute_layout
from .model import Database, Family
from .selection import Params, Selection, build_selection
from .themes import THEMES


def build_scene(db: Database, params: Params, opts: TextOptions) -> tuple[Selection, Scene]:
    """Construit la scène. La hauteur des fiches est le maximum sur tous les
    thèmes : changer de thème ne modifie donc jamais la disposition."""
    sel = build_selection(db, params)
    fontsets = [t.fonts for t in THEMES.values()]

    def card_h(pid: str, duplicate: bool) -> float:
        p = db.persons[pid]
        return max(card_content(p, fs, opts, duplicate).height for fs in fontsets)

    def box_h(fam: Family) -> float:
        return max(box_height(len(box_lines(fam, fs, opts)), fs) for fs in fontsets)

    scene = compute_layout(db, sel, card_h, box_h)
    return sel, scene
