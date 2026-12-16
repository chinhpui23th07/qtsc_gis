"""English goal decomposition. Propose criteria without running GIS tools."""

import re
from datetime import datetime, timedelta

from geospatial_ai.schemas.geo_intent import Clarification, GeoIntentSchema, IntentField
from geospatial_ai.schemas.goal import GoalDecomposition, MetricOption

from .intent import clarify, next_question

SHADE_DATA = (
    "Sidewalk polygons",
    "Existing and proposed canopy geometry at the evaluation date",
    "Building footprints and heights",
    "Sun position at the site and evaluation time",
)
WALKING = (
    MetricOption(
        key="shaded_area", label="Shaded sidewalk area", unit="m²",
        direction="maximize", time_basis="instant", required_data=SHADE_DATA,
        definition="Additional shaded sidewalk area relative to existing shade at one time. Count overlapping shadows once.",
    ),
    MetricOption(
        key="shaded_person_minutes", label="Shaded person-minutes", unit="person-minutes",
        direction="maximize", time_basis="interval",
        required_data=SHADE_DATA + ("Pedestrian occupancy by sidewalk segment and time interval",),
        definition="Additional time pedestrians spend in shade compared with current conditions over the same period.",
    ),
)
CHARGING = (
    MetricOption(
        key="people_served", label="People within the travel-time limit", unit="people",
        direction="maximize", time_basis="static",
        required_data=("Population by origin", "Travel network", "Candidate charging sites", "Travel-time limit"),
        definition="Count each resident who can reach at least one station within the agreed limit once.",
    ),
    MetricOption(
        key="charging_demand", label="Charging demand served", unit="sessions",
        direction="maximize", time_basis="interval",
        required_data=("Charging requests by location and time", "Station capacity and availability"),
        definition="Count charging sessions that the stations can accommodate over the selected period.",
    ),
)
COST = MetricOption(
    key="construction_cost", label="Construction cost", unit="project currency",
    direction="minimize", time_basis="static",
    required_data=("Site work quantities", "Unit prices with currency and price date"),
    definition="Compare upfront construction costs on the same price basis.",
)
CHARGER_TRADEOFF = (
    COST,
    MetricOption(
        key="vehicles_served", label="Vehicles served", unit="vehicles",
        direction="maximize", time_basis="interval",
        required_data=("Vehicle arrivals and dwell times", "Charger capacity and availability"),
        definition="Count distinct vehicles that can charge during the selected period.",
    ),
)
PARKING = (
    COST,
    MetricOption(
        key="staff_served", label="Number of employees served", unit="people",
        direction="maximize", time_basis="interval",
        required_data=("Staff parking demand by shift", "Parking capacity", "Walking network", "Access limit"),
        definition="Count distinct employees who can use an accessible space during the chosen shifts.",
    ),
)

# Only explicit metric expressions can be treated as a choice.
ALIASES = {
    "shaded_area": r"(?:additional )?shaded sidewalk area|sidewalk area in shade",
    "shaded_person_minutes": r"shaded person[- ]minutes|person[- ]minutes (?:in|of) shade",
    "people_served": r"people within the travel-time limit|residents within the travel-time limit",
    "charging_demand": r"charging demand served|charging sessions served",
    "vehicles_served": r"vehicles served|cars served|number of vehicles served",
    "construction_cost": r"construction costs?",
    "staff_served": r"number of (?:employees|staff) served",
}


def _options(request: str) -> tuple[MetricOption, ...]:
    def mentions(pattern: str) -> bool:
        return bool(re.search(pattern, request, re.I))

    if mentions(r"\b(?:charging stations?|ev chargers?)\b"):
        if mentions(r"\bcosts?\b") and mentions(r"\b(?:cars|vehicles)\b"):
            return CHARGER_TRADEOFF
        if mentions(r"\b(?:access|serve|serving|served|reach|demand|coverage)\b"):
            return CHARGING
        return ()
    if mentions(r"\b(?:parking lot|parking site|car park)") and mentions(r"\bbalance\b"):
        return PARKING
    if mentions(r"walking experience|walking comfort|pedestrian comfort|walking more pleasant|"
                r"improve walking\b(?! (?:speed|time|distance))|shaded sidewalk area|"
                r"shaded person[- ]minutes|person[- ]minutes (?:in|of) shade"):
        return WALKING
    return ()


def _matches(text: str, options: tuple[MetricOption, ...]) -> dict[str, str]:
    found = {}
    for option in options:
        pattern = rf"(?<!\w)(?:{option.key}|{ALIASES[option.key]})(?!\w)"
        if hit := re.search(pattern, text, re.I):
            found[option.key] = hit[0]
    return found


def _uncertain(text: str) -> bool:
    return bool(re.search(r"\b(?:not|avoid|instead of|either|both|exclude|ignore|don't|or|"
                          r"maybe|perhaps|unsure|rather than|whether|should we measure)\b", text, re.I))


# Match a dated local instant or same-day interval. Keep the exact wording.
_CLOCK = r"(?:noon|midnight|(?:[01]?\d|2[0-3]):[0-5]\d|(?:1[0-2]|0?[1-9]) ?[ap]m)"
_DATE = r"(?:\d{4}-\d{2}-\d{2}|[A-Za-z]+ \d{1,2},? \d{4}|\d{1,2} [A-Za-z]+ \d{4})"
_PERIOD = re.compile(
    rf"\b(?:at |from |between )?(?P<start>{_CLOCK})(?:(?: to | and |[-–])(?P<end>{_CLOCK}))?"
    rf" on (?P<date>{_DATE})\b", re.I,
)


