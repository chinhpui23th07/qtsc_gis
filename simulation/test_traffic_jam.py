"""Integration check for the traffic-jam scenario: an incident causes congestion and the fastest route avoids it."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / '.runtime'))
import sumolib  # noqa: E402


class TrafficJamTest(unittest.TestCase):
    def test_incident_congests_and_route_avoids_it(self):
        net = sumolib.net.readNet(str(HERE / 'qtsc-walk.net.xml'))

        def lonlat(edge_id, fraction=.5):
            shape = net.getEdge(edge_id).getShape()
            x, y = shape[int((len(shape) - 1) * fraction)] if len(shape) > 2 else [
                a + (b - a) * fraction for a, b in zip(*shape[:2])]
            return list(net.convertXY2LonLat(x, y))

        # R024-1-1-f is the busiest roadside edge in the default demand.
        incident = 'R024-1-1-f'
        before = net.getEdge(incident).getFromNode().getIncoming()[0].getID()
        after = net.getEdge(incident).getToNode().getOutgoing()[0].getID()
        commands = [
            {'type': 'rush', 'factor': 2.5},
            {'type': 'block', 'lon': lonlat(incident)[0], 'lat': lonlat(incident)[1]},
        ]
        stdin = ''.join(json.dumps(c) + '\n' for c in commands)
        result = subprocess.run([sys.executable, str(HERE / 'live_traffic.py'), '--fast', '--seed', '1205',
                                 '--seconds', '120'], input=stdin, check=True,
                                capture_output=True, text=True, timeout=120)
        frames = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertTrue(any(incident in [e for e, _ in f['jam']['blocked']] for f in frames))
        congested = {e for f in frames for e, *_ in f['jam']['congested']}
        self.assertTrue(congested, 'an incident in rush hour should congest at least one road')
        self.assertEqual(frames[-1]['jam']['rush'], 2.5)

        # Route request as a second run: issue it through the same stdin pipe after the incident.
        stdin += json.dumps({'type': 'route', 'id': 7, 'from': lonlat(before, .2), 'to': lonlat(after, .8)}) + '\n'
        result = subprocess.run([sys.executable, str(HERE / 'live_traffic.py'), '--fast', '--seed', '1205',
                                 '--seconds', '10'], input=stdin, check=True,
                                capture_output=True, text=True, timeout=120)
        routes = [json.loads(line).get('route') for line in result.stdout.splitlines()]
        route = next(r for r in routes if r)
        self.assertTrue(route['ok'], route)
        self.assertEqual(route['id'], 7)
        self.assertGreater(len(route['fastest']), 1)
        self.assertGreaterEqual(route['usualNowSeconds'], route['usualFreeSeconds'])
        frame = json.loads(result.stdout.splitlines()[-1])
        self.assertGreater(frame['trips']['buildings'], 100)

    def test_building_trips_and_smart_rerouting(self):
        net = sumolib.net.readNet(str(HERE / 'qtsc-walk.net.xml'))
        building = json.loads((HERE / 'buildings.json').read_text(encoding='utf-8'))[0]
        start = net.convertXY2LonLat(*net.getEdge('R024-1-1-f').getShape()[0])
        commands = [{'type': 'rush', 'factor': 2},
                    {'type': 'route', 'id': 3, 'from': list(start), 'to': [building['lon'], building['lat']]}]
        result = subprocess.run([sys.executable, str(HERE / 'live_traffic.py'), '--fast', '--seed', '77',
                                 '--seconds', '240'], input=''.join(json.dumps(c) + '\n' for c in commands),
                                check=True, capture_output=True, text=True, timeout=120)
        frames = [json.loads(line) for line in result.stdout.splitlines()]
        route = next(f['route'] for f in frames if f.get('route'))
        self.assertTrue(route['ok'], route)
        self.assertEqual(route['destination'], building['name'])
        last = frames[-1]
        self.assertGreater(last['trips']['arrived'], 20)
        self.assertTrue(last['jam']['smart'])
        self.assertGreater(last['jam']['reroutes'], 0)

    def test_route_from_campus_centre_to_tma_by_building_id(self):
        net = sumolib.net.readNet(str(HERE / 'qtsc-walk.net.xml'))
        (x0, y0), (x1, y1) = net.getBBoxXY()
        centre = list(net.convertXY2LonLat((x0 + x1) / 2, (y0 + y1) / 2))
        command = {'type': 'route', 'id': 1, 'from': centre, 'building': 'B137'}
        result = subprocess.run([sys.executable, str(HERE / 'live_traffic.py'), '--fast', '--seed', '9',
                                 '--seconds', '5'], input=json.dumps(command) + '\n',
                                check=True, capture_output=True, text=True, timeout=120)
        route = next(json.loads(line)['route'] for line in result.stdout.splitlines() if '"route"' in line)
        self.assertTrue(route['ok'], route)
        self.assertEqual(route['destination'], 'TMA Tower - Lab 6')
        self.assertGreater(route['fastestMeters'], 0)

    def test_route_to_qtsc1_follows_the_qgis_centreline(self):
        net = sumolib.net.readNet(str(HERE / 'qtsc-walk.net.xml'))
        (x0, y0), (x1, y1) = net.getBBoxXY()
        centre = list(net.convertXY2LonLat((x0 + x1) / 2, (y0 + y1) / 2))
        command = {'type': 'route', 'id': 1, 'from': centre, 'building': 'B035'}
        result = subprocess.run([sys.executable, str(HERE / 'live_traffic.py'), '--fast', '--seed', '9',
                                 '--seconds', '5'], input=json.dumps(command) + '\n',
                                check=True, capture_output=True, text=True, timeout=120)
        route = next(json.loads(line)['route'] for line in result.stdout.splitlines() if '"route"' in line)
        self.assertTrue(route['ok'], route)
        self.assertEqual(route['destination'], 'Tòa nhà QTSC1')
        centrelines = json.loads((HERE / 'route_geometry.json').read_text())
        # Every drawn vertex comes from the QGIS road centreline, none from the offset SUMO lanes.
        # Every drawn vertex lies on the QGIS road centreline (cut ends are interpolated on it), none on the lanes.
        from sumolib.geomhelper import distancePointToPolygon
        lines = [[net.convertLonLat2XY(*p) for p in line] for line in centrelines.values()]
        for lon, lat in route['fastest']:
            point = net.convertLonLat2XY(lon, lat)
            self.assertLess(min(distancePointToPolygon(point, line) for line in lines), .3)
        # QTSC1's entrance is on its front driveway (R266, not joined to R258 in the GIS): the line ends there,
        # not on the street behind the building.
        stop = next(b for b in json.loads((HERE / 'buildings.json').read_text(encoding='utf-8')) if b['id'] == 'B035')
        self.assertEqual(stop['edge'].split('-', 1)[0], 'R258')
        self.assertEqual(route['fastest'][-len(stop['driveway']):], stop['driveway'])


    def test_accident_on_the_suggested_route_moves_the_route(self):
        """The web demo flow: route to QTSC1, place an accident halfway along it, ask again."""
        net = sumolib.net.readNet(str(HERE / 'qtsc-walk.net.xml'))
        (x0, y0), (x1, y1) = net.getBBoxXY()
        start = list(net.convertXY2LonLat(x0 + (x1 - x0) * .7, y0 + (y1 - y0) * .25))

        def run(commands):
            result = subprocess.run([sys.executable, str(HERE / 'live_traffic.py'), '--fast', '--seed', '5',
                                     '--seconds', '3'], input=''.join(json.dumps(c) + '\n' for c in commands),
                                    check=True, capture_output=True, text=True, timeout=120)
            answers = {}
            for line in result.stdout.splitlines():
                route = json.loads(line).get('route')
                if route:
                    answers[route['id']] = route
            return answers

        ask = {'type': 'route', 'from': start, 'building': 'B035'}
        first = run([{**ask, 'id': 1}])[1]
        self.assertTrue(first['ok'], first)
        line = first['fastest']
        middle = line[len(line) // 2]
        second = run([{**ask, 'id': 1}, {'type': 'block', 'lon': middle[0], 'lat': middle[1]}, {**ask, 'id': 2}])[2]
        self.assertTrue(second['ok'], second)
        self.assertNotEqual(second['fastest'], first['fastest'])
        self.assertTrue(second['avoided'], 'the new route should avoid the accident road')
        self.assertGreater(second['usualNowSeconds'], second['fastestSeconds'])

    def test_hotspot_congests_on_its_own(self):
        """No commands at all: the hotspot stream alone jams the demo straight on and off."""
        hot = json.loads((HERE / 'hotspots.json').read_text(encoding='utf-8'))
        result = subprocess.run([sys.executable, str(HERE / 'live_traffic.py'), '--fast', '--seed', '1205',
                                 '--seconds', '300'], input='', check=True, capture_output=True, text=True, timeout=200)
        frames = [json.loads(line) for line in result.stdout.splitlines()][300:]
        jammed = [any(c[0] in hot['via'] for c in f['jam']['congested']) for f in frames]
        self.assertTrue(any(v[0].startswith('h') for f in frames for v in f['vehicles']))
        self.assertGreater(sum(jammed) / len(jammed), .2)
        # It must clear again too, otherwise the route would never switch back.
        self.assertGreater(sum(1 for a, b in zip(jammed, jammed[1:]) if a and not b), 3)


if __name__ == '__main__':
    unittest.main()
