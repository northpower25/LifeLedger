import unittest

from lifeledger.causal_graph import ParentGraph, inspect_parents


class ParentGraphTests(unittest.TestCase):
    def test_graph_classification_does_not_depend_on_delivery_order(self):
        graph = {
            "root": (),
            "left": ("root",),
            "right": ("root",),
            "merge": ("left", "right"),
        }
        expected = ParentGraph(frozenset(graph), frozenset(), frozenset())
        self.assertEqual(inspect_parents(graph), expected)
        self.assertEqual(inspect_parents(dict(reversed(list(graph.items())))), expected)

    def test_missing_ancestor_blocks_descendants_but_not_other_branches(self):
        graph = {"child": ("missing",), "grandchild": ("child",), "other": ()}
        self.assertEqual(
            inspect_parents(graph),
            ParentGraph(
                frozenset({"other"}),
                frozenset({"child", "grandchild"}),
                frozenset({"missing"}),
            ),
        )
        graph["missing"] = ()
        self.assertEqual(inspect_parents(graph).pending, frozenset())

    def test_cycles_are_rejected_even_when_a_parent_is_missing(self):
        with self.assertRaisesRegex(ValueError, "cyclic"):
            inspect_parents({"a": ("b", "missing"), "b": ("a",)})

    def test_invalid_parent_sets_are_rejected(self):
        for graph in (
            {"a": ("a",)},
            {"a": ("b", "b")},
            {"a": ("",)},
            {"": ()},
        ):
            with self.subTest(graph=graph), self.assertRaises(ValueError):
                inspect_parents(graph)


if __name__ == "__main__":
    unittest.main()
