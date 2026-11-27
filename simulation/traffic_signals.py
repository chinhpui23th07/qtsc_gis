"""Signal heads and crosswalk geometry for the live SUMO feed."""

from collections import defaultdict
from math import atan2, degrees, hypot


def points(lane):
    return [tuple(map(float, point.split(',')[:2])) for point in lane.attrib['shape'].split()]


def bearing(start, end):
    return round(degrees(atan2(end[0] - start[0], end[1] - start[1])) % 360, 1)


def offset_along(start, end, along, right=0):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = hypot(dx, dy)
    return (end[0] + (along * dx + right * dy) / length,
            end[1] + (along * dy - right * dx) / length)


class TrafficSignals:
    def __init__(self, sim, network):
        self.sim = sim
        self.controller_ids = sim.trafficlight.getIDList()
        lane_shapes = {lane.attrib['id']: lane for edge in network.findall('edge') for lane in edge.findall('lane')}
        geo = self.geo
        self.crosswalks = []
        self.heads = []

        approaches = defaultdict(list)
        for connection in network.findall('connection'):
            controller = connection.get('tl')
            if controller is None:
                continue
            origin = connection.attrib['from']
            origin_lane = f'{origin}_{connection.attrib["fromLane"]}'
            if not origin.startswith(':'):
                approaches[(controller, origin_lane)].append(connection)
                continue
            destination = connection.attrib['to']
            if network.find(f"edge[@id='{destination}'][@function='crossing']") is None:
                continue
            link = int(connection.attrib['linkIndex'])
            lane = lane_shapes[f'{destination}_{connection.attrib["toLane"]}']
            line = points(lane)
            self.crosswalks.append([destination, list(map(geo, line)), float(lane.attrib['width'])])
            for i, (other, end) in enumerate(((line[1], line[0]), (line[-2], line[-1]))):
                place = offset_along(other, end, .45, .95)
                self.heads.append((f'{destination}-{i}', *geo(place), bearing(other, end), 'pedestrian', controller, link))

        for (controller, origin_lane), connections in approaches.items():
            main = min(connections, key=lambda c: {'s': 0, 'r': 1, 'l': 2}.get(c.get('dir'), 3))
            lane = lane_shapes[origin_lane]
            line = points(lane)
            place = offset_along(line[-2], line[-1], -1.65, float(lane.attrib['width']) / 2 + .95)
            self.heads.append((origin_lane, *geo(place), (bearing(line[-2], line[-1]) + 180) % 360,
                               'vehicle', controller, int(main.attrib['linkIndex'])))

    def geo(self, point):
        lon, lat = self.sim.simulation.convertGeo(*point)
        return [round(lon, 8), round(lat, 8)]

    def snapshot(self):
        states = {controller: self.sim.trafficlight.getRedYellowGreenState(controller)
                  for controller in self.controller_ids}
        heads = [[name, lon, lat, heading, kind, states[controller][link]]
                 for name, lon, lat, heading, kind, controller, link in self.heads]
        return {'signals': heads, 'crosswalks': self.crosswalks}
