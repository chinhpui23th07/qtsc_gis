"""Build public/fire-sim/qtsc1-fire-scenario.json from the spread model and the recorded fire truck run."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import numpy as np

from fire_spread import QTSC1_FLOORS, Params, assumptions, floor_timeline, state_at
from record_fire_scenario import ALARM_S, CALL_HANDLING_S, RUN_FILE, STATION_TO_GATE_S

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / 'public/fire-sim/qtsc1-fire-scenario.json'
FDS_FRAMES = HERE.parent / 'public/fire-sim/qtsc1-f03.json'
TRIS = HERE.parent.parent / 'fds_fire/qtsc1_tris.npz'

SETUP_S = 120  # assumed: hoses laid and crews inside before the attack starts
SMOKE_OUT_S = 40  # must equal SMOKE_OUT_S in src/app/features/fire-sim/services/fire-sim.service.ts
# Slab elevations (m, QTSC1 model frame) of the GLB Int_F.. objects, measured 2026-11-27.
SLABS = {'B1': -2.6, 'F01': 0.8, 'F02': 4.55, 'F03': 8.0, 'F04': 11.5, 'F05': 15.0, 'F06': 18.5,
         'F07': 22.0, 'F08': 25.5, 'F09': 29.0, 'F10': 32.5}
ROOF_Z = 38.38
STATE_TEXT = {'ignited': '{} catches fire', 'fully_involved': '{} fully involved', 'out': '{} fire out'}


def footprint(affine, tris):
    points = tris.reshape(-1, 3)
    points = points[(points[:, 2] >= 0) & (points[:, 2] <= ROOF_Z)]
    (x0, y0), (x1, y1) = points[:, :2].min(0) - 0.5, points[:, :2].max(0) + 0.5
    (a, b, c), (d, e, f) = affine
    return [[round(a * x + b * y + c, 9), round(d * x + e * y + f, 9)]
            for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))]


def check_target(timeline, arrival):
    at = {floor: state_at(changes, arrival) for floor, changes in timeline.items()}
    burning = {'ignited', 'developed', 'fully_involved'}
    ok = (at['F03'] == 'fully_involved' and at['F04'] in burning and at['F05'] in burning
          and all(at[f] == 'smoke' for f in ('F07', 'F08', 'F09', 'F10')))
    if not ok:
        raise ValueError(f'Target outcome (user decision 1a) not met at arrival {arrival} s: {at}')


def build(run, affine, tris, params=Params()):
    dispatch = ALARM_S + CALL_HANDLING_S
    arrival = run['arrival_s']
    attack = arrival + SETUP_S
    timeline = floor_timeline(QTSC1_FLOORS, attack, params)
    check_target(timeline, arrival)
    end = max(t for changes in timeline.values() for t, _ in changes)
    extinguish = end - SMOKE_OUT_S
    if extinguish < attack:
        raise ValueError(f'Smoke would clear before firefighting starts ({extinguish} < {attack}).')

    floors = []
    ids = list(SLABS)
    for floor in QTSC1_FLOORS:
        index = ids.index(floor.id)
        top = SLABS[ids[index + 1]] - 0.3 if index + 1 < len(ids) else ROOF_Z
        floors.append({'id': floor.id, 'label': floor.label, 'use': floor.use, 'z': [SLABS[floor.id], round(top, 2)],
                       'fireLoad': floor.fire_load,
                       'changes': [[round(t, 1), s] for t, s in timeline[floor.id]]})

    events = [
        {'t': 0, 'kind': 'ignition', 'text': 'Fire starts on F03 (storage area)'},
        {'t': ALARM_S, 'kind': 'alarm', 'text': 'Heat detector alarm on F03 (57 °C)'},
        {'t': dispatch, 'kind': 'dispatch', 'text': 'Fire truck dispatched'},
        {'t': run['at_gate_s'], 'kind': 'gate', 'text': 'Fire truck enters QTSC at the south gate'},
        {'t': arrival, 'kind': 'arrival', 'text': 'Fire truck arrives at QTSC1'},
        {'t': attack, 'kind': 'attack', 'text': 'Firefighting starts'},
        {'t': round(end, 1), 'kind': 'out', 'text': 'All fires out'},
    ]
    if run['detour']:
        events.append({'t': run['at_gate_s'], 'kind': 'detour', 'text': 'Truck avoids the jam on Đường số 2'})
    for floor in floors:
        for t, state in floor['changes']:
            burned = any(s == 'ignited' for _, s in floor['changes'])
            if state in STATE_TEXT and burned and not (floor['id'] == 'F03' and state == 'ignited'):
                events.append({'t': t, 'kind': 'floor', 'text': STATE_TEXT[state].format(floor['id'])})
    events.sort(key=lambda e: e['t'])

    return {
        'version': 1,
        'meta': {
            'buildingId': 'B035', 'ignitionFloor': 'F03',
            'generatedAt': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'ring': footprint(affine, tris),
            'assumptions': assumptions(params) + [
                {'key': 'call_handling_s', 'value': CALL_HANDLING_S, 'unit': 's', 'note': 'alarm to truck dispatch'},
                {'key': 'station_to_gate_s', 'value': STATION_TO_GATE_S, 'unit': 's',
                 'note': 'drive from a fire station outside the map to the QTSC south gate'},
                {'key': 'setup_s', 'value': SETUP_S, 'unit': 's', 'note': 'truck arrival to the start of firefighting'},
            ],
        },
        'floors': floors,
        'truck': {'dispatchS': dispatch, 'atGateS': run['at_gate_s'], 'arrivalS': arrival, 'attackS': attack,
                  'extinguishS': round(extinguish, 1), 'endS': round(end, 1), 'usualRouteS': run['usual_s'],
                  'truckRouteS': run['truck_s'], 'detour': run['detour']},
        'events': events,
        'trafficUrl': 'fire-sim/qtsc1-fire-traffic.json',
    }


def main():
    run = json.loads(RUN_FILE.read_text())
    affine = json.loads(FDS_FRAMES.read_text())['meta']['local_to_lonlat_affine']
    data = np.load(TRIS)
    # Floors are the main block; canopies and cladding stick out several metres beyond it.
    main_block = list(data['obj_names']).index('Main_Block')
    scenario = build(run, affine, data['tris'][data['obj_ids'] == main_block])
    OUT.write_text(json.dumps(scenario, ensure_ascii=False, separators=(',', ':')))
    truck = scenario['truck']
    print(f"scenario: arrival {truck['arrivalS']} s, attack {truck['attackS']} s, extinguish {truck['extinguishS']} s, "
          f"end {truck['endS']} s -> {OUT}", file=sys.stderr)


if __name__ == '__main__':
    main()
