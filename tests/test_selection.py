import unittest

from helpers import SAMPLE

from geneatree.gedcom import load_gedcom
from geneatree.selection import Params, build_selection


class SelectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = load_gedcom(SAMPLE)

    def names(self, params):
        sel = build_selection(self.db, params)
        return {self.db.persons[p].given for p in sel.persons}, sel

    def test_direct_family_only(self):
        names, sel = self.names(Params(["I1"], 2, 0, 0))
        # racine, parents, grands-parents, conjoints de la racine, conjoints secondaires
        for n in ("Lucas", "Pierre", "Marie", "Jean", "Jeanne", "Henri", "Louise",
                  "Chloé", "Sarah", "Anne", "Robert"):
            self.assertIn(n, names)
        # pas de frères et sœurs, pas d'oncles, pas d'enfants (desc = 0)
        for n in ("Emma", "Hugo", "Michel", "Paul", "Léa", "Julien", "Bernard"):
            self.assertNotIn(n, names)
        self.assertEqual(sel.max_gen, 2)
        self.assertEqual(sel.min_gen, 0)

    def test_no_secondary(self):
        names, _ = self.names(Params(["I1"], 2, 0, 0, secondary_unions=False))
        self.assertNotIn("Anne", names)
        self.assertNotIn("Robert", names)

    def test_descendants(self):
        names, sel = self.names(Params(["I1"], 0, 1, 0))
        self.assertEqual(names, {"Lucas", "Chloé", "Sarah", "Léa", "Nathan", "Jade"})
        self.assertEqual(sel.min_gen, -1)

    def test_fratrie(self):
        names, _ = self.names(Params(["I2", "I1", "I3"], 1, 0, 0))
        self.assertTrue({"Emma", "Lucas", "Hugo", "Thomas"} <= names)

    def test_parallel_1(self):
        names, _ = self.names(Params(["I1"], 2, 1, 1))
        # descendants des grands-parents : oncles, tantes, cousins germains
        for n in ("Emma", "Hugo", "Michel", "Françoise", "Antoine", "Claire", "Paul",
                  "Lucie", "Théo", "Julien", "Bernard", "Sophie", "Isabelle"):
            self.assertIn(n, names)
        # limite descendante : Paul MARTIN (gén. -1) oui ; rien sous -1
        self.assertIn("Paul", names)
        # pas les cousins issus de germains
        self.assertNotIn("Gérard", names)
        self.assertNotIn("Daniel", names)

    def test_parallel_2(self):
        names, _ = self.names(Params(["I1"], 3, 2, 2))
        self.assertIn("Gérard", names)     # petit-fils des arrière-grands-parents
        self.assertIn("Daniel", names)
        self.assertIn("Yvonne", names)     # conjointe d'une branche parallèle
        # les ascendants des conjoints des branches parallèles ne sont pas développés
        self.assertNotIn("Mathilde", names)

    def test_parallel_limited_by_ascending(self):
        a, _ = self.names(Params(["I1"], 2, 2, 5))
        b, _ = self.names(Params(["I1"], 2, 2, 1))
        self.assertEqual(a, b)

    def test_descending_limit_applies_to_branches(self):
        sel = build_selection(self.db, Params(["I1"], 3, 0, 2))
        self.assertEqual(sel.min_gen, 0)
        self.assertIn("I52", sel.persons)      # oncle Paul DURAND (gén. 1)
        self.assertIn("I35", sel.persons)      # cousin Antoine (gén. 0)
        self.assertNotIn("I38", sel.persons)   # Paul MARTIN (gén. -1) exclu
        self.assertNotIn("I5", sel.persons)    # Léa (gén. -1) exclue
        self.assertNotIn("I25", sel.persons)   # Manon (gén. -1) exclue


if __name__ == "__main__":
    unittest.main()
