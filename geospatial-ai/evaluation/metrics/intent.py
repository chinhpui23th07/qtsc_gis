"""Paired T23 metrics for human-reviewed GeoIntent records."""

import re
import unicodedata
from collections import Counter, defaultdict

from geospatial_ai.schemas.geo_intent import GeoIntentSchema
from evaluation.benchmarks.intent_en import Case

UNITS = re.compile(
    r"(?<![a-z])(?:million VND|billion VND|VND|USD|meters?|kilometers?|millimeters?|"
    r"square meters?|hectares?|hours?|minutes?|m²|mm|cm|km|m|ha|%)(?![a-z])", re.I
)


def slots(intent: GeoIntentSchema | None) -> set:
    pairs = set()
    if intent:
        for name, value in intent.stated.model_dump(exclude_none=True).items():
            if name == "quantity":
                pairs.add((name, value["value"], value["quote"].casefold()))
                continue
            for item in value if isinstance(value, list) else [value]:
                normalized = unicodedata.normalize("NFC", " ".join(item.split())).casefold()
                pairs.add((name, normalized))
    return pairs


def questions(intent: GeoIntentSchema | None) -> set:
    return {(x.field, x.reason) for x in intent.clarifications} if intent else set()


def quantities_and_units(fields: set) -> Counter:
    values = Counter()
    for item in fields:
        if item[0] == "quantity":
            values[item[:2]] += 1
        else:
            values.update((item[0], unit) for unit in UNITS.findall(item[1]))
    return values


def _ratio(numerator: int, denominator: int) -> dict:
    return dict(numerator=numerator, denominator=denominator,
                value=numerator / denominator if denominator else None)


def score(cases: list[Case], predictions: dict[str, GeoIntentSchema | None]) -> dict:
    """Score every case, including invalid or missing predictions. Never infer references."""
    if not cases or any(c.status != "verified" or c.review is None for c in cases):
        raise ValueError("Human-reviewed references are required for every question.")
    pairs = defaultdict(list)
    counts = Counter()
    errors = {}
    for case in cases:
        gold = case.review.reference
        result = predictions.get(case.id)
        if result and result.utterance != case.utterance:
            result = None
        task_ok = result is not None and result.task == gold.task
        counts["valid"] += result is not None
        counts["task"] += task_ok
        pairs[case.family].append(task_ok and questions(result) == questions(gold))
        missed = [] if task_ok else ["task"]
        for key, extract in (("parameters", slots), ("clarifications", questions)):
            expected, predicted = extract(gold), extract(result)
            counts[key + "_hits"] += len(expected & predicted)
            counts[key + "_total"] += len(expected) + len(predicted)
            if expected != predicted:
                missed.append(key)
        if quantities_and_units(slots(gold)) != quantities_and_units(slots(result)):
            counts["quantity_or_unit_errors"] += 1
            missed.append("quantity_or_unit")
        if missed:
            errors[case.id] = missed
    if any(len(group) != 2 for group in pairs.values()):
        raise ValueError("Each scenario must have exactly two variants.")
    return {
        "valid": _ratio(counts["valid"], len(cases)),
        "task_accuracy": _ratio(counts["task"], len(cases)),
        **{key + "_f1": _ratio(2 * counts[key + "_hits"], counts[key + "_total"])
           for key in ("parameters", "clarifications")},
        "pair_consistency": _ratio(sum(all(p) for p in pairs.values()), len(pairs)),
        "quantity_or_unit_errors": counts["quantity_or_unit_errors"],
        "errors": errors,
    }
