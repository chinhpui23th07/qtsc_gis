"""Build the mixed SUMO network from the existing QTSC car net and QGIS geometry."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from shapely import make_valid, union_all
from shapely.affinity import translate
from shapely.geometry import LineString, Point, shape
from shapely.ops import substring

from build_network import HERE, ROAD_LAYER, write_xml


BUILDINGS = HERE.parents[1] / 'clean' / 'ready' / 'buildings.gpkg'
LANDSCAPE = BUILDINGS.with_name('landscape.gpkg')
NON_WALKABLE_LANDSCAPE = {'grass', 'grass_short', 'median_mixed', 'water'}
SIDEWALK_WIDTH = 1.8
MIN_LOCAL_WALK_METERS = 28
# QTSC study locations, identified by junction in the existing compiled network.
SIGNAL_JUNCTIONS = ('n68', 'n12', 'n19', 'n83', 'n90', 'cluster_n46_n51')


def gis_features(path, layer):
    data = subprocess.check_output(['ogr2ogr', '-f', 'GeoJSON', '/vsistdout/', str(path), layer,
                                    '-t_srs', 'EPSG:32648', '-lco', 'COORDINATE_PRECISION=3'])
    return json.loads(data)['features']


def lane_line(lane):
    return LineString([tuple(map(float, point.split(',')[:2])) for point in lane.attrib['shape'].split()])


def lines(geometry):
    if geometry.geom_type == 'LineString' and not geometry.is_empty:
        yield geometry
    elif hasattr(geometry, 'geoms'):
        for child in geometry.geoms:
            yield from lines(child)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--netconvert', default='netconvert')
    parser.add_argument('--output', type=Path, default=HERE / 'qtsc-walk.net.xml')
    args = parser.parse_args()
    base = HERE / 'qtsc.net.xml'
    root = ET.parse(base).getroot()
    offset = tuple(map(float, root.find('location').attrib['netOffset'].split(',')))
    nodes = {j.attrib['id']: j for j in root.findall('junction') if j.get('type') != 'internal'}
    normal = {e.attrib['id']: e for e in root.findall('edge') if e.get('from') is not None}
    roads = gis_features(ROAD_LAYER, 'roads_snap')
    buildings = union_all([translate(make_valid(shape(f['geometry'])), *offset).buffer(.45)
                           for f in gis_features(BUILDINGS, 'buildings') if f['geometry']])
    landscape = union_all([translate(make_valid(shape(f['geometry'])), *offset)
                           for f in gis_features(LANDSCAPE, 'landscape') if f['geometry']
                           and f['properties']['type'] in NON_WALKABLE_LANDSCAPE])
    road_masks = union_all([translate(shape(f['geometry']), *offset).buffer(float(f['properties']['width']) / 2)
                            for f in roads if f['geometry'] and f['properties']['highway'] != 'footway'
                            and f['properties']['width'] and f['properties'].get('bridge') in (None, 'no', '0')
                            and f['properties'].get('tunnel') in (None, 'no', '0')])
    nod, edg, con = ET.Element('nodes'), ET.Element('edges'), ET.Element('connections')
    widths = {f['properties']['id_road']: f['properties']['width'] for f in roads if f['geometry']}
    sidewalks = set()
    for edge_id, edge in normal.items():
        lane = edge.find('lane')
        if edge.get('priority') != '3' or float(lane.attrib['length']) < 14:
            continue
        center = lane_line(lane)
        width = float(lane.attrib['width'])
        # Put the sidewalk outside the GIS carriageway (width/2), not on the car-model lane edge.
        road_width = widths[edge_id.split('-', 1)[0]]
        motor_width = max(width, road_width / 2 + .65)
        curb = center.offset_curve(-(motor_width - width / 2 + SIDEWALK_WIDTH / 2))
        if curb.geom_type != 'LineString' or curb.is_empty or curb.buffer(SIDEWALK_WIDTH / 2).intersects(buildings):
            continue
        # Exclude any sidewalk whose central portion goes along another road or a median lane.
        core = substring(curb, .17, .83, normalized=True)
        if core.intersection(road_masks).length > min(3.0, core.length * .12):
            continue
        ET.SubElement(edg, 'edge', id=edge_id, sidewalkWidth=str(SIDEWALK_WIDTH), width=str(motor_width))
        sidewalks.add(edge_id)

    for junction in SIGNAL_JUNCTIONS:
        node = nodes[junction]
        arms = defaultdict(list)
        for edge_id, edge in normal.items():
            if junction == edge.get('from'):
                arms[edge.attrib['to']].append(edge_id)
            elif junction == edge.get('to'):
                arms[edge.attrib['from']].append(edge_id)
        # A crossing needs a sidewalk on each side of the carriageway.
        eligible = [arm for arm in arms.values() if len(arm) == 2 and sidewalks.issuperset(arm)]
        if len(eligible) < 2:
            print(f'Skipping {junction}: only {len(eligible)} usable crossing arm(s).')
            continue
        ET.SubElement(nod, 'node', id=junction, x=node.attrib['x'], y=node.attrib['y'], type='traffic_light')
        for arm in eligible:
            ET.SubElement(con, 'crossing', node=junction, edges=' '.join(sorted(arm)), width='2.4')

    foot_nodes = {}

    def foot_node(point):
        key = tuple(round(value, 2) for value in point)
        if key not in foot_nodes:
            foot_nodes[key] = f'foot{len(foot_nodes)}'
            ET.SubElement(nod, 'node', id=foot_nodes[key], x=str(key[0]), y=str(key[1]), type='priority')
        return foot_nodes[key]

    obstacle = buildings.union(road_masks).buffer(1.4)
    footpaths = 0
    for feature in sorted(roads, key=lambda f: f['properties'].get('id_road') or ''):
        p = feature['properties']
        if (p['highway'] != 'footway' or not feature['geometry'] or p.get('footway') == 'crossing'
                or p.get('crossing') not in (None, 'no') or p.get('access') in ('no', 'private')
                or p.get('foot') in ('no', 'private') or p.get('indoor') not in (None, 'no')
                or p.get('layer') not in (None, '0') or p.get('level') not in (None, '0')
                or p.get('bridge') not in (None, 'no', '0') or p.get('tunnel') not in (None, 'no', '0')):
            continue
        geometry = translate(shape(feature['geometry']), *offset).difference(obstacle)
        for path in lines(geometry):
            if path.length < 16 or not path.is_simple or path.is_ring:
                continue
            coordinates = [tuple(round(value, 2) for value in point) for point in path.coords]
            coordinates = [point for i, point in enumerate(coordinates) if i == 0 or point != coordinates[i - 1]]
            if len(coordinates) < 2 or coordinates[0] == coordinates[-1]:
                continue
            footpaths += 1
            ET.SubElement(edg, 'edge', id=f'foot-{p["id_road"]}-{footpaths}',
                          attrib={'from': foot_node(coordinates[0]), 'to': foot_node(coordinates[-1]),
                                  'allow': 'pedestrian', 'width': '1.8', 'speed': '1.45', 'spreadType': 'center',
                                  'shape': ' '.join(f'{x},{y}' for x, y in coordinates)})

    with TemporaryDirectory() as temp:
        plain = Path(temp)
        write_xml(nod, plain / 'walk.nod.xml')
        write_xml(edg, plain / 'walk.edg.xml')
        write_xml(con, plain / 'walk.con.xml')
        net = plain / 'walk.net.xml'
        subprocess.run([args.netconvert, '--sumo-net-file', str(base), '--node-files', 'walk.nod.xml',
                        '--edge-files', 'walk.edg.xml', '--connection-files', 'walk.con.xml',
                        '--walkingareas', '--no-turnarounds', '--tls.green.time', '24',
                        '--output-file', net.name], cwd=plain, check=True)
        xml = net.read_text()
        compiled = ET.fromstring(xml)
        crossings = [e for e in compiled.findall('edge') if e.get('function') == 'crossing']
        controllers = {t.attrib['id'] for t in compiled.findall('tlLogic')}
        if not crossings or not controllers or not footpaths:
            raise RuntimeError('Expected a network with signalized crossings and GIS footpaths.')
        if compiled.find('location').attrib['netOffset'] != root.find('location').attrib['netOffset']:
            raise RuntimeError('The network must keep its geographic projection.')
        paths = []
        # Broad landscaped polygons sometimes cover the modeled verge. Only use clear
        # intervals for ordinary trips. Approaches to the controlled crossings stay connected.
        unsafe = union_all([buildings, road_masks.buffer(.18), landscape.buffer(.12)])
        for edge in compiled.findall('edge'):
            sidewalk = edge.find("lane[@allow='pedestrian']")
            if sidewalk is None or edge.get('from') is None:
                continue
            center = lane_line(sidewalk)
            scale = float(sidewalk.attrib['length']) / center.length
            safe = center.difference(unsafe)
            for part in lines(safe):
                if part.length < MIN_LOCAL_WALK_METERS:
                    continue
                ends = [center.project(Point(point)) * scale
                        for point in (part.coords[0], part.coords[-1])]
                low, high = sorted(map(lambda number: round(number, 2), ends))
                if high - low >= MIN_LOCAL_WALK_METERS:
                    paths.append([edge.attrib['id'], low, high])
        if not any(not edge.startswith('foot-') for edge, _, _ in paths):
            raise RuntimeError('No continuous roadside walking intervals remain outside the landscape mask.')
        args.output.with_suffix('.paths.json').write_text(json.dumps(paths, separators=(',', ':')) + '\n')
        args.output.write_text(xml[:xml.index('<!--')] + xml[xml.index('<net '):], encoding='utf-8')
    print(f'{len(sidewalks)} sidewalks, {footpaths} GIS footpaths, {len(crossings)} crossings, {len(controllers)} controllers.')


if __name__ == '__main__':
    main()
