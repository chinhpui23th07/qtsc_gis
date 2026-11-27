"""Trips from the QTSC gates to buildings (simulation/buildings.json) and their travel-time statistics."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILDING_TRIP_SHARE = .6  # the rest keep the gate-to-gate / parking routes from portals.json


def avoided_roads():
    """GIS road ids (e.g. R053) listed in avoid_roads.json."""
    return set(json.loads((HERE / 'avoid_roads.json').read_text(encoding='utf-8'))['roads'])


def close_avoided_roads(sim, network):
    """Forbids cars on the listed roads before any route is planned. Portals and buildings there drop out."""
    roads = avoided_roads()
    closed = 0
    for edge in network.findall('edge'):
        if edge.get('function') is None and edge.attrib['id'].split('-', 1)[0] in roads:
            for lane in edge.findall("lane[@allow='passenger']"):
                sim.lane.setDisallowed(lane.attrib['id'], ['passenger'])
                lane.set('allow', 'none')  # the parsed net is also what route planning and the jam scenario read
                closed += 1
    return closed


class BuildingTrips:
    def __init__(self, sim, rng, entries):
        self.sim = sim
        self.rng = rng
        self.entries = entries  # origin name -> entry edge
        self.lengths = {edge: sim.lane.getLength(f'{edge}_0') for edge in sim.edge.getIDList() if not edge.startswith(':')}
        self.buildings = []
        for building in json.loads((HERE / 'buildings.json').read_text(encoding='utf-8')):
            # Keep buildings that at least one gate can reach by car, on either side of the street.
            edge = building['edge']
            sides = [edge] + [t for t in (edge[:-1] + ('r' if edge.endswith('f') else 'f'),) if t in self.lengths]
            if any(sim.simulation.findRoute(entry, side, 'sedan').edges for entry in entries.values() for side in sides):
                self.buildings.append(building)
        self.started = {}
        # Hotspot stream (hotspots.json): extra cars forced through busy roads that keep their route.
        hot = json.loads((HERE / 'hotspots.json').read_text(encoding='utf-8')) if (HERE / 'hotspots.json').exists() else {}
        self.hot_via = [edge for edge in hot.get('via', []) if edge in self.lengths]
        # Cars appear on a short side street just before the hotspot, so they all reach it instead of jamming at the gates.
        self.hot_from = [edge for edge in hot.get('from', []) if edge in self.lengths]
        self.hot_every = float(hot.get('every_seconds', 0))
        self.hot_max = int(hot.get('max_cars', 0))
        # Some hotspot cars stop briefly to drop people off; on a one-lane road that is the bottleneck.
        stop = hot.get('drop_off', {})
        self.hot_stop_edge = stop.get('edge') if stop.get('edge') in self.lengths else None
        self.hot_stop_share = float(stop.get('share', 0))
        self.hot_stop_seconds = stop.get('seconds', [6, 12])
        if self.hot_stop_edge:
            self.hot_stop_lane = next(i for i in range(sim.edge.getLaneNumber(self.hot_stop_edge))
                                      if 'passenger' in sim.lane.getAllowed(f'{self.hot_stop_edge}_{i}')
                                      or not sim.lane.getAllowed(f'{self.hot_stop_edge}_{i}'))
        self.hot_next = 0.0
        self.hot_count = 0
        self.fixed = set()  # cars that smart rerouting must leave alone
        self.durations = []
        self.arrivals = {}

    def add(self, car_id, origin, kind):
        """Adds a vehicle from `origin` to a building chosen by size. Returns False to fall back to portal routes."""
        if not self.buildings or self.rng.random() >= BUILDING_TRIP_SHARE:
            return False
        building = self.rng.choices(self.buildings, [b['weight'] for b in self.buildings])[0]
        # Uses the current edge weights, so new trips already avoid known jams. Either side of a two-way road
        # in front of the building works, so cars never drive past it and loop back.
        options = [(building['edge'], building['pos'])]
        twin = building['edge'][:-1] + ('r' if building['edge'].endswith('f') else 'f')
        if twin in self.lengths:
            options.append((twin, self.lengths[twin] - building['pos']))
        found = [(self.sim.simulation.findRoute(self.entries[origin], edge, kind), pos) for edge, pos in options]
        found = [(route, pos) for route, pos in found if route.edges]
        if not found:
            return False
        route, pos = min(found, key=lambda item: item[0].travelTime)
        route_id = f'b{car_id}'
        self.sim.route.add(route_id, route.edges)
        self.sim.vehicle.add(car_id, route_id, typeID=kind, departLane='best', departSpeed='max',
                             arrivalPos=str(round(pos, 1)), arrivalSpeed='0')
        self.started[car_id] = (building['id'], self.sim.simulation.getTime())
        return True

    def add_hotspot_car(self, now):
        if not self.hot_via or not self.hot_every or now < self.hot_next:
            return
        self.hot_next = now + self.rng.uniform(.6, 1.4) * self.hot_every
        if len(self.fixed) >= self.hot_max:
            return
        via = self.rng.choice(self.hot_via)
        entry = self.rng.choice(self.hot_from or list(self.entries.values()))
        building = self.rng.choices(self.buildings, [b['weight'] for b in self.buildings])[0]
        first = self.sim.simulation.findRoute(entry, via, 'sedan')
        second = self.sim.simulation.findRoute(via, building['edge'], 'sedan')
        if not first.edges or not second.edges:
            return
        car_id = f'h{self.hot_count}'
        self.hot_count += 1
        route_edges = list(first.edges) + list(second.edges[1:])
        self.sim.route.add(car_id, route_edges)
        self.sim.vehicle.add(car_id, car_id, typeID=self.rng.choice(['compact', 'sedan', 'suv']), departLane='best',
                             departSpeed='avg', arrivalPos=str(building['pos']), arrivalSpeed='0')
        self.fixed.add(car_id)
        if self.hot_stop_edge in route_edges and self.rng.random() < self.hot_stop_share:
            length = self.lengths[self.hot_stop_edge]
            self.sim.vehicle.setStop(car_id, self.hot_stop_edge, pos=self.rng.uniform(.35, .85) * length,
                                     laneIndex=self.hot_stop_lane, duration=self.rng.uniform(*self.hot_stop_seconds))

    def step(self):
        now = self.sim.simulation.getTime()
        self.add_hotspot_car(now)
        for car_id in self.sim.simulation.getArrivedIDList():
            self.fixed.discard(car_id)
            trip = self.started.pop(car_id, None)
            if trip:
                self.durations.append(now - trip[1])
                self.arrivals[trip[0]] = self.arrivals.get(trip[0], 0) + 1

    def snapshot(self):
        # Unfinished trips count with their age so far; otherwise stuck cars would flatter a jammed network.
        now = self.sim.simulation.getTime()
        times = self.durations + [now - start for _, start in self.started.values()]
        return {'trips': {'buildings': len(self.buildings), 'arrived': len(self.durations),
                          'enRoute': len(self.started),
                          'meanSeconds': round(sum(times) / len(times), 1) if times else None}}
