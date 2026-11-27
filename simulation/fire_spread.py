"""Rule-based fire spread between the floors of QTSC1 (offline, for the pre-built fire scenario).

Every number here is an assumption, not a measurement; `assumptions()` lists them with their source
so the scenario file and the web legend can show them.
"""

from dataclasses import dataclass, field, fields
from math import sqrt

STATES = ("normal", "smoke", "ignited", "developed", "fully_involved", "extinguishing", "out")
BURNING = ("ignited", "developed", "fully_involved")


@dataclass(frozen=True)
class Floor:
    id: str
    label: str
    level: int
    use: str  # ignition | office | atrium | lobby | basement
    fire_load: float  # MJ/m²


# Uses come from the QTSC1 GLB object names; fire loads are Eurocode EN 1991-1-2 (Annex E) means.
QTSC1_FLOORS = [
    Floor("B1", "Basement", -1, "basement", 0),
    Floor("F01", "Floor 1 (lobby)", 1, "lobby", 100),
    Floor("F02", "Floor 2 (offices)", 2, "office", 420),
    Floor("F03", "Floor 3 (offices + storage)", 3, "ignition", 1500),
    Floor("F04", "Floor 4 (offices)", 4, "office", 420),
    Floor("F05", "Floor 5 (offices)", 5, "office", 420),
    Floor("F06", "Floor 6 (offices)", 6, "office", 420),
    Floor("F07", "Floor 7 (atrium gallery)", 7, "atrium", 300),
    Floor("F08", "Floor 8 (atrium gallery)", 8, "atrium", 300),
    Floor("F09", "Floor 9 (atrium gallery)", 9, "atrium", 300),
    Floor("F10", "Floor 10 (atrium gallery)", 10, "atrium", 300),
]

NOTES = {
    "alpha": "t-squared fire growth coefficient (NFPA 72: ultra-fast 0.19, fast 0.047, slow 0.003 kW/s²)",
    "developed_kw": "heat release at which a floor counts as a developed fire",
    "flashover_kw": "heat release at which a floor counts as fully involved (flashover)",
    "vertical_delay_s": "delay for flames to leap from a fully involved floor to the one above through windows",
    "atrium_delay_factor": "the open atrium shaft shortens the vertical delay by this factor",
    "smoke_lead_s": "smoke reaches the floor above this long after the floor below is developed",
    "atrium_smoke_s": "smoke fills the atrium galleries this long after the fire floor is developed",
    "extinguish_base_s": "minimum time to put out one burning floor",
    "extinguish_s_per_mj": "extra extinguishing time per MJ/m² of fire load",
    "extinguish_stagger_s": "fire crews start on the next floor this long after the previous one",
}
UNITS = {"alpha": "kW/s²", "atrium_delay_factor": "×", "extinguish_s_per_mj": "s per MJ/m²",
         "developed_kw": "kW", "flashover_kw": "kW"}


@dataclass(frozen=True)
class Params:
    alpha: dict = field(default_factory=lambda: {"ignition": 0.19, "office": 0.047, "atrium": 0.047, "lobby": 0.003})
    developed_kw: float = 1000
    flashover_kw: float = 3000
    vertical_delay_s: float = 90
    atrium_delay_factor: float = 0.5
    smoke_lead_s: float = 60
    atrium_smoke_s: float = 120
    extinguish_base_s: float = 120
    extinguish_s_per_mj: float = 0.2
    extinguish_stagger_s: float = 30


def floor_timeline(floors, attack_s, p=Params()):
    """State changes [(t, state), …] per floor id; floors without changes stay normal."""
    by_level = sorted(floors, key=lambda f: f.level)
    ignition = next(f for f in by_level if f.use == "ignition")
    growth = {}  # id -> (ignited, developed, fully_involved)
    below_full = None
    for floor in (f for f in by_level if f.level >= ignition.level):
        if floor is ignition:
            start = 0.0
        else:
            delay = p.vertical_delay_s * (p.atrium_delay_factor if floor.use == "atrium" else 1)
            start = below_full + delay
        if start >= attack_s:
            break
        alpha = p.alpha[floor.use]
        growth[floor.id] = (start, start + sqrt(p.developed_kw / alpha), start + sqrt(p.flashover_kw / alpha))
        below_full = growth[floor.id][2]

    developed_at = {f.level: growth[f.id][1] for f in by_level if f.id in growth}
    changes = {f.id: [] for f in floors}
    for floor in (f for f in by_level if f.level > ignition.level):
        smoke = (developed_at[ignition.level] + p.atrium_smoke_s if floor.use == "atrium"
                 else developed_at.get(floor.level - 1, float("inf")) + p.smoke_lead_s)
        if floor.use == "atrium" and floor.level - 1 in developed_at:
            smoke = min(smoke, developed_at[floor.level - 1] + p.smoke_lead_s)
        if smoke < min(attack_s, growth.get(floor.id, (float("inf"),))[0]):
            changes[floor.id].append((smoke, "smoke"))

    def involvement(floor):
        return sum(t <= attack_s for t in growth[floor.id])

    burning = sorted((f for f in by_level if f.id in growth), key=lambda f: (-involvement(f), f.level))
    last_out = attack_s
    for k, floor in enumerate(burning):
        fight = attack_s + k * p.extinguish_stagger_s
        out = fight + p.extinguish_base_s + p.extinguish_s_per_mj * floor.fire_load
        changes[floor.id] += [(t, s) for t, s in zip(growth[floor.id], BURNING) if t < fight]
        changes[floor.id] += [(fight, "extinguishing"), (out, "out")]
        last_out = max(last_out, out)
    for floor in floors:
        if changes[floor.id] and changes[floor.id][-1][1] == "smoke":
            changes[floor.id].append((last_out, "out"))
    return changes


def state_at(changes, t):
    state = "normal"
    for time, next_state in changes:
        if time > t:
            break
        state = next_state
    return state


def assumptions(p):
    items = []
    for f in fields(Params):
        value = getattr(p, f.name)
        if isinstance(value, dict):
            items += [{"key": f"{f.name}.{k}", "value": v, "unit": UNITS[f.name], "note": NOTES[f.name]}
                      for k, v in value.items()]
        else:
            items.append({"key": f.name, "value": value, "unit": UNITS.get(f.name, "s"), "note": NOTES[f.name]})
    items += [{"key": f"fire_load.{f.id}", "value": f.fire_load, "unit": "MJ/m²",
               "note": f"{f.label}: Eurocode EN 1991-1-2 mean fire load for this use"} for f in QTSC1_FLOORS]
    return items
