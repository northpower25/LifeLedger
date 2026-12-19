import unittest

from lifeledger.causal_patient_simulator import (
    MAX_EVENTS,
    FieldVariant,
    PatientChange,
    project_patient,
)


def change(parents=(), **fields):
    return PatientChange("patient", parents, fields)


class CausalPatientSimulationTests(unittest.TestCase):
    def test_independent_changes_converge_in_both_delivery_orders(self):
        baseline = change(current_name="A", gender="unknown", addresses=[])
        left = change(("base",), current_name="B")
        right = change(("base",), addresses=[{"city": "Example"}])
        a = {"base": baseline, "left": left, "right": right}
        b = dict(reversed(list(a.items())))
        projection = project_patient("patient", a)
        self.assertEqual(projection, project_patient("patient", b))
        self.assertEqual(projection.values, {
            "current_name": "B", "gender": "unknown", "addresses": [{"city": "Example"}]
        })
        self.assertEqual(projection.heads, frozenset({"left", "right"}))
        self.assertFalse(projection.conflicts)

    def test_conflicting_atomic_list_is_not_silently_overwritten(self):
        events = {
            "base": change(addresses=[]),
            "a": change(("base",), addresses=[{"city": "A"}]),
            "b": change(("base",), addresses=[{"city": "B"}]),
        }
        projection = project_patient("patient", events)
        self.assertNotIn("addresses", projection.values)
        self.assertEqual(projection.conflicts["addresses"], (
            FieldVariant("a", [{"city": "A"}]), FieldVariant("b", [{"city": "B"}])
        ))
        events["resolve"] = change(("a", "b"), addresses=[{"city": "B"}])
        resolved = project_patient("patient", events)
        self.assertFalse(resolved.conflicts)
        self.assertEqual(resolved.values["addresses"], [{"city": "B"}])

    def test_missing_ancestor_does_not_apply_child_or_create_conflict(self):
        events = {
            "base": change(current_name="A"),
            "child": change(("parent",), current_name="C"),
        }
        before = project_patient("patient", events)
        self.assertEqual(before.values["current_name"], "A")
        self.assertEqual(before.pending, frozenset({"child"}))
        self.assertEqual(before.missing, frozenset({"parent"}))
        self.assertFalse(before.conflicts)
        events["parent"] = change(("base",), current_name="B")
        after = project_patient("patient", events)
        self.assertEqual(after.values["current_name"], "C")
        self.assertFalse(after.pending)

    def test_ancestor_reachable_through_another_head_is_not_a_conflict(self):
        events = {
            "base": change(current_name="A"),
            "a": change(("base",), current_name="B"),
            "b": change(("base",), gender="unknown"),
        }
        projection = project_patient("patient", events)
        self.assertEqual(projection.values["current_name"], "B")
        self.assertFalse(projection.conflicts)

    def test_merge_parent_without_field_choice_does_not_resolve_conflict(self):
        events = {
            "base": change(current_name="A"),
            "left": change(("base",), current_name="B"),
            "right": change(("base",), current_name="C"),
            "merge": change(("left", "right"), gender="unknown"),
        }
        projection = project_patient("patient", events)
        self.assertEqual(projection.heads, frozenset({"merge"}))
        self.assertEqual(
            projection.conflicts["current_name"],
            (FieldVariant("left", "B"), FieldVariant("right", "C")),
        )

    def test_same_field_writes_remain_conflicting_even_if_values_match(self):
        events = {
            "base": change(current_name="A"),
            "left": change(("base",), current_name="B"),
            "right": change(("base",), current_name="B"),
        }
        self.assertIn("current_name", project_patient("patient", events).conflicts)

    def test_projection_does_not_mutate_input_or_expose_input_lists(self):
        events = {"base": change(addresses=[{"city": "A"}])}
        projected = project_patient("patient", events)
        projected.values["addresses"][0]["city"] = "changed"
        self.assertEqual(events["base"].changes["addresses"][0]["city"], "A")

    def test_invalid_graph_and_unsupported_events_fail_closed(self):
        for events in (
            {"a": change(("b",), current_name="A"), "b": change(("a",), gender="other")},
            {"a": PatientChange("other", (), {"current_name": "A"})},
            {"a": change(active=False)},
            {"a": change()},
            {"a": change(current_name=float("nan"))},
            {str(n): change(current_name="A") for n in range(MAX_EVENTS + 1)},
        ):
            with self.subTest(events=len(events)), self.assertRaises(ValueError):
                project_patient("patient", events)


if __name__ == "__main__":
    unittest.main()
