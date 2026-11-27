import dataclasses
import unittest

from fire_spread import QTSC1_FLOORS, Params, assumptions, floor_timeline, state_at

ORDER = ["normal", "smoke", "ignited", "developed", "fully_involved", "extinguishing", "out"]
BURNING = {"ignited", "developed", "fully_involved"}


def first(changes, state):
    return next(t for t, s in changes if s == state)


class FireSpreadTest(unittest.TestCase):
    def test_state_order(self):
        for changes in floor_timeline(QTSC1_FLOORS, 820).values():
            ranks = [ORDER.index(s) for _, s in changes]
            self.assertEqual(ranks, sorted(ranks))
            times = [t for t, _ in changes]
            self.assertEqual(times, sorted(times))

    def test_upward_only(self):
        timeline = floor_timeline(QTSC1_FLOORS, 10_000)
        for floor in ("B1", "F01", "F02"):
            self.assertNotIn("ignited", [s for _, s in timeline[floor]])

    def test_ignition_floor_growth(self):
        f03 = floor_timeline(QTSC1_FLOORS, 10_000)["F03"]
        self.assertEqual(f03[0], (0, "ignited"))
        self.assertAlmostEqual(first(f03, "developed"), 72.5, places=1)
        self.assertAlmostEqual(first(f03, "fully_involved"), 125.7, places=1)

    def test_atrium_shortcut(self):
        timeline = floor_timeline(QTSC1_FLOORS, 10_000)
        self.assertAlmostEqual(first(timeline["F07"], "ignited") - first(timeline["F06"], "fully_involved"), 45)
        self.assertAlmostEqual(first(timeline["F06"], "ignited") - first(timeline["F05"], "fully_involved"), 90)

    def test_fire_load_scales_extinguish(self):
        timeline = floor_timeline(QTSC1_FLOORS, 820)
        span = {f: first(timeline[f], "out") - first(timeline[f], "extinguishing") for f in ("F03", "F04")}
        self.assertGreater(span["F03"], span["F04"])
        self.assertAlmostEqual(span["F03"], 120 + 0.2 * 1500)

    def test_target_outcome_at_arrival(self):
        timeline = floor_timeline(QTSC1_FLOORS, 820)
        at = {f: state_at(c, 700) for f, c in timeline.items()}
        self.assertEqual(at["F03"], "fully_involved")
        self.assertIn(at["F04"], BURNING)
        self.assertIn(at["F05"], BURNING)
        self.assertNotIn(at["F06"], BURNING)
        for floor in ("F07", "F08", "F09", "F10"):
            self.assertEqual(at[floor], "smoke")

    def test_no_ignition_after_attack(self):
        self.assertNotIn("ignited", [s for _, s in floor_timeline(QTSC1_FLOORS, 820)["F06"]])

    def test_assumptions_listed(self):
        items = assumptions(Params())
        keys = {a["key"] for a in items}
        for field in dataclasses.fields(Params):
            self.assertTrue(any(k == field.name or k.startswith(field.name + ".") for k in keys), field.name)
        for floor in QTSC1_FLOORS:
            self.assertIn(f"fire_load.{floor.id}", keys)
        self.assertTrue(all(a["note"] for a in items))


if __name__ == "__main__":
    unittest.main()
