"""English GIS phrases and source-preserving slot extraction."""

import re

from geospatial_ai.schemas.geo_intent import Count, StatedIntent

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
NUMBERS = {word: i for i, word in enumerate(ONES)}
for i, tens in enumerate(TENS, 2):
    NUMBERS[tens] = 10 * i
    for j, word in enumerate(ONES[1:10], 1):
        NUMBERS[f"{tens} {word}"] = 10 * i + j
NUMBERS.update({"one hundred": 100, "a hundred": 100})
NUMBER = r"(?:\d{1,9}|" + "|".join(sorted(NUMBERS, key=len, reverse=True)).replace(" ", "[- ]") + ")"
ENTITY = (
    r"utility poles?|power poles?|pole (?:footing|foundation)s?|poles?|electricity poles?|"
    r"charging stations?|EV chargers?|bus stops?|tree planting sites?|trees?|benches|bench locations?|"
    r"parking lots?|car parks?|building[s]?(?: [A-Z]\d+)?|sidewalk(?: segments?)?s?|water (?:pipes?|mains?)|"
    r"streetlights?|street segments?|street[s]?|road (?:sections?|segments?)|roads?|parcels?|plots?|"
    r"(?:water|drinking) fountains?|parks?|stores?|warehouses?|maintenance (?:teams|crews)|"
    r"(?:fiber |cable )?routes?|bus stations?|restaurants?|amenities|facilities|work area|"
    r"paths?|cables?|driveways?|violations?|findings?|sites?|permeable (?:land|surface area)"
)
ACTION = (
    r"find|list|show|identify|compare|explain|check|evaluate|assess|analyze|score|rate|flag|"
    r"install|plant|planting|relocate|move|build|widen|widening|place|add|adding|create|draw|"
    r"choose|pick|select|locate|assign|allocate|rank|group|open|measure|reroute|optimize|"
    r"minimize|maximize|plan(?! view)|put|save|replace|raise|design"
)
TIME = (
    r"(?:at )?(?:noon|\d{1,2}(?::\d{2}| ?[ap]m))(?: on [\w ]+(?:,)? \d{4})?|"
    r"(?:Q[1-4]|(?:first|second|third|fourth) quarter of) \d{4}|"
    r"(?:between|from) \d{4} (?:and|to) \d{4}|(?:after|in) (?:\d+|\w+) years?|"
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r"(?: \d{1,2},)? \d{4}|rush hour|peak[- ]hour|(?:in|during) \d{4}"
)
METRIC = (
    r"(?:additional )?shaded sidewalk area|sidewalk canopy coverage|canopy cover(?:age)?|"
    r"closest alternative site|nearest spot|walking time|"
    r"(?:total )?(?:connection |connecting )?cable length|(?:total |average |maximum )?walking (?:distance|time)|"
    r"access to transit|number of (?:people|staff|employees)|"
    r"longest walk|sum of walks|number of residents|people served|(?:total )?travel distance|"
    r"(?:construction |total purchase )?costs?|total repaired length|surface temperature|"
    r"straight-line distance|shortest distance|tree count per km|trees per kilometer|person-minutes"
)
UNIT = (
    r"(?:million VND|billion VND|meters?|minutes?|kilometers?|millimeters?|square meters?|"
    r"hours?|hectares?|times|spaces?|km|mm|cm|m²|m2|m|ha|VND|%)"
)
LIMIT = (
    r"at most|no more than|at least|no less than|more than|less than|greater than|"
    r"within|under|over|exactly|up to|maximum(?: of)?|minimum(?: of)?|without exceeding"
)
MEASURE = rf"(?:\d+(?:[.,]\d+)*|{NUMBER})(?:[- ]?{UNIT})"
BOUND = rf"(?:{LIMIT}) (?:(?:VND )?{MEASURE}|{NUMBER}(?: (?:or more|times|sites|locations))?|twice)"
CONSTRAINT = (
    rf"{BOUND}|{MEASURE}|VND \d+(?: million| billion)?|"
    r"(?:from|between) [A-Z]\d+ (?:to|and) [A-Z]\d+|"
    r"(?:outside|avoid|without digging|on the same|exclude|within the|keep both|without exceeding)"
    r" [^.,;?!\n]+"
)


