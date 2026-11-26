import itertools
import unittest

from helpers import SAMPLE, box_overlaps, card_overlaps, lines_through_cards

from generer_grand_arbre import generate, to_gedcom
from geneatree.cardtext import TextOptions
from geneatree.gedcom import build_database, parse_nodes, load_gedcom
from geneatree.pipeline import build_scene
from geneatree.selection import Params


def check_scene(tc, scene, label=""):
    tc.assertEqual(card_overlaps(scene), [], f"fiches superposées {label}")
    tc.assertEqual(lines_through_cards(scene), [], f"connecteurs traversant des fiches {label}")
    tc.assertEqual(box_overlaps(scene), [], f"cartouches superposés {label}")


class SampleLayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = load_gedcom(SAMPLE)

    def scene(self, *args, roots=("I1",), **kw):
        return build_scene(self.db, Params(list(roots), *args, **kw), TextOptions())

    def test_all_parameter_combinations(self):
        for asc, desc, par in itertools.product(range(0, 7), range(0, 3), range(0, 4)):
            for roots in (("I1",), ("I2", "I1", "I3"), ("I20",), ("I31",)):
                _, scene = self.scene(asc, desc, par, roots=roots)
                check_scene(self, scene, f"asc={asc} desc={desc} par={par} roots={roots}")

    def test_generations_separated(self):
        _, scene = self.scene(4, 2, 2)
        by_gen = {}
        for c in scene.cards:
            if c.kind == "person":
                by_gen.setdefault(c.gen, set()).add(round(c.y, 3))
        for g, ys in by_gen.items():
            self.assertEqual(len(ys), 1, f"génération {g} sur plusieurs lignes")
        tops = [min(ys) for g, ys in sorted(by_gen.items(), reverse=True)]
        self.assertEqual(tops, sorted(tops))

    def test_direct_couples_side_by_side(self):
        _, scene = self.scene(3, 0, 0)
        cards = {c.pid: c for c in scene.cards if c.kind == "person"}
        for h, w in (("I20", "I21"), ("I30", "I31"), ("I50", "I51")):
            self.assertAlmostEqual(cards[h].y, cards[w].y)
            self.assertLess(cards[h].x, cards[w].x)
        couple_lines = [ln for ln in scene.lines if ln.kind == "couple"]
        self.assertEqual(len(couple_lines), 7)

    def test_parents_centered_over_children(self):
        _, scene = self.scene(2, 0, 0)
        cards = {c.pid: c for c in scene.cards if c.kind == "person"}
        box = [b for b in scene.boxes if b.fid == "F10"][0]
        lucas = cards["I1"]
        self.assertAlmostEqual(box.x + box.w / 2, lucas.x + lucas.w / 2, delta=0.01)
        # marriage box between the two parents
        self.assertLess(cards["I20"].x + cards["I20"].w / 2, box.x)
        self.assertGreater(cards["I21"].x + cards["I21"].w / 2, box.x + box.w)

    def test_spouses_under_partner(self):
        _, scene = self.scene(0, 1, 0)
        cards = {c.pid: c for c in scene.cards}
        lucas = cards["I1"]
        for sp, kids in (("I4", ["I5"]), ("I6", ["I7", "I8"])):
            s = cards[sp]
            self.assertEqual(s.kind, "spouse")
            self.assertGreater(s.y, lucas.y + lucas.h)
            for k in kids:
                self.assertGreater(cards[k].y, s.y + s.h)
            centers = [cards[k].x + cards[k].w / 2 for k in kids]
            self.assertAlmostEqual(s.x + s.w / 2, (min(centers) + max(centers)) / 2, delta=0.01)
        # la racine est centrée au-dessus de ses deux conjoints
        mid = (cards["I4"].x + cards["I6"].x + cards["I4"].w) / 2
        self.assertAlmostEqual(lucas.x + lucas.w / 2, mid, delta=0.01)

    def test_children_chronological(self):
        _, scene = self.scene(1, 0, 1)
        xs = {c.pid: c.x for c in scene.cards if c.kind == "person"}
        self.assertLess(xs["I2"], xs["I1"])   # Emma (1982) avant Lucas (1985)
        self.assertLess(xs["I1"], xs["I3"])   # Lucas avant Hugo (vers 1988)

    def test_layout_fits_every_theme(self):
        # La disposition ne dépend pas du thème : chaque fiche doit pouvoir
        # contenir son texte quel que soit le thème choisi ensuite.
        from geneatree.cardtext import card_content
        from geneatree.themes import THEMES
        _, scene = self.scene(4, 2, 2)
        for theme in THEMES.values():
            for c in scene.cards:
                needed = card_content(self.db.persons[c.pid], theme.fonts, TextOptions(),
                                      c.duplicate).height
                self.assertLessEqual(needed + c.inset, c.h + 1e-6, (theme.key, c.pid))


class RandomLayoutTest(unittest.TestCase):
    def test_random_families(self):
        for seed in (1, 2, 3):
            persons, fams, last = generate(seed, per_gen=60, gens=8)
            db = build_database(parse_nodes(to_gedcom(persons, fams)))
            for root in last[:3]:
                for asc, desc, par in ((5, 2, 3), (7, 0, 1), (3, 3, 2)):
                    _, scene = build_scene(db, Params([root], asc, desc, par), TextOptions())
                    check_scene(self, scene, f"seed={seed} root={root} {asc}/{desc}/{par}")


if __name__ == "__main__":
    unittest.main()
