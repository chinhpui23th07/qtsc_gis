"""Integration check: the live feed carries vehicles, signal states and crosswalks, and no pedestrians."""

import json
from pathlib import Path
import subprocess
import sys
import unittest
from xml.etree import ElementTree as ET


HERE = Path(__file__).resolve().parent


class TrafficSignalsTest(unittest.TestCase):
    def test_feed_has_signals_and_no_pedestrians(self):
        net = ET.parse(HERE / 'qtsc-walk.net.xml').getroot()
        crossings = {edge.attrib['id'] for edge in net.findall("edge[@function='crossing']")}
        result = subprocess.run([sys.executable, str(HERE / 'live_traffic.py'), '--fast',
                                 '--seed', '1205', '--seconds', '120'], check=True,
                                capture_output=True, text=True, timeout=60)
        states = set()
        vehicles = 0
        for line in result.stdout.splitlines():
            snapshot = json.loads(line)
            self.assertNotIn('pedestrians', snapshot)
            self.assertEqual({c[0] for c in snapshot['crosswalks']}, crossings)
            states.update(head[-1] for head in snapshot['signals'])
            vehicles += len(snapshot['vehicles'])
        self.assertTrue(crossings)
        self.assertGreater(vehicles, 0)
        self.assertTrue({'G', 'r'} <= states or {'g', 'r'} <= states, states)
        self.assertIn('0 vehicles involved in collisions.', result.stderr)


if __name__ == '__main__':
    unittest.main()