def match(pattern: str, text: str) -> str | None:
    result = re.search(r"(?<!\w)(?:" + pattern + r")(?!\w)", text, re.I)
    return result[0] if result else None


def phrases(pattern: str, text: str) -> list[str]:
    matches = re.finditer(r"(?<!\w)(?:" + pattern + r")(?!\w)", text, re.I)
    return list(dict.fromkeys(m[0].strip() for m in matches))


def as_number(quote: str) -> int | None:
    key = quote.lower().replace("-", " ")
    return int(key) if re.fullmatch(r"\d{1,9}", key) else NUMBERS.get(key)


def count_value(quote: str) -> Count:
    value = as_number(quote)
    if not value:
        raise ValueError("Provide a positive whole number.")
    return Count(value=value, quote=quote)


# Negated operations are distinct from filters such as "roads without trees".
EXCLUDED_ACTION = re.compile(
    r"\b(?:do not|don['’]t|never|instead of|avoid(?:ing)?|skip(?:ping)?|hid(?:e|ing)|"
    r"omit(?:ting)?|exclud(?:e|ing)|except)\b", re.I,
)


def tree_count_range(text: str) -> bool:
    """A range does not authorize planning for either endpoint."""
    return bool(re.search(
        rf"\b(?:between\s+{NUMBER}(?:\s+trees?)?\s+and\s+|"
        rf"{NUMBER}(?:\s+trees?)?\s*(?:[-–—−]|\bto\b|\bor\b)\s*)"
        rf"{NUMBER}\s+(?:new\s+)?trees?\b", text, re.I,
    ))


def count_and_entity(text: str) -> tuple[Count | None, str | None]:
    pairs = []
    for m in re.finditer(rf"\b({NUMBER}) (?:more |extra |new |proposed |planned )?({ENTITY})\b", text, re.I):
        before = text[:m.start()].rstrip()
        if re.search(r"(?:[-−]|\d[.,]|\b(?:at most|up to|at least|under|over|no more than|more than|less than))$", before, re.I):
            continue
        if as_number(m[1]):
            pairs.append((count_value(m[1]), m[2]))
    if not pairs:
        return None, match(ENTITY, text)
    if len({p[0].value for p in pairs}) > 1 and match(r"compare|versus|instead of", text):
        return None, pairs[0][1]
    return pairs[0]


def location(text: str, places: tuple[str, ...]) -> str | None:
    for place in sorted(places, key=len, reverse=True):
        if place.strip() and (found := match(re.escape(place.strip()), text)):
            return found
    named = re.search(
        r"\b(?:[A-Z][\w'-]* ){1,3}(?:Ward|District|Campus|Park|City)\b|"
        r"\b(?:Zone|Sector|District|Road|Block|Parcel|Plot) [A-Z0-9]\w*\b", text
    )
    if named:
        return named[0]
    for code in re.findall(r"\b[A-Z]{3,10}\b", text):
        if code not in {"VND", "USD", "GIS", "GPS", "API"}:
            return code
    return match(r"(?:scenario|zone|sector|district) [a-z0-9]+|[a-z]{1,3}\d{1,6}", text)


def extract(text: str, places: tuple[str, ...]) -> StatedIntent:
    quantity, entity = count_and_entity(text)
    if quantity is None:
        entity = match(r"utility poles?|power poles?|pole (?:footing|foundation)s?|poles?", text) or entity
    goal = re.search(
        r"\b(?:to|so we can|in order to) ((?:improve|increase|reduce|keep|make|maximi[sz]e|"
        r"minimi[sz]e|cover|serve|balance|repair|reach)\b[^.;?!\n]*?)(?= at | in | with | by |[.,;?!\n]|$)",
        text, re.I
    )
    return StatedIntent(
        action=match(ACTION, text), entity=entity or match(r"conflicts?|[a-z]\d+", text),
        scope=location(text, places),
        quantity=quantity, time_window=match(TIME, text), goal=goal[1] if goal else None,
        metric=match(METRIC, text), constraints=phrases(CONSTRAINT, text),
        priorities=phrases(r"(?:[^,.;?!\n]*\b(?:priority|prioritize|weight)\b[^;?!\n]*?)(?=[.;?!\n]|$)", text),
    )
