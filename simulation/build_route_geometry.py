"""Write simulation/route_geometry.json: for every car edge, the matching piece of the QGIS road centreline.

SUMO lanes sit beside the centreline (right-hand traffic, widened for sidewalks), so a route drawn from lane
shapes runs a few metres off the Road/street layer. The web draws routes and congestion from this file instead.
Run from the web folder after rebuilding the network: python3 simulation/build_route_geometry.py
"""

import json
from math import hypot
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / '.runtime'))
import sumolib  # noqa: E402
from sumolib.geomhelper import distancePointToPolygon, polygonOffsetWithMinimumDistanceToPoint  # noqa: E402

ROADS = HERE.parents[1] / 'clean' / 'roads_snap.gpkg'


def cumulative(line):
    total = [0.0]
    for (x0, y0), (x1, y1) in zip(line, line[1:]):
        total.append(total[-1] + hypot(x1 - x0, y1 - y0))
    return total


def point_at(line, lengths, offset):
    for i in range(1, len(line)):
        if lengths[i] >= offset:
            t = (offset - lengths[i - 1]) / max(lengths[i] - lengths[i - 1], 1e-9)
            return (line[i - 1][0] + t * (line[i][0] - line[i - 1][0]), line[i - 1][1] + t * (line[i][1] - line[i - 1][1]))
    return line[-1]


def substring(line, start, end):
    """Piece of `line` between two distances along it, in the order start -> end."""
    lengths = cumulative(line)
    low, high = sorted((start, end))
    piece = [point_at(line, lengths, low)] + [p for p, d in zip(line, lengths) if low < d < high]
    piece.append(point_at(line, lengths, high))
    return piece if start <= end else piece[::-1]


def main():
    net = sumolib.net.readNet(str(HERE / 'qtsc-walk.net.xml'))
    dx, dy = net.getLocationOffset()
    data = json.loads(subprocess.check_output(['ogr2ogr', '-f', 'GeoJSON', '/vsistdout/', str(ROADS), 'roads_snap',
                                               '-t_srs', 'EPSG:32648']))
    roads = {}
    for feature in data['features']:
        geometry = feature['geometry']
        if geometry and geometry['type'] == 'LineString':
            line = [(x + dx, y + dy) for x, y, *_ in geometry['coordinates']]
            roads.setdefault(feature['properties']['id_road'], []).append(line)
    result = {}
    for edge in net.getEdges():
        lanes = [lane for lane in edge.getLanes() if lane.allows('passenger')]
        candidates = roads.get(edge.getID().split('-', 1)[0])
        if edge.getFunction() or not lanes or not candidates:
            continue
        shape = lanes[0].getShape()
        middle = shape[len(shape) // 2] if len(shape) > 2 else tuple((a + b) / 2 for a, b in zip(*shape[:2]))
        line = min(candidates, key=lambda c: distancePointToPolygon(middle, c))
        if distancePointToPolygon(middle, line) > 6:
            continue  # no trustworthy centreline; the web falls back to the lane shape
        start = polygonOffsetWithMinimumDistanceToPoint(shape[0], line)
        end = polygonOffsetWithMinimumDistanceToPoint(shape[-1], line)
        if abs(end - start) < 1:
            continue
        result[edge.getID()] = [[round(v, 7) for v in net.convertXY2LonLat(x, y)] for x, y in substring(line, start, end)]
    out = HERE / 'route_geometry.json'
    out.write_text(json.dumps(result, separators=(',', ':')) + '\n')
    print(f'{len(result)} edges aligned to the QGIS centreline in {out.name}.')


if __name__ == '__main__':
    main()
