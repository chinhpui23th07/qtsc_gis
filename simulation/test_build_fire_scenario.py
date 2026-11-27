import unittest

import numpy as np

from build_fire_scenario import build

RUN = {'at_gate_s': 540, 'arrival_s': 700, 'usual_s': 210, 'truck_s': 160, 'detour': True,
       'usual_edges': [], 'truck_edges': []}
AFFINE = [[1e-5, 0, 106.0], [0, 1e-5, 10.0]]
CUBE = np.array([[[-10, -20, 0], [30, 40, 38], [0, 0, 50]]], dtype=np.float32)  # z = 50 lies above the roof


class BuildFireScenarioTest(unittest.TestCase):
    def setUp(self):
        self.scenario = build(RUN, AFFINE, CUBE)
        self.truck = self.scenario['truck']

    def test_times_chain(self):
        self.assertEqual(self.truck['attackS'], 820)
        self.assertEqual(self.truck['extinguishS'], self.truck['endS'] - 40)
        self.assertGreaterEqual(self.truck['extinguishS'], self.truck['attackS'])

    def test_events_sorted_and_complete(self):
        events = self.scenario['events']
        at = {e['kind']: e['t'] for e in events}
        self.assertEqual(at['ignition'], 0)
        self.assertEqual(at['alarm'], 60)
        self.assertEqual(at['dispatch'], 120)
        self.assertEqual(at['gate'], 540)
        self.assertIn('detour', at)
        self.assertEqual(at['arrival'], 700)
        self.assertEqual(at['attack'], 820)
        self.assertEqual(at['out'], self.truck['endS'])
        times = [e['t'] for e in events]
        self.assertEqual(times, sorted(times))

    def test_no_fire_out_event_for_smoke_only_floors(self):
        texts = [e['text'] for e in self.scenario['events']]
        self.assertIn('F04 fire out', texts)
        self.assertNotIn('F07 fire out', texts)

    def test_no_detour_event_without_detour(self):
        scenario = build({**RUN, 'detour': False}, AFFINE, CUBE)
        self.assertNotIn('detour', [e['kind'] for e in scenario['events']])

    def test_target_outcome_enforced(self):
        with self.assertRaises(ValueError):
            build({**RUN, 'arrival_s': 2000}, AFFINE, CUBE)

    def test_floor_z_ranges(self):
        floors = {f['id']: f for f in self.scenario['floors']}
        self.assertEqual(floors['F03']['z'], [8.0, 11.2])
        self.assertEqual(floors['F10']['z'][1], 38.38)

    def test_ring_closed(self):
        ring = self.scenario['meta']['ring']
        self.assertEqual(len(ring), 5)
        self.assertEqual(ring[0], ring[-1])
        # bbox of the vertices up to the roof (x -10..30, y -20..40) grown by 0.5 m
        self.assertAlmostEqual(ring[0][0], 106.0 - 10.5e-5, places=9)
        self.assertAlmostEqual(max(p[1] for p in ring), 10.0 + 40.5e-5, places=9)


if __name__ == '__main__':
    unittest.main()
