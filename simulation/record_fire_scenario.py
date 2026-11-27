"""Record one SUMO run with a fire truck for the pre-built QTSC1 fire scenario.

Runs the normal live traffic (same jam hotspot, closed TMA roads) with a fixed seed, sends a fire truck
with a blue-light device from the south gate to the QTSC1 door, and writes the whole traffic at 1 Hz
plus the truck's route facts. Scenario time 0 = ignition = SUMO time after warm-up.
"""

from argparse import Namespace
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys

import live_traffic

HERE = Path(__file__).resolve().parent
TRAFFIC_FILE = HERE.parent / 'public/fire-sim/qtsc1-fire-traffic.json'
RUN_FILE = HERE / 'fire_truck_run.json'

SEED = 20261127
ALARM_S = 60  # heat detector reaches 57 °C (backend fireHeatC)
CALL_HANDLING_S = 60  # assumed: call taken and truck dispatched
STATION_TO_GATE_S = 420  # assumed (user decision 1a: 6-8 min from a station outside the map)
RECORD_S = 1800
TRUCK_ID = 'fire_truck'
GATE_EDGE = 'R072-1-2-f'  # portals.json south-access
JAM_EDGE = 'R022-1-6-f'  # hotspots.json
_DOOR = next(b for b in json.loads((HERE / 'buildings.json').read_text(encoding='utf-8')) if b['id'] == 'B035')
DOOR_EDGE, DOOR_POS = _DOOR['edge'], _DOOR['pos']


def downsample(lines):
    """Whole-second snapshots with only what the web replay draws (vehicle speed dropped)."""
    snapshots = []
    for line in lines:
        data = json.loads(line)
        if abs(data['time'] - round(data['time'])) > 1e-6:
            continue
        snapshots.append({'time': round(data['time']), 'vehicles': [v[:5] for v in data['vehicles']],
                          'signals': data.get('signals', [])})
    return sorted(snapshots, key=lambda s: s['time'])


def pack_signals(snapshots):
    """Signal heads never move, so store [id, lon, lat, heading, kind] once and one state char per head per snapshot."""
    heads = [h[:5] for h in snapshots[0]['signals']] if snapshots else []
    packed = []
    for snapshot in snapshots:
        if [h[:5] for h in snapshot['signals']] != heads:
            raise ValueError(f"Signal heads changed at t={snapshot['time']}")
        packed.append({**snapshot, 'signals': ''.join(h[5] for h in snapshot['signals'])})
    return heads, packed


class TruckScenario:
    # Sub-lane model so other cars can move aside and form a rescue lane for the blue-light device.
    extra_args = ['--lateral-resolution', '0.8']

    def __init__(self):
        self.insert_at = ALARM_S + CALL_HANDLING_S + STATION_TO_GATE_S
        self.inserted = False
        self.at_gate_s = None
        self.arrival_s = None
        self.facts = {}

    def on_step(self, traci, now, types):
        if not self.inserted and now >= self.insert_at:
            self._insert(traci, now, types)
        if self.inserted and self.at_gate_s is None and TRUCK_ID in traci.simulation.getDepartedIDList():
            self.at_gate_s = round(now, 1)
        if (self.at_gate_s is not None and self.arrival_s is None
                and traci.vehicle.isStopped(TRUCK_ID) and traci.vehicle.getRoadID(TRUCK_ID) == DOOR_EDGE):
            self.arrival_s = round(now, 1)

    def _insert(self, traci, now, types):
        traci.vehicletype.copy('suv', TRUCK_ID)
        traci.vehicletype.setLength(TRUCK_ID, live_traffic.LENGTHS[TRUCK_ID])
        traci.vehicletype.setParameter(TRUCK_ID, 'has.bluelight.device', 'true')
        # The network only allows vClass passenger, so the truck stays passenger (and so obeys closed TMA lanes).
        usual = traci.simulation.findRoute(GATE_EDGE, DOOR_EDGE, TRUCK_ID, routingMode=0)
        live = traci.simulation.findRoute(GATE_EDGE, DOOR_EDGE, TRUCK_ID, routingMode=1)
        if not live.edges:
            raise RuntimeError(f'No route for the fire truck from {GATE_EDGE} to {DOOR_EDGE}.')
        traci.route.add('fire_truck_route', live.edges)
        traci.vehicle.add(TRUCK_ID, 'fire_truck_route', typeID=TRUCK_ID, depart='now',
                          departLane='best', departSpeed='max')
        traci.vehicle.setStop(TRUCK_ID, DOOR_EDGE, pos=DOOR_POS, laneIndex=0, duration=100000)
        # live_traffic keeps insertion times in absolute SUMO time (it drops entries older than 30 s not yet on the road).
        types[TRUCK_ID] = (TRUCK_ID, now + live_traffic.WARMUP)
        self.inserted = True
        self.facts = {
            'usual_edges': list(usual.edges),
            'usual_s': round(sum(traci.edge.getTraveltime(e) for e in usual.edges), 1),
            'truck_edges': list(live.edges),
        }


def main():
    scenario = TruckScenario()
    out = io.StringIO()
    with redirect_stdout(out):
        live_traffic.run(Namespace(seed=SEED, seconds=RECORD_S, fast=True), scenario)
    lines = out.getvalue().splitlines()
    if scenario.at_gate_s is None or scenario.arrival_s is None:
        raise RuntimeError(f'Fire truck did not complete its trip (gate {scenario.at_gate_s}, arrival {scenario.arrival_s}).')
    heads, snapshots = pack_signals(downsample(lines))
    TRAFFIC_FILE.write_text(json.dumps({
        'version': 1, 'dt': 1, 'crosswalks': json.loads(lines[0]).get('crosswalks', []),
        'signalHeads': heads, 'snapshots': snapshots,
    }, separators=(',', ':')))
    facts = scenario.facts
    run = {
        'seed': SEED, 'at_gate_s': scenario.at_gate_s, 'arrival_s': scenario.arrival_s,
        **facts, 'truck_s': round(scenario.arrival_s - scenario.at_gate_s, 1),
        'detour': JAM_EDGE in facts['usual_edges'] and JAM_EDGE not in facts['truck_edges'],
    }
    RUN_FILE.write_text(json.dumps(run, indent=1))
    print(f"fire truck: at gate {run['at_gate_s']} s, arrival {run['arrival_s']} s, detour {run['detour']}; "
          f"traffic file {TRAFFIC_FILE.stat().st_size / 1e6:.1f} MB", file=sys.stderr)


if __name__ == '__main__':
    main()
