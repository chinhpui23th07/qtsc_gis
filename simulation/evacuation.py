"""Rule-based evacuation of QTSC1 during the pre-built fire (offline). Every number is an assumption."""

from dataclasses import dataclass, field, fields
from math import hypot
import random

from fire_spread import QTSC1_FLOORS
from floor_plans import F01_EXITS

FLOORS = {f.id: f for f in QTSC1_FLOORS}
IGNITION = next(f for f in QTSC1_FLOORS if f.use == 'ignition')
END_S = 3600

NOTES = {
    'density_m2': 'floor area per person during working hours (QCVN 06 office occupant load, assumed)',
    'lobby_people': 'visitors and staff in the ground-floor lobby',
    'basement_people': 'people in the basement car park',
    'alarm_s': 'heat detector alarm (Part 1)',
    'premove_fire_floor_s': 'time after the alarm before people on the fire floor start moving',
    'premove_adjacent_s': 'same, floors directly above and below the fire',
    'premove_other_s': 'same, all other floors',
    'premove_jitter_s': 'each person starts up to this much earlier or later',
    'walk_m_s': 'walking speed on a floor (SFPE handbook)',
    'stair_flow_p_s': 'people per second through one stair door / landing (1.1 p/s/m x 1.2 m, SFPE)',
    'storey_s': 'time to walk down one storey of stairs',
    'smoke_near_stair_s': 'the stair nearer the fire fills with smoke above the fire floor this long after flashover',
    'smoke_far_stair_s': 'same, the other stair',
    'rescue_every_s': 'fire crews bring one trapped person out every this many seconds after firefighting starts',
    'seed': 'random seed for where people sit and when they react',
}
UNITS = {'density_m2': 'm²/person', 'lobby_people': 'people', 'basement_people': 'people', 'walk_m_s': 'm/s',
         'stair_flow_p_s': 'people/s', 'seed': ''}


@dataclass(frozen=True)
class EvacParams:
    density_m2: dict = field(default_factory=lambda: {'office': 10, 'atrium': 12, 'ignition': 10})
    lobby_people: int = 60
    basement_people: int = 10
    alarm_s: float = 60
    premove_fire_floor_s: float = 30
    premove_adjacent_s: float = 60
    premove_other_s: float = 120
    premove_jitter_s: float = 30
    walk_m_s: float = 1.2
    stair_flow_p_s: float = 1.3
    storey_s: float = 12
    smoke_near_stair_s: float = 120
    smoke_far_stair_s: float = 300
    rescue_every_s: float = 20
    seed: int = 20261127


@dataclass
class Person:
    floor: str
    x: float
    y: float
    stair: str | None = None
    start_s: float = 0.0
    door_s: float | None = None
    leave_s: float | None = None
    out_s: float | None = None
    trapped: bool = False
    trap_s: float | None = None


def _bbox(segments):
    xs = [v for s in segments for v in (s[0], s[2])]
    ys = [v for s in segments for v in (s[1], s[3])]
    return min(xs), min(ys), max(xs), max(ys)


def inside(segments, x, y):
    """Point in the floor outline (even-odd rule on a ray towards +x)."""
    crossings = 0
    for x0, y0, x1, y1 in segments:
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            crossings += 1
    return crossings % 2 == 1


def on_floor(triangles, x, y):
    """Point lies on one of the floor's 2D triangles."""
    a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    def side(p, q):
        return (q[:, 0] - p[:, 0]) * (y - p[:, 1]) - (q[:, 1] - p[:, 1]) * (x - p[:, 0])
    s1, s2, s3 = side(a, b), side(b, c), side(c, a)
    return bool((((s1 >= 0) & (s2 >= 0) & (s3 >= 0)) | ((s1 <= 0) & (s2 <= 0) & (s3 <= 0))).any())


def _stairs(plan):
    return {c.id: c for c in plan['cores'] if c.id in ('W', 'E')}


