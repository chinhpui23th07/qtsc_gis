from collections import Counter
from pathlib import Path
import unittest

import numpy as np

from evacuation import EvacParams, evacuate, occupants, stair_smoke
from floor_plans import Core

NPZ = Path(__file__).resolve().parent.parent.parent / 'fds_fire/qtsc1_tris.npz'
FLOORS = ['F01', 'F02', 'F03', 'F04', 'F05', 'F06']
LEVEL = {f: i + 1 for i, f in enumerate(FLOORS)}
RECT = [(-25, 0, 25, 0), (25, 0, 25, 20), (-25, 20, 25, 20), (-25, 0, -25, 20)]
PLAN = {'outline': RECT, 'walls': [], 'cores': [Core('W', (-25, 0, -22, 4), (-22, 2)), Core('E', (22, 0, 25, 4), (22, 2)),
                                                Core('LIFT', (-2, 1, 2, 4), (0, 2))]}
PLANS = {f: PLAN for f in FLOORS}
T_FULL = 125.7
FIRE = {'F03': [(0, 'ignited'), (72.5, 'developed'), (T_FULL, 'fully_involved'), (800, 'extinguishing'), (1220, 'out')],
        'F04': [(132.5, 'smoke'), (215.7, 'ignited'), (800, 'extinguishing'), (1000, 'out')],
        'F05': [(421, 'smoke'), (558.3, 'ignited'), (830, 'extinguishing'), (1030, 'out')],
        'F06': [(764, 'smoke'), (1220, 'out')], 'F01': [], 'F02': []}
ATTACK = 800
END = 1220


def run(p=EvacParams()):
    return evacuate(occupants(PLANS, p), PLANS, FIRE, ATTACK, p, end_s=END)


def status(person, t):
    if person.out_s is not None and person.out_s <= t:
        return 'out'
    if person.trapped and person.trap_s <= t:
        return 'trapped'
    return 'inside'


class EvacuationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.people = run()

    def test_conservation(self):
        for t in (0, 100, 300, 600, 1200):
            counts = Counter(status(p, t) for p in self.people)
            self.assertEqual(sum(counts.values()), len(self.people))

    def test_nobody_moves_before_alarm(self):
        self.assertGreaterEqual(min(p.start_s for p in self.people), 60)

    def test_stair_capacity(self):
        # At the foot of each stair at most 1.3 people per second leave: 13 per aligned 10 s window.
        exits = Counter((p.stair, int(p.out_s // 10)) for p in self.people
                        if p.stair and not p.trapped and LEVEL[p.floor] > 1)
        self.assertLessEqual(max(exits.values()), 13)

    def test_no_entry_into_smoked_stair(self):
        smoke = stair_smoke(FIRE, PLANS, EvacParams())
        for p in self.people:
            if p.stair and p.leave_s is not None:
                start = smoke[p.stair].get(p.floor)
                self.assertTrue(start is None or start > p.leave_s, (p.floor, p.stair, p.leave_s, start))

    def test_above_fire_trapped_when_both_stairs_smoked(self):
        people = run(EvacParams(smoke_near_stair_s=0, smoke_far_stair_s=0))
        for p in people:
            if p.floor in ('F04', 'F05', 'F06'):
                self.assertTrue((p.leave_s is not None and p.leave_s < T_FULL) or p.trapped, p)

    def test_rescue_after_attack(self):
        trapped = [p for p in self.people if p.trapped]
        self.assertTrue(trapped)
        for p in trapped:
            self.assertTrue(p.out_s is None or p.out_s >= ATTACK)

    def test_fire_floor_not_all_trapped_at_start(self):
        f03 = [p for p in self.people if p.floor == 'F03']
        self.assertLess(sum(p.trapped for p in f03), len(f03))
        self.assertFalse([p for p in f03 if p.trapped and p.trap_s < T_FULL])

    def test_deterministic(self):
        self.assertEqual(run(), self.people)

    def test_people_who_never_started_are_trapped_by_fire(self):
        fire = {**FIRE, 'F04': [(61, 'ignited')]}  # F04 burns before anyone there reacts
        people = evacuate(occupants(PLANS, EvacParams()), PLANS, fire, ATTACK, EvacParams())
        f04 = [p for p in people if p.floor == 'F04']
        self.assertTrue(all(p.trapped and p.leave_s is None for p in f04))

    def test_everyone_out_after_fire_is_out(self):
        slow = run(EvacParams(rescue_every_s=600))
        self.assertTrue(all(p.out_s is not None for p in slow))
        self.assertTrue(all(p.out_s >= END for p in slow if p.trapped and p.out_s > ATTACK + 600))

    def test_fair_merge_between_floors(self):
        # with both stairs smoke-free for a long time, floors F04-F06 above the fire all get stair time
        people = run(EvacParams(smoke_near_stair_s=10_000, smoke_far_stair_s=10_000))
        # F05 and F06 react at the same time; with a fair merge both get stair time, F05 is not starved by F06.
        left = {f: sum(1 for p in people if p.floor == f and p.leave_s is not None and p.leave_s <= 300) for f in ('F05', 'F06')}
        self.assertTrue(0.5 <= left['F05'] / max(1, left['F06']) <= 2, left)

    def test_on_floor_triangle(self):
        from evacuation import on_floor
        tri = np.array([[[0, 0], [10, 0], [0, 10]]], dtype=float)
        self.assertTrue(on_floor(tri, 2, 2))
        self.assertFalse(on_floor(tri, 8, 8))

    def test_inside_rectangle(self):
        from evacuation import inside
        self.assertTrue(inside(RECT, 0, 10))
        self.assertFalse(inside(RECT, 30, 10))
        self.assertFalse(inside(RECT, 0, -3))

    @unittest.skipUnless(NPZ.exists(), 'needs fds_fire/qtsc1_tris.npz')
    def test_real_people_inside_the_outline(self):
        from evacuation import on_floor
        from floor_plans import floor_plans
        plans = floor_plans(np.load(NPZ))
        for q in occupants(plans, EvacParams()):
            self.assertTrue(on_floor(plans[q.floor]['floor'], q.x, q.y), (q.floor, q.x, q.y))

    @unittest.skipUnless(NPZ.exists(), 'needs fds_fire/qtsc1_tris.npz')
    def test_real_qtsc1_totals(self):
        from floor_plans import floor_plans
        total = len(occupants(floor_plans(np.load(NPZ)), EvacParams()))
        self.assertTrue(900 <= total <= 1800, total)


if __name__ == '__main__':
    unittest.main()
