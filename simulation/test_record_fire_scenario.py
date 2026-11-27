"""Fire truck recording: pure helpers, the unchanged live stream, and checks on the generated files."""

from argparse import Namespace
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import struct
import unittest

from record_fire_scenario import DOOR_EDGE, GATE_EDGE, JAM_EDGE, RUN_FILE, TRAFFIC_FILE, downsample, pack_signals

HERE = Path(__file__).resolve().parent
LIGHTS = HERE.parent / 'public/models/vehicles/fire-truck-lights.glb'
TRUCK = HERE.parent / 'public/models/vehicles/fire-truck.glb'


def glb_chunks(path):
    data = path.read_bytes()
    length = struct.unpack('<I', data[12:16])[0]
    return json.loads(data[20:20 + length]), data[20 + length:]


class DownsampleTest(unittest.TestCase):
    def test_downsample_keeps_whole_seconds(self):
        lines = [json.dumps({'time': round(i * 0.2, 2), 'vehicles': [['1', 'sedan', 106.0, 10.0, 90.0, 3.2]],
                             'signals': [], 'crosswalks': [], 'jam': {}}) for i in range(11)]
        snapshots = downsample(lines)
        self.assertEqual([s['time'] for s in snapshots], [0, 1, 2])
        self.assertTrue(all(len(v) == 5 for s in snapshots for v in s['vehicles']))
        self.assertTrue(all(set(s) == {'time', 'vehicles', 'signals'} for s in snapshots))

    def test_pack_signals_stores_heads_once(self):
        head = lambda state: [['a', 106.0, 10.0, 64.0, 'vehicle', state], ['b', 106.1, 10.1, 244.0, 'pedestrian', 'r']]
        heads, packed = pack_signals([{'time': 0, 'vehicles': [], 'signals': head('G')},
                                      {'time': 1, 'vehicles': [], 'signals': head('y')}])
        self.assertEqual(heads, [['a', 106.0, 10.0, 64.0, 'vehicle'], ['b', 106.1, 10.1, 244.0, 'pedestrian']])
        self.assertEqual([s['signals'] for s in packed], ['Gr', 'yr'])

    def test_pack_signals_rejects_changing_heads(self):
        with self.assertRaises(ValueError):
            pack_signals([{'time': 0, 'vehicles': [], 'signals': [['a', 1, 1, 0, 'vehicle', 'G']]},
                          {'time': 1, 'vehicles': [], 'signals': [['b', 1, 1, 0, 'vehicle', 'G']]}])


class LiveTrafficUnchangedTest(unittest.TestCase):
    def test_live_traffic_unchanged_without_scenario(self):
        import live_traffic
        out = io.StringIO()
        with redirect_stdout(out):
            live_traffic.run(Namespace(seed=7, seconds=5, fast=True))
        self.assertEqual(out.getvalue(), (HERE / 'testdata/live_seed7_5s.jsonl').read_text())


@unittest.skipUnless(RUN_FILE.exists() and TRAFFIC_FILE.exists(), 'run record_fire_scenario.py first')
class RecordedRunTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = json.loads(RUN_FILE.read_text())
        cls.snapshots = json.loads(TRAFFIC_FILE.read_text())['snapshots']

    def test_track_starts_at_gate_and_ends_at_door(self):
        self.assertEqual(self.facts['truck_edges'][0], GATE_EDGE)
        self.assertEqual(self.facts['truck_edges'][-1], DOOR_EDGE)

    def test_truck_in_every_snapshot_after_gate(self):
        gate = self.facts['at_gate_s']
        for snapshot in self.snapshots:
            kinds = {v[1] for v in snapshot['vehicles']}
            if snapshot['time'] >= gate + 2:
                self.assertIn('fire_truck', kinds, snapshot['time'])
            elif snapshot['time'] < gate:
                self.assertNotIn('fire_truck', kinds, snapshot['time'])

    def test_detour_flag_consistent(self):
        if JAM_EDGE in self.facts['usual_edges']:
            self.assertEqual(self.facts['detour'], JAM_EDGE not in self.facts['truck_edges'])
        else:
            self.assertFalse(self.facts['detour'])

    def test_no_tma_roads(self):
        roads = set(json.loads((HERE / 'avoid_roads.json').read_text(encoding='utf-8'))['roads'])
        self.assertFalse({edge.split('-', 1)[0] for edge in self.facts['truck_edges']} & roads)

    def test_snapshots_ordered(self):
        times = [s['time'] for s in self.snapshots]
        self.assertEqual(times, list(range(int(times[0]), int(times[0]) + len(times))))


@unittest.skipUnless(LIGHTS.exists(), 'run make_fire_truck_lights.py first')
class LightsGlbTest(unittest.TestCase):
    def test_lights_glb(self):
        source_json, source_bin = glb_chunks(TRUCK)
        lit_json, lit_bin = glb_chunks(LIGHTS)
        self.assertEqual(lit_bin, source_bin)
        materials = {m['name']: m for m in lit_json['materials']}
        self.assertEqual(materials['MAT_Light_Red']['emissiveFactor'], [1, 0.05, 0.05])
        self.assertEqual(materials['MAT_Light_Blue']['emissiveFactor'], [0.1, 0.3, 1])
        for name in ('MAT_Light_Red', 'MAT_Light_Blue'):
            self.assertEqual(materials[name]['extensions']['KHR_materials_emissive_strength']['emissiveStrength'], 4)
        self.assertEqual(len(lit_json['materials']), len(source_json['materials']))


if __name__ == '__main__':
    unittest.main()