def occupants(plans, p):
    rng = random.Random(p.seed)
    people = []
    for floor_id, plan in plans.items():
        use = FLOORS[floor_id].use
        x0, y0, x1, y1 = _bbox(plan['outline'])
        cores = [c.bbox for c in plan['cores']]
        if use == 'lobby':
            count = p.lobby_people
        elif use == 'basement':
            count = p.basement_people
        else:
            free = (x1 - x0) * (y1 - y0) - sum((c[2] - c[0]) * (c[3] - c[1]) for c in cores)
            count = round(free / p.density_m2[use])
        while count:
            x, y = round(rng.uniform(x0 + 1, x1 - 1), 1), round(rng.uniform(y0 + 1, y1 - 1), 1)  # round before testing
            walkable = on_floor(plan['floor'], x, y) if 'floor' in plan else inside(plan['outline'], x, y)
            if any(c[0] <= x <= c[2] and c[1] <= y <= c[3] for c in cores) or not walkable:
                continue
            people.append(Person(floor_id, x, y))
            count -= 1
    return people


def _first(changes, states):
    return next((t for t, s in changes if s in states), None)


def stair_smoke(fire_changes, plans, p, fire_xy=(0.0, 12.0)):
    flashover = _first(fire_changes[IGNITION.id], ('fully_involved',))
    smoke = {'W': {}, 'E': {}}
    for floor_id, plan in plans.items():
        stairs = _stairs(plan)
        if FLOORS[floor_id].level <= IGNITION.level or flashover is None:
            for s in smoke.values():
                s[floor_id] = None
            continue
        near = min(stairs, key=lambda k: (hypot(stairs[k].door[0] - fire_xy[0], stairs[k].door[1] - fire_xy[1]), k != 'W'))
        for k in stairs:
            smoke[k][floor_id] = flashover + (p.smoke_near_stair_s if k == near else p.smoke_far_stair_s)
    return smoke


def _premove(floor_id, p):
    gap = abs(FLOORS[floor_id].level - IGNITION.level)
    return p.premove_fire_floor_s if gap == 0 else p.premove_adjacent_s if gap == 1 else p.premove_other_s


