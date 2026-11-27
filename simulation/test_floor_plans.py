from pathlib import Path
import unittest

import numpy as np

from floor_plans import cores_at, floor_plans, section, simplify

NPZ = Path(__file__).resolve().parent.parent.parent / 'fds_fire/qtsc1_tris.npz'


def cube():
    v = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], dtype=float)
    faces = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
             (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    return np.array([[v[a], v[b], v[c]] for a, b, c in faces])


class SectionTest(unittest.TestCase):
    def test_section_of_unit_cube_is_square(self):
        segments = simplify(section(cube(), 0.5))
        self.assertEqual(len(segments), 4)
        for x0, y0, x1, y1 in segments:
            self.assertAlmostEqual(np.hypot(x1 - x0, y1 - y0), 1.0)

    def test_simplify_merges_collinear(self):
        self.assertEqual(simplify([(0, 0, 1, 0), (1, 0, 2, 0)]), [(0, 0, 2, 0)])
        self.assertEqual(simplify([(0, 0, 0.1, 0)]), [])


@unittest.skipUnless(NPZ.exists(), 'needs fds_fire/qtsc1_tris.npz')
class Qtsc1PlansTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plans = floor_plans(np.load(NPZ))

    def test_cores_detected(self):
        self.assertEqual(len(self.plans), 11)
        for floor, plan in self.plans.items():
            ids = [c.id for c in plan['cores']]
            self.assertEqual(ids.count('W'), 1, floor)
            self.assertEqual(ids.count('E'), 1, floor)
            self.assertGreaterEqual(ids.count('LIFT'), 1, floor)
            west = next(c for c in plan['cores'] if c.id == 'W')
            self.assertGreater(west.door[0], west.bbox[0])

    def test_outline_present(self):
        for floor, plan in self.plans.items():
            xs = [x for s in plan['outline'] for x in (s[0], s[2])]
            self.assertGreaterEqual(len(plan['outline']), 4, floor)
            self.assertGreaterEqual(max(xs) - min(xs), 50, floor)

    def test_cores_at_groups_segments(self):
        square = lambda x, y: [(x, y, x + 3, y), (x + 3, y, x + 3, y + 4), (x + 3, y + 4, x, y + 4), (x, y + 4, x, y)]
        cores = cores_at(square(-25, 0) + square(22, 0) + square(-5, 1))
        self.assertEqual(sorted(c.id for c in cores), ['E', 'LIFT', 'W'])


if __name__ == '__main__':
    unittest.main()
