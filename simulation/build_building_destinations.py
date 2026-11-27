"""Map every QGIS building to the road lane in front of it: simulation/buildings.json.

Each entry is a SUMO trip destination: the nearest car lane to the building outline, the stop position on
it, and a weight (floor area x floors) so larger buildings attract more trips.
Run from the web folder: python3 simulation/build_building_destinations.py
"""

import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / '.runtime'))
import sumolib  # noqa: E402
from sumolib.geomhelper import distancePointToPolygon, polygonOffsetWithMinimumDistanceToPoint  # noqa: E402

BUILDINGS = HERE.parents[1] / 'clean' / 'ready' / 'buildings.gpkg'
SEARCH_METERS = 90
DRIVEWAY_GAP = 12  # metres between a disconnected driveway end and the street it should join
MIN_AREA = 60  # sheds and kiosks are not trip destinations


def ring_area_centroid(ring):
    area = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
        cross = x0 * y1 - x1 * y0
        area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    area /= 2
    return abs(area), (cx / (6 * area), cy / (6 * area))


def main():
    net = sumolib.net.readNet(str(HERE / 'qtsc-walk.net.xml'))
    avoid = set(json.loads((HERE / 'avoid_roads.json').read_text(encoding='utf-8'))['roads'])
    # QGIS centrelines per edge (build_route_geometry.py) so the drawn driveway matches the Road layer.
    centrelines = json.loads((HERE / 'route_geometry.json').read_text())
    dx, dy = net.getLocationOffset()
    data = subprocess.check_output(['ogr2ogr', '-f', 'GeoJSON', '/vsistdout/', str(BUILDINGS), 'buildings',
                                    '-t_srs', 'EPSG:32648'])
    result = []
    for feature in json.loads(data)['features']:
        geometry, props = feature['geometry'], feature['properties']
        if not geometry:
            continue
        rings = [geometry['coordinates'][0]] if geometry['type'] == 'Polygon' else [p[0] for p in geometry['coordinates']]
        # Points every 2 m along the footprint edges, so the stop faces the nearest wall, not just a corner.
        outline = []
        for ring in rings:
            for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
                steps = max(1, int(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5 / 2))
                outline += [(x0 + (x1 - x0) * i / steps + dx, y0 + (y1 - y0) * i / steps + dy) for i in range(steps)]
        area, (cx, cy) = max(ring_area_centroid([(x + dx, y + dy) for x, y in ring]) for ring in rings)
        if area < MIN_AREA:
            continue
        best = None
        nearest_street = None  # fallback when a driveway cannot be joined to a street
        driveway = None
        for edge, _ in net.getNeighboringEdges(cx, cy, SEARCH_METERS):
            if (edge.getFunction() or not edge.allows('passenger') or edge.getLength() < 4
                    or edge.getID().split('-', 1)[0] in avoid):
                continue
            connected = bool(edge.getIncoming() and edge.getOutgoing())
            if connected and edge.getLength() < 12:
                continue
            lane = next(lane for lane in edge.getLanes() if lane.allows('passenger'))
            # Distance from the lane to the nearest point of the footprint: the side of the road the building faces.
            distance, x, y = min((distancePointToPolygon(p, lane.getShape()), *p) for p in outline)
            if best is None or distance < best[0]:
                best = (distance, edge, lane, (x, y), connected)
            if connected and (nearest_street is None or distance < nearest_street[0]):
                nearest_street = (distance, edge, lane, (x, y), connected)
        if best is None:
            continue
        _, edge, lane, point, connected = best
        if not connected:
            # The nearest road is a driveway that the GIS left a few metres short of the street (e.g. QTSC1's
            # front loop). Stop where it meets the street and draw the driveway to the door.
            shape = lane.getShape()
            joins = []
            for end, from_start in ((shape[0], True), (shape[-1], False)):
                for street, _ in net.getNeighboringEdges(end[0], end[1], DRIVEWAY_GAP):
                    if (street.getFunction() or not street.allows('passenger') or street.getLength() < 12
                            or street.getID().split('-', 1)[0] in avoid or not street.getIncoming()
                            or not street.getOutgoing()):
                        continue
                    street_lane = next(l for l in street.getLanes() if l.allows('passenger'))
                    joins.append((distancePointToPolygon(end, street_lane.getShape()), street, street_lane, end, from_start))
            if joins:
                stub = edge.getID()
                _, edge, lane, point, from_start = min(joins, key=lambda j: j[0])
                line = centrelines.get(stub) or [[round(v, 7) for v in net.convertXY2LonLat(x, y)] for x, y in shape]
                driveway = line if from_start else line[::-1]  # from the street towards the door
            elif nearest_street:
                _, edge, lane, point, _ = nearest_street
            else:
                continue
        pos = polygonOffsetWithMinimumDistanceToPoint(point, lane.getShape())
        best = (edge.getID(), min(max(pos, 3.0), edge.getLength() - 3.0))
        lon, lat = net.convertXY2LonLat(cx, cy)
        result.append({'id': props['id'], 'name': props.get('name') or props.get('grp_name') or props['id'],
                       'lon': round(lon, 7), 'lat': round(lat, 7), 'edge': best[0], 'pos': round(best[1], 1),
                       'weight': round(area * max(1, props.get('floors') or 1)),
                       **({'driveway': driveway} if driveway else {})})
    out = HERE / 'buildings.json'
    out.write_text(json.dumps(result, ensure_ascii=False, indent=0) + '\n', encoding='utf-8')
    # Named buildings for the web destination picker; a name split over several footprints keeps the largest.
    named = {}
    for b in result:
        if b['name'] != b['id'] and b['weight'] > named.get(b['name'], {'weight': -1})['weight']:
            named[b['name']] = b
    picker = HERE.parent / 'public' / 'traffic' / 'building-destinations.json'
    picker.write_text(json.dumps(sorted(({'id': b['id'], 'name': b['name']} for b in named.values()),
                                        key=lambda b: b['name']), ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'{len(result)} building destinations written to {out.name}; {len(named)} named in {picker.name}.')


if __name__ == '__main__':
    main()
