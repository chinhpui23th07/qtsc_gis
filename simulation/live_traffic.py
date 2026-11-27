"""Run SUMO continuously and emit one JSON snapshot per step on stdout."""

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import json
from math import cos, radians, sin
import os
from pathlib import Path
from random import Random, SystemRandom
import signal
import sys
import time
from xml.etree import ElementTree as ET

from traffic_signals import TrafficSignals
from traffic_jam import TrafficJam
from building_trips import BuildingTrips, close_avoided_roads


HERE = Path(__file__).resolve().parent
STEP = 0.2
WARMUP = 180.0
MAX_VEHICLES = 48
MEAN_DEPARTURE_GAP = 3.4
TYPES = {"compact": 4.1, "sedan": 4.55, "suv": 4.75}
LENGTHS = {**TYPES, "fire_truck": 7.94}  # TYPES keys also drive rng.choices weights


def load_sumo():
    runtime = HERE / ".runtime"
    sys.path.insert(0, str(runtime))
    projection = runtime / "sumo_data" / "data" / "proj"
    if projection.is_dir():
        os.environ.setdefault("PROJ_DATA", str(projection))
    try:
        import libsumo
    except ImportError as error:
        raise RuntimeError("Install libsumo for the live traffic stream.") from error
    from traci import constants
    return libsumo, constants


def prepare_routes(traci, rng, network):
    portals = json.loads((HERE / "portals.json").read_text())
    destinations = [p for p in portals if p["exit"]]
    vehicle_lanes = {e.attrib['id']: lane.attrib['id'] for e in network.findall('edge')
                     if not e.attrib['id'].startswith(':')
                     for lane in e.findall("lane[@allow='passenger']")}
    successors = defaultdict(set)
    for connection in network.findall("connection"):
        start, end = connection.attrib["from"], connection.attrib["to"]
        if start in vehicle_lanes and end in vehicle_lanes:
            successors[start].add(end)

    @lru_cache(maxsize=None)
    def reachable(start):
        seen = {start}
        pending = [start]
        while pending:
            for next_edge in successors[pending.pop()] - seen:
                pending.append(next_edge)
                seen.add(next_edge)
        return seen

    through_edges = [edge for edge, lane in vehicle_lanes.items() if traci.lane.getLength(lane) >= 55]
    routes = {}
    for origin in (p for p in portals if p["entry"]):
        choices = []
        for destination in destinations:
            entry, exit_edge = origin["entry"], destination["exit"]
            if destination["name"] == origin["name"] or exit_edge not in reachable(entry):
                continue
            direct = traci.simulation.findRoute(entry, exit_edge, "sedan")
            if not direct.edges or not 150 <= direct.length <= 2100:
                continue
            paths = [tuple(direct.edges)]
            # A minority take a plausible detour through another street.
            middle = [edge for edge in through_edges
                      if edge not in direct.edges and edge in reachable(entry) and exit_edge in reachable(edge)]
            for waypoint in rng.sample(middle, min(10, len(middle))):
                a = traci.simulation.findRoute(entry, waypoint, "sedan")
                b = traci.simulation.findRoute(waypoint, exit_edge, "sedan")
                path = a.edges + b.edges[1:]
                distance = a.length + b.length - traci.lane.getLength(vehicle_lanes[waypoint])
                if a.edges and b.edges and direct.length * 1.12 < distance < min(direct.length * 1.6, 2200):
                    physical_edges = {edge.rsplit("-", 1)[0] for edge in path}
                    if len(physical_edges) == len(path):
                        paths.append(path)
                        break
            for index, path in enumerate(paths):
                route_id = f"{origin['name']}.{destination['name']}.{index}"
                traci.route.add(route_id, path)
                parking = "parking" in destination["name"]
                choices.append((route_id, parking, 1 if index == 0 else 0.35))
        if choices:
            routes[origin["name"]] = choices
    if len(routes) < 3:
        raise RuntimeError("The traffic network needs at least three connected entry points.")
    print(f"SUMO: {sum(map(len, routes.values()))} routes from {len(routes)} entry points.", file=sys.stderr)
    return routes


