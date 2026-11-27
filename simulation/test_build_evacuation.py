import json
from pathlib import Path
import unittest

import numpy as np

from build_evacuation import OUT, build
from floor_plans import floor_plans
from test_evacuation import PLANS

HERE = Path(__file__).resolve().parent
NPZ = HERE.parent.parent / 'fds_fire/qtsc1_tris.npz'
SCENARIO = json.loads((HERE.parent / 'public/fire-sim/qtsc1-fire-scenario.json').read_text())
SMALL = {k: v for k, v in PLANS.items()}


class BuildEvacuationTest(unittest.TestCase):
    def test_schema(self):
        data = build(SMALL, SCENARIO)
        self.assertEqual(data['version'], 1)
        self.assertEqual([f['id'] for f in data['floors']], list(SMALL))
        self.assertEqual(sorted(s['id'] for s in data['stairs']), ['E', 'W'])
        self.assertTrue(all(len(row) == 10 for row in data['people']))
        self.assertEqual(data['meta']['totals']['people'], len(data['people']))
        self.assertTrue(data['meta']['assumptions'])

    def test_uses_part1_times(self):
        later = json.loads(json.dumps(SCENARIO))
        later['truck']['attackS'] += 200
        rescued = lambda d: min((r[7] for r in d['people'] if r[8] and r[7] is not None), default=None)
        self.assertGreater(rescued(build(SMALL, later)), rescued(build(SMALL, SCENARIO)))

    @unittest.skipUnless(NPZ.exists(), 'needs fds_fire/qtsc1_tris.npz')
    def test_size(self):
        data = build(floor_plans(np.load(NPZ)), SCENARIO)
        self.assertEqual([f['id'] for f in data['floors']], ['B1', 'F01', 'F02', 'F03', 'F04', 'F05', 'F06', 'F07', 'F08', 'F09', 'F10'])
        self.assertLess(len(json.dumps(data, separators=(',', ':'))), 3_000_000)
        self.assertTrue([f for f in data['floors'] if f['id'] == 'F01'][0]['exits'])


if __name__ == '__main__':
    unittest.main()
