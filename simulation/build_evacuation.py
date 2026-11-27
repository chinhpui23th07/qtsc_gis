"""Build public/fire-sim/qtsc1-evacuation.json: floor plans + rule-based evacuation on Part 1's fire timeline."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import numpy as np

from evacuation import FLOORS, EvacParams, assumptions, evacuate, occupants, stair_smoke
from floor_plans import F01_EXITS, floor_plans

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / 'public/fire-sim/qtsc1-evacuation.json'
SCENARIO = HERE.parent / 'public/fire-sim/qtsc1-fire-scenario.json'
TRIS = HERE.parent.parent / 'fds_fire/qtsc1_tris.npz'


def _r(value):
    return None if value is None else round(value, 1)


def build(plans, scenario, p=EvacParams()):
    fire = {f['id']: [tuple(c) for c in f['changes']] for f in scenario['floors']}
    truck = scenario['truck']
    people = evacuate(occupants(plans, p), plans, fire, truck['attackS'], p, end_s=truck['endS'])
    smoke = stair_smoke(fire, plans, p)
    index = {floor: i for i, floor in enumerate(plans)}
    floors = []
    for floor, plan in plans.items():
        entry = {
            'id': floor, 'label': FLOORS[floor].label,
            'outline': [[_r(v) for v in s] for s in plan['outline']],
            'walls': [[_r(v) for v in s] for s in plan['walls']],
            'cores': [{'id': c.id, 'bbox': [_r(v) for v in c.bbox], 'door': [_r(v) for v in c.door]} for c in plan['cores']],
            'occupants': sum(1 for q in people if q.floor == floor),
        }
        if FLOORS[floor].use == 'lobby':
            entry['exits'] = F01_EXITS
        floors.append(entry)
    rows = [[index[q.floor], q.x, q.y, q.stair or '', _r(q.start_s), _r(q.door_s), _r(q.leave_s), _r(q.out_s),
             int(q.trapped), _r(q.trap_s)] for q in people]
    trapped_peak = max((sum(1 for q in people if q.trapped and q.trap_s <= t and (q.out_s is None or q.out_s > t))
                        for t in range(0, 3601, 10)), default=0)
    return {
        'version': 1,
        'meta': {'generatedAt': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'assumptions': assumptions(p),
                 'totals': {'people': len(people), 'trappedPeak': trapped_peak,
                            'allOutS': max((q.out_s for q in people if q.out_s is not None), default=None)}},
        'floors': floors,
        'stairs': [{'id': k, 'smokeFrom': {f: _r(v) for f, v in smoke[k].items()}} for k in ('W', 'E')],
        'people': rows,
    }


def main():
    data = build(floor_plans(np.load(TRIS)), json.loads(SCENARIO.read_text()))
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
    totals = data['meta']['totals']
    print(f"evacuation: {totals['people']} people, trapped peak {totals['trappedPeak']}, all out {totals['allOutS']} s, "
          f"{OUT.stat().st_size / 1e6:.2f} MB -> {OUT}", file=sys.stderr)


if __name__ == '__main__':
    main()
