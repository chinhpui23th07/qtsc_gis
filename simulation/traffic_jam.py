"""Traffic-jam scenario for the live SUMO feed: road incidents, rush hour, congestion and fastest routes.

Commands arrive as JSON lines on stdin (sent by the Node server):
  {"type": "block", "lon": .., "lat": ..}   incident on the road nearest to the point (both directions)
  {"type": "clear"}                          remove every incident
  {"type": "rush", "factor": 1..3}           demand multiplier (1 = normal)
  {"type": "route", "id": n, "from": [lon, lat], "to": [lon, lat]}   "to" inside/near a building routes to its door;
      or {"type": "route", "id": n, "from": [lon, lat], "building": "B137"} to route to a building by id
  {"type": "smart", "enabled": true|false}   periodic rerouting of every car around congestion
"""

import json
from pathlib import Path
from queue import Empty, Queue
import sys
from threading import Thread


INCIDENT_SPEED = 1.0  # m/s: cars creep past the incident, so a queue builds up behind it.
CONGESTED_RATIO = .5  # mean speed below half the limit counts as congested.
MIN_ROUTING_SPEED = 1.0  # m/s floor: a standing queue is very slow, not infinitely slow, so jammed routes stay comparable.
SMOOTHING = .3  # weight of the newest second in the travel-time moving average.
# Only leave the usual route for a clear gain; smaller differences are within the noise of live speeds.
MIN_GAIN_SECONDS, MIN_GAIN_SHARE = 20, .15
ROUTE_FRAMES = 15     # repeat a route answer for ~3 s of snapshots so a reconnecting client still sees it.
REROUTE_TICKS = 75    # every 15 s (0.2 s steps) cars re-plan with current travel times.
BUILDING_SNAP_METERS = 45  # a destination click this close to a building centre means "to that building".


def cut(line, low, high):
    """Part of a lon/lat polyline between two shares (0..1) of its length."""
    if low <= 0 and high >= 1:
        return line
    walked = [0.0]
    for (x0, y0), (x1, y1) in zip(line, line[1:]):
        walked.append(walked[-1] + ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5)
    total = walked[-1] or 1.0

    def at(share):
        target = share * total
        for i in range(1, len(line)):
            if walked[i] >= target:
                t = (target - walked[i - 1]) / ((walked[i] - walked[i - 1]) or 1.0)
                return [round(line[i - 1][k] + t * (line[i][k] - line[i - 1][k]), 7) for k in (0, 1)]
        return list(line[-1])

    return [at(low)] + [list(p) for p, d in zip(line, walked) if low * total < d < high * total] + [at(high)]


def read_commands(stream, queue):
    for line in stream:
        try:
            queue.put(json.loads(line))
        except ValueError:
            print(f'SUMO: ignored malformed command {line[:80]!r}', file=sys.stderr)