def run(args, scenario=None):
    traci, constants = load_sumo()
    rng = Random(args.seed)
    network_file = HERE / 'qtsc-walk.net.xml'
    network = ET.parse(network_file).getroot()
    command = [
        "sumo", "--net-file", str(network_file),
        "--route-files", str(HERE / "vehicles.rou.xml"),
        "--step-length", str(STEP), "--seed", str(args.seed), "--no-step-log", "true",
        "--time-to-teleport", "-1", "--max-depart-delay", "22",
        # Routing counts waiting at lights and yielding at minor links, not just driving time on roads.
        "--weights.tls-penalty", "1", "--weights.minor-penalty", "4",
    ]
    if scenario:
        command += scenario.extra_args
    traci.start(command)
    routes = {}
    count = 0
    chosen = Counter()
    overlap = 0
    last_departure = {}
    types = {}
    next_departure = 0.0
    variables = (constants.VAR_POSITION, constants.VAR_ANGLE, constants.VAR_SPEED)
    try:
        print(f"SUMO: {close_avoided_roads(traci, network)} lanes closed (avoid_roads.json).", file=sys.stderr)
        routes = prepare_routes(traci, rng, network)
        signals = TrafficSignals(traci, network)
        entries = {p['name']: p['entry'] for p in json.loads((HERE / 'portals.json').read_text()) if p['entry']}
        trips = BuildingTrips(traci, Random(args.seed ^ 0xB11D), {name: entries[name] for name in routes})
        jam = TrafficJam(traci, network, trips.buildings)
        jam.keep_route = trips.fixed
        start_wall = time.monotonic()
        for tick in range(int((WARMUP + args.seconds) / STEP) if args.seconds else sys.maxsize):
            now = tick * STEP
            if now >= next_departure:
                next_departure = now + max(0.45 / jam.rush, rng.expovariate(jam.rush / MEAN_DEPARTURE_GAP))
                if len(types) < MAX_VEHICLES * jam.rush:
                    available = [name for name in routes if now - last_departure.get(name, -9) >= 3]
                    if available:
                        origin = rng.choices(available, [2 if "access" in n or "east" in n else 1
                                                         for n in available])[0]
                        options = routes[origin]
                        route_id, parking, _ = rng.choices(options, [d[2] for d in options])[0]
                        kind = rng.choices(list(TYPES), (0.35, 0.40, 0.25))[0]
                        car_id = str(count)
                        if not trips.add(car_id, origin, kind):
                            traci.vehicle.add(car_id, route_id, typeID=kind, departLane="best",
                                              departSpeed="max", arrivalSpeed="0" if parking else "current")
                        types[car_id] = (kind, now)
                        last_departure[origin] = now
                        chosen[route_id] += 1
                        count += 1

            traci.simulationStep()
            jam.step(tick)
            trips.step()
            if scenario:
                scenario.on_step(traci, now - WARMUP, types)
            for car_id in traci.simulation.getDepartedIDList():
                traci.vehicle.subscribe(car_id, variables)
            for car_id in traci.simulation.getArrivedIDList():
                types.pop(car_id, None)

            records = traci.vehicle.getAllSubscriptionResults()
            if tick % 25 == 0:
                # SUMO can discard an insertion that couldn't fit in the entry lane.
                types = {car_id: value for car_id, value in types.items()
                         if car_id in records or now - value[1] < 30}
            overlap += traci.simulation.getCollidingVehiclesNumber()
            if now >= WARMUP:
                if not args.fast:
                    deadline = start_wall + now - WARMUP
                    time.sleep(max(0, deadline - time.monotonic()))
                vehicles = []
                for car_id, values in records.items():
                    record = types.get(car_id) or (car_id in trips.fixed and (traci.vehicle.getTypeID(car_id), now))
                    if not record:
                        continue
                    kind, _ = record
                    x, y = values[constants.VAR_POSITION]
                    heading = values[constants.VAR_ANGLE]
                    angle = radians(heading)
                    # The SUMO position refers to the front bumper.
                    lon, lat = traci.simulation.convertGeo(
                        x - sin(angle) * LENGTHS[kind] / 2, y - cos(angle) * LENGTHS[kind] / 2,
                    )
                    vehicles.append([car_id, kind, round(lon, 8), round(lat, 8),
                                     round(heading, 1), round(values[constants.VAR_SPEED], 2)])
                data = {"time": round(now - WARMUP, 2), "vehicles": vehicles, **signals.snapshot(), **jam.snapshot(), **trips.snapshot()}
                print(json.dumps(data, separators=(",", ":")), flush=True)
    finally:
        print(f"SUMO: {count} departures scheduled on {len(chosen)} routes; "
              f"{overlap} vehicles involved in collisions.", file=sys.stderr)
        traci.close()


def terminate(_signum, _frame):
    raise KeyboardInterrupt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=SystemRandom().randrange(1, 2**31))
    parser.add_argument("--seconds", type=float, default=0)
    parser.add_argument("--fast", action="store_true")
    signal.signal(signal.SIGTERM, terminate)
    try:
        run(parser.parse_args())
    except (BrokenPipeError, KeyboardInterrupt):
        pass