def _minutes(clock: str) -> int:
    value = clock.lower().replace(" ", "")
    if value in ("noon", "midnight"):
        return 720 if value == "noon" else 0
    if ":" in value:
        hour, minute = value.split(":")
        return int(hour) * 60 + int(minute)
    return (int(value[:-2]) % 12 + 12 * (value.endswith("pm"))) * 60


def parse_goal_period(text: str, basis: str) -> tuple[str, datetime, datetime | None] | None:
    """Keep the quote and local bounds together until the project supplies a time zone."""
    hits = list(_PERIOD.finditer(text))
    if len(hits) != 1:
        return None
    hit = hits[0]
    day = hit["date"].replace(",", "")
    for fmt in ("%Y-%m-%d", "%B %d %Y", "%d %B %Y", "%b %d %Y", "%d %b %Y"):
        try:
            date = datetime.strptime(day, fmt)
            break
        except ValueError:
            continue
    else:
        return None
    start = date + timedelta(minutes=_minutes(hit["start"]))
    if basis == "instant" and not hit["end"]:
        return hit[0], start, None
    if basis == "interval" and hit["end"]:
        end = date + timedelta(minutes=_minutes(hit["end"]))
        if start < end:
            return hit[0], start, end
    return None


def _period(text: str, basis: str) -> str | None:
    parsed = parse_goal_period(text, basis)
    return parsed[0] if parsed else None


def decompose_goal(intent: GeoIntentSchema) -> GoalDecomposition:
    """Keep the source intent immutable. Never put a suggested value in stated fields."""
    request = intent.utterance
    options = _options(request)
    if not options:
        return GoalDecomposition(intent=intent, options=())

    stated = intent.stated.model_dump()
    pending = {c.field: c for c in intent.clarifications}
    hits = _matches(request, options)
    priority = len(hits) > 1 or "priorities" in pending or bool(
        re.search(r"\bbalance\b|\b(?:and|while)\s+(?:also\s+)?(?:minimi[sz]e|maximi[sz]e|reduce|increase)\b",
                  request, re.I)
    )
    key = quote = None
    objective = re.search(
        r"\b(?:maximi[sz]e|minimi[sz]e|increase|greatest gain|measure|prioriti[sz]e|"
        r"optimi[sz]e|use|calculate|compare)\b", request, re.I,
    )
    if len(hits) == 1 and objective and not priority and not _uncertain(request):
        key, quote = next(iter(hits.items()))
    if key:
        pending.pop("metric", None)
        stated["metric"] = quote
    else:
        field = "priorities" if priority else "metric"
        if priority:
            pending.pop("metric", None)
        pending.setdefault(field, Clarification(field=field, reason="ambiguous" if hits else "missing"))

    base = _replace(intent, stated, list(pending.values()))
    return _with_time(GoalDecomposition(
        intent=base, options=options, primary_metric=key, selected_quote=quote,
    ))


def _replace(intent: GeoIntentSchema, fields: dict, pending: list[Clarification]) -> GeoIntentSchema:
    return GeoIntentSchema(utterance=intent.utterance, task=intent.task,
                           stated=fields, clarifications=pending)


def _with_time(goal: GoalDecomposition) -> GoalDecomposition:
    metric = goal.selected
    if not metric or metric.time_basis == "static":
        return goal
    intent = goal.intent
    fields = intent.stated.model_dump()
    pending = [c for c in intent.clarifications if c.field != "time_window"]
    period = _period(intent.utterance, metric.time_basis)
    if period:
        fields["time_window"] = period
    else:
        reason = "ambiguous" if fields["time_window"] else "missing"
        pending.append(Clarification(field="time_window", reason=reason))
    return goal.model_copy(update={"intent": _replace(intent, fields, pending)})


def goal_question(goal: GoalDecomposition) -> str | None:
    if not goal.options or not goal.intent.clarifications:
        return next_question(goal.intent)
    field = goal.intent.clarifications[0].field
    if field in ("metric", "priorities") and not goal.selected:
        choices = " or ".join(m.label.lower() for m in goal.options)
        prefix = "The priorities conflict. " if goal.intent.clarifications[0].reason == "conflict" else ""
        return f"{prefix}Should I prioritize {choices}?"
    if field == "time_window" and goal.selected:
        if goal.selected.time_basis == "instant":
            return "What local date and time should I use, for example noon on June 1, 2030?"
        return "What local time range and date should I use, for example 11:00 to 14:00 on June 1, 2030?"
    return next_question(goal.intent)


def answer_goal(goal: GoalDecomposition, field: IntentField, answer: str) -> GoalDecomposition:
    """Resolve an explicit field without replacing independent task and scope decisions."""
    answer = answer.strip()
    if not goal.options:
        return GoalDecomposition(intent=clarify(goal.intent, field, answer), options=())
    key, quote = goal.primary_metric, goal.selected_quote
    if field in ("metric", "priorities") and not key:
        hits = _matches(answer, goal.options)
        if len(hits) != 1 or _uncertain(answer):
            raise ValueError("Select exactly one of the offered measures as the primary objective.")
        key, quote = next(iter(hits.items()))
    if field == "time_window" and goal.selected and goal.selected.time_basis != "static":
        if not _period(answer, goal.selected.time_basis):
            raise ValueError("Specify one valid date and the requested local time or interval.")
    intent = clarify(goal.intent, field, answer)
    if field == "priorities" and quote:
        values = intent.stated.model_dump()
        values["metric"] = quote
        intent = _replace(intent, values, intent.clarifications)
    updated = GoalDecomposition(
        intent=intent, options=goal.options, primary_metric=key, selected_quote=quote,
    )
    return _with_time(updated) if field in ("metric", "priorities") else updated