class TrafficJam:
    def __init__(self, sim, network, buildings=(), stream=sys.stdin):
        self.sim = sim
        self.buildings = buildings
        self.keep_route = set()  # car ids that must not be rerouted (hotspot drivers without navigation)
        self.lanes = {}
        for edge in network.findall('edge'):
            lane = edge.find("lane[@allow='passenger']")
            if edge.get('function') is None and lane is not None:
                self.lanes[edge.attrib['id']] = lane
        self.limit = {edge: float(lane.attrib['speed']) for edge, lane in self.lanes.items()}
        self.free = {edge: float(lane.attrib['length']) / self.limit[edge] for edge, lane in self.lanes.items()}
        self.weights = dict(self.free)
        self.smart = True
        self.reroutes = 0
        # QGIS centreline per edge (build_route_geometry.py), so lines sit on the Road layer, not beside it.
        geometry = Path(__file__).resolve().parent / 'route_geometry.json'
        self.shapes = json.loads(geometry.read_text()) if geometry.exists() else {}
        self.centred = set(self.shapes)
        self.blocked = set()
        self.rush = 1.0
        self.congestion = []
        self.route = None
        self.route_frames = 0
        self.commands = Queue()
        Thread(target=read_commands, args=(stream, self.commands), daemon=True).start()

    def geo_shape(self, edge):
        if edge not in self.shapes:
            points = (map(float, p.split(',')[:2]) for p in self.lanes[edge].attrib['shape'].split())
            self.shapes[edge] = [[round(v, 7) for v in self.sim.simulation.convertGeo(x, y)] for x, y in points]
        return self.shapes[edge]

    def length(self, edge):
        return float(self.lanes[edge].attrib['length'])

    def twin(self, edge):
        other = edge[:-1] + ('r' if edge.endswith('f') else 'f')
        return other if other in self.lanes else None

    def either_direction(self, edge, pos):
        """The point as a stop on this lane and, for two-way roads, on the opposite lane at the same place."""
        stops = [(edge, pos)]
        other = self.twin(edge)
        if other:
            stops.append((other, self.length(other) * (1 - pos / self.length(edge))))
        return stops

    def plan(self, starts, ends, weights):
        """Cheapest route between any start stop and any end stop, counting only the driven part of the end edges."""
        best = None
        for start, start_pos in starts:
            for end, end_pos in ends:
                route = self.sim.simulation.findRoute(start, end, 'sedan')
                if not route.edges or (start == end and end_pos < start_pos):
                    continue  # unreachable, or behind us on the same lane (needs a loop findRoute does not model)
                cost = (sum(weights.get(e, 0) for e in route.edges)
                        - weights[start] * start_pos / self.length(start)
                        - weights[end] * (1 - end_pos / self.length(end)))
                meters = route.length - start_pos - (self.length(end) - end_pos)
                if best is None or cost < best[0]:
                    best = (cost, tuple(route.edges), start_pos / self.length(start), end_pos / self.length(end), meters)
        if best is None:
            raise ValueError('These two points are not connected for cars.')
        return best

    def route_shape(self, edges, start_share=0.0, end_share=1.0):
        """Line from the start point to the stop: first and last edges are cut where the trip begins and ends."""
        line = []
        for i, e in enumerate(edges):
            # Edges under 5 m without a centreline are junction stubs: skip them so the line runs straight through.
            if e not in self.lanes or (e not in self.centred and self.length(e) < 5):
                continue
            low = start_share if i == 0 else 0.0
            high = end_share if i == len(edges) - 1 else 1.0
            line += cut(self.geo_shape(e), low, high)
        return line

    def nearest_edge(self, lon, lat):
        """(edge, position in metres) of the car lane nearest to the point."""
        edge, pos, lane = self.sim.simulation.convertRoad(float(lon), float(lat), True, 'passenger')
        for _ in range(4):  # a click on a junction lands on an internal lane: follow it to the next road
            if not edge.startswith(':'):
                break
            links = self.sim.lane.getLinks(f'{edge}_{lane}')
            if not links:
                break
            edge, lane = links[0][0].rsplit('_', 1)
            pos = 0.0
        if edge not in self.lanes:
            raise ValueError('No drivable road near that point.')
        return edge, min(max(pos, 0.0), self.length(edge))

    def handle(self, command):
        kind = command.get('type')
        if kind == 'block':
            edge, _ = self.nearest_edge(command['lon'], command['lat'])
            base = edge[:-1]
            for physical in (edge, base + ('r' if edge.endswith('f') else 'f')):
                if physical in self.lanes:
                    self.sim.edge.setMaxSpeed(physical, INCIDENT_SPEED)
                    self.blocked.add(physical)
                    # Known at once, like a reported accident: no wait for the speed average to catch up.
                    self.weights[physical] = max(self.weights[physical], self.length(physical) / INCIDENT_SPEED)
            self.apply_weights()
        elif kind == 'clear':
            for edge in self.blocked:
                self.sim.edge.setMaxSpeed(edge, self.limit[edge])
                self.weights[edge] = self.free[edge]
            self.blocked.clear()
            self.apply_weights()
        elif kind == 'rush':
            self.rush = min(3.0, max(1.0, float(command['factor'])))
        elif kind == 'smart':
            self.smart = bool(command['enabled'])
            self.apply_weights()
        elif kind == 'route':
            self.route = self.fastest(command)
            self.route_frames = ROUTE_FRAMES

    def fastest(self, command):
        try:
            if command.get('building'):
                building = next((b for b in self.buildings if b['id'] == command['building']), None)
                if building is None:
                    raise ValueError('That building cannot be reached by car.')
            else:
                building = self.building_at(*command['to'])
            # Either side of a two-way road is fine for both ends: no driving past and looping back.
            starts = self.either_direction(*self.nearest_edge(*command['from']))
            ends = self.either_direction(*((building['edge'], building['pos']) if building
                                           else self.nearest_edge(*command['to'])))
            edge = self.sim.edge
            # Free-flow weights give the usual route; live weights give the fastest one right now.
            for e, seconds in self.free.items():
                edge.adaptTraveltime(e, seconds)
            usual = self.plan(starts, ends, self.free)
            live = dict(self.weights)
            for e, seconds in live.items():
                edge.adaptTraveltime(e, seconds)
            best = self.plan(starts, ends, live)
            self.apply_weights()
            usual_free = usual[0]
            usual_now = (sum(live.get(e, 0) for e in usual[1]) - live[usual[1][0]] * usual[2]
                         - live[usual[1][-1]] * (1 - usual[3]))
            if usual_now - best[0] < max(MIN_GAIN_SECONDS, MIN_GAIN_SHARE * usual_now):
                best = (usual_now, *usual[1:])
            self.last_edges = (best[1], usual[1])
            # Cars stop on the street; the guidance line continues up the building's driveway to the door.
            door = building.get('driveway', []) if building else []
            return {'id': command.get('id'), 'ok': True, 'destination': building['name'] if building else None,
                    'fastest': self.route_shape(*best[1:4]) + door,
                    'fastestSeconds': round(best[0], 1), 'fastestMeters': round(best[4]),
                    'usual': self.route_shape(*usual[1:4]) + door,
                    'usualFreeSeconds': round(usual_free, 1), 'usualNowSeconds': round(usual_now, 1),
                    'avoided': sorted(set(usual[1]) & self.blocked - set(best[1]))}
        except Exception as error:  # libsumo raises its own TraCIException for unknown points.
            self.apply_weights()
            return {'id': command.get('id'), 'ok': False, 'error': str(error)}

    def building_at(self, lon, lat):
        x, y = self.sim.simulation.convertGeo(float(lon), float(lat), True)
        best = None
        for building in self.buildings:
            bx, by = self.sim.simulation.convertGeo(building['lon'], building['lat'], True)
            distance = ((bx - x) ** 2 + (by - y) ** 2) ** .5
            if distance < BUILDING_SNAP_METERS and (best is None or distance < best[0]):
                best = (distance, building)
        return best and best[1]

    def apply_weights(self):
        # Routing (new trips, rerouting) uses smoothed live times when smart, free-flow times otherwise.
        for e, seconds in (self.weights if self.smart else self.free).items():
            self.sim.edge.adaptTraveltime(e, seconds)

    def update_weights(self):
        edge = self.sim.edge
        for e, lane in self.lanes.items():
            now = min(edge.getTraveltime(e), float(lane.attrib['length']) / MIN_ROUTING_SPEED)
            self.weights[e] = (1 - SMOOTHING) * self.weights[e] + SMOOTHING * now

    def reroute(self):
        self.apply_weights()
        for car_id in self.sim.vehicle.getIDList():
            if car_id in self.keep_route:
                continue
            before = self.sim.vehicle.getRoute(car_id)
            try:
                self.sim.vehicle.rerouteTraveltime(car_id, False)
            except Exception:
                continue  # e.g. a car on an internal junction lane; it is retried next round
            if self.sim.vehicle.getRoute(car_id) != before:
                self.reroutes += 1

    def step(self, tick):
        while True:
            try:
                command = self.commands.get_nowait()
            except Empty:
                break
            try:
                self.handle(command)
            except Exception as error:
                print(f'SUMO: command {command!r} failed: {error}', file=sys.stderr)
        if self.smart and tick % REROUTE_TICKS == 0 and tick:
            self.reroute()
        if tick % 5:
            return
        self.update_weights()
        edge = self.sim.edge
        congestion = []
        for e in self.lanes:
            if not edge.getLastStepVehicleNumber(e):
                continue
            ratio = edge.getLastStepMeanSpeed(e) / self.limit[e]
            halting = edge.getLastStepHaltingNumber(e)
            if ratio < CONGESTED_RATIO or halting >= 2:
                congestion.append([e, round(ratio, 2), halting, self.geo_shape(e)])
        self.congestion = congestion

    def snapshot(self):
        data = {'jam': {'rush': self.rush, 'smart': self.smart, 'reroutes': self.reroutes,
                        'congested': self.congestion,
                        'blocked': [[e, self.geo_shape(e)] for e in sorted(self.blocked)]}}
        if self.route_frames > 0:
            self.route_frames -= 1
            data['route'] = self.route
        return data
