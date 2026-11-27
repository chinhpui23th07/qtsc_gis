"""No car may spawn, stop or drive on the roads listed in avoid_roads.json (wrongly mapped TMA compound)."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / '.runtime'))
import sumolib  # noqa: E402
from sumolib.geomhelper import distancePointToPolygon  # noqa: E402


class AvoidRoadsTest(unittest.TestCase):
    def test_no_cars_on_avoided_roads(self):
        net = sumolib.net.readNet(str(HERE / 'qtsc-walk.net.xml'))
        roads = set(json.loads((HERE / 'avoid_roads.json').read_text(encoding='utf-8'))['roads'])
        shapes = [lane.getShape() for edge in net.getEdges() if edge.getID().split('-', 1)[0] in roads
                  for lane in edge.getLanes() if lane.allows('passenger')]
        other = [lane.getShape() for edge in net.getEdges() if edge.getID().split('-', 1)[0] not in roads
                 for lane in edge.getLanes() if lane.allows('passenger')]
        buildings = {b['id']: b for b in json.loads((HERE / 'buildings.json').read_text(encoding='utf-8'))}
        self.assertNotIn(buildings['B137']['edge'].split('-', 1)[0], roads)

        result = subprocess.run([sys.executable, str(HERE / 'live_traffic.py'), '--fast', '--seed', '1205',
                                 '--seconds', '600'], input=json.dumps({'type': 'rush', 'factor': 2.5}) + '\n',
                                check=True, capture_output=True, text=True, timeout=300)
        inside = 0
        samples = 0
        for line in result.stdout.splitlines()[::10]:
            for _, _, lon, lat, *_ in json.loads(line)['vehicles']:
                point = net.convertLonLat2XY(lon, lat)
                samples += 1
                # On an avoided lane and clearly not on an ordinary road next to it.
                if (min(distancePointToPolygon(point, s) for s in shapes) < 1.5
                        and min(distancePointToPolygon(point, s) for s in other) > 3):
                    inside += 1
        self.assertGreater(samples, 1000)
        self.assertEqual(inside, 0)


if __name__ == '__main__':
    unittest.main()