def evacuate(people, plans, fire_changes, attack_s, p, end_s=None):
    """end_s: all fires out (Part 1); anyone still trapped then walks out by the stairs."""
    rng = random.Random(p.seed ^ 0xE7AC)
    smoke = stair_smoke(fire_changes, plans, p)
    # A floor becomes untenable when it catches fire; the fire floor itself only at flashover.
    untenable = {f: _first(fire_changes.get(f, []), ('fully_involved',) if f == IGNITION.id else ('ignited', 'developed', 'fully_involved'))
                 for f in plans}
    in_stair = {}  # (stair, landing) -> [(ready time, person index)] coming down from above
    walking = {}  # person index -> (stair, arrival time)
    queues = {}  # (floor, stair) -> [person index] in arrival order

    def smoked(stair, floor, t):
        start = smoke[stair].get(floor)
        return start is not None and start <= t

    def dist(person, point):
        return abs(person.x - point[0]) + abs(person.y - point[1])

    for i, person in enumerate(people):
        person.start_s = round(max(p.alarm_s, p.alarm_s + _premove(person.floor, p)
                                   + rng.uniform(-p.premove_jitter_s, p.premove_jitter_s)), 1)
        if FLOORS[person.floor].use == 'lobby':
            exit_point = min(F01_EXITS, key=lambda e: dist(person, (e['x'], e['y'])))
            person.door_s = person.leave_s = person.out_s = round(person.start_s + dist(person, (exit_point['x'], exit_point['y'])) / p.walk_m_s, 1)

    def choose(i, t, here):
        person = people[i]
        stairs = _stairs(plans[person.floor])
        options = sorted(stairs, key=lambda k: abs(here[0] - stairs[k].door[0]) + abs(here[1] - stairs[k].door[1]))
        for k in options:
            arrive = t + (abs(here[0] - stairs[k].door[0]) + abs(here[1] - stairs[k].door[1])) / p.walk_m_s
            if not smoked(k, person.floor, arrive):
                walking[i] = (k, arrive)
                person.stair = k
                return
        walking.pop(i, None)
        trap(i, t)

    def trap(i, t):
        person = people[i]
        if not person.trapped and person.leave_s is None:
            person.trapped, person.trap_s = True, round(t, 1)

    pending = sorted((i for i, person in enumerate(people) if person.out_s is None), key=lambda i: people[i].start_s)
    order = sorted(plans, key=lambda f: -FLOORS[f].level)  # top first, so a person moves at most one landing per step
    for t in range(END_S + 1):
        while pending and people[pending[0]].start_s <= t:
            i = pending.pop(0)
            choose(i, people[i].start_s, (people[i].x, people[i].y))
        for i, (stair, arrive) in list(walking.items()):
            if arrive > t:
                continue
            person = people[i]
            del walking[i]
            if smoked(stair, person.floor, arrive):
                choose(i, arrive, _stairs(plans[person.floor])[stair].door)
                continue
            person.door_s = round(arrive, 1)
            queues.setdefault((person.floor, stair), []).append(i)
        # Untenable floors and smoke-logged stairs trap whoever has not left yet.
        for floor in plans:
            fire_t = untenable[floor]
            both = all(smoked(k, floor, t) for k in _stairs(plans[floor]))
            if (fire_t is not None and fire_t <= t) or both:
                for i, person in enumerate(people):
                    if person.floor == floor and person.leave_s is None and person.out_s is None and person.start_s <= t:
                        walking.pop(i, None)
                        trap(i, fire_t if fire_t is not None and fire_t <= t else t)
                for k in ('W', 'E'):
                    queues[(floor, k)] = [i for i in queues.get((floor, k), []) if not people[i].trapped]
        # Each landing lets stair_flow_p_s people per second pass, alternating between people coming down
        # from above and people entering from that floor's door (a fair merge, roughly half each per SFPE).
        allowance = int(p.stair_flow_p_s * (t + 1)) - int(p.stair_flow_p_s * t)
        for floor in order:
            level = FLOORS[floor].level
            for k in ('W', 'E'):
                queue = queues.get((floor, k), [])
                if level < 1:  # basement: a few people walk up one storey, no merge
                    for i in queue:
                        people[i].leave_s = float(t)
                        people[i].out_s = round(t + p.storey_s, 1)
                    queue.clear()
                    continue
                if queue and smoked(k, floor, t):
                    for i in list(queue):
                        choose(i, t, _stairs(plans[floor])[k].door)
                    queue.clear()
                above = in_stair.setdefault((k, level), [])
                for n in range(allowance):
                    ready = bool(above) and above[0][0] <= t
                    door_turn = (t + level + n) % 2 == 0
                    if queue and (door_turn or not ready):
                        i = queue.pop(0)
                        people[i].leave_s = float(t)
                    elif ready:
                        i = above.pop(0)[1]
                    else:
                        break
                    if level == 1:
                        people[i].out_s = float(t)
                    else:
                        in_stair.setdefault((k, level - 1), []).append((t + p.storey_s, i))

    # Rescue: one trapped person per interval from the attack, nearest the fire first, lower floors first.
    trapped = sorted((person for person in people if person.trapped),
                     key=lambda q: (abs(FLOORS[q.floor].level - IGNITION.level), FLOORS[q.floor].level, q.trap_s))
    t = attack_s
    stop = min(END_S, end_s if end_s is not None else END_S)
    while trapped and t + p.rescue_every_s <= stop:
        t += p.rescue_every_s
        ready = next((q for q in trapped if q.trap_s <= t), None)
        if ready:
            ready.out_s = round(t, 1)
            trapped.remove(ready)
    if end_s is not None:
        # Fire out and smoke clearing: the rest walk down both stairs at the stair flow.
        for rank, q in enumerate(sorted(trapped, key=lambda q: (FLOORS[q.floor].level, q.trap_s))):
            storeys = max(1, FLOORS[q.floor].level - 1)
            q.out_s = round(end_s + rank / (2 * p.stair_flow_p_s) + storeys * p.storey_s, 1)
    return people


def assumptions(p):
    items = []
    for f in fields(EvacParams):
        value = getattr(p, f.name)
        if isinstance(value, dict):
            items += [{'key': f'{f.name}.{k}', 'value': v, 'unit': UNITS[f.name], 'note': NOTES[f.name]} for k, v in value.items()]
        else:
            items.append({'key': f.name, 'value': value, 'unit': UNITS.get(f.name, 's'), 'note': NOTES[f.name]})
    return items
