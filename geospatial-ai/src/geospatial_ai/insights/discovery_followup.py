"""Explain the measured order and changes without assigning causes or suitability."""

from geospatial_ai.schemas.insight import Criterion, InsightGroup, InsightList, InsightSchema
from geospatial_ai.schemas.sensitivity import Objective

from .cross_layer import format_metres

METRICS = {
    "total_gap": "total road length outside mapped tree buffers",
    "corridor_gap": "road gap length near demo walking routes",
    "outside_area": "footprint area outside QTSC",
    "overlap_area": "parking area overlapping buildings",
}


def ranked_group(report: InsightList, criterion: Criterion) -> InsightGroup:
    return next(group for group in report.groups if group.criterion == criterion)


def _measurement(item: InsightSchema) -> str:
    metric = item.metrics[item.criterion]
    if metric.unit == "m":
        return format_metres(metric.value)
    return "less than 0.01 m²" if metric.value < 0.005 else f"{metric.value:.2f} m²"


def _leaders(group: InsightGroup) -> str:
    if not group.items:
        return "there are no positive lengths to rank."
    first = [item.subject_id for item in group.items if item.rank == 1]
    verb = "leads" if len(first) == 1 else "share first place"
    return f"{', '.join(first)} {verb} at {_measurement(group.items[0])}."


def explain_ranking(report: InsightList, item: InsightSchema) -> str:
    group = ranked_group(report, item.criterion)
    text = (
        f"{item.subject_id} ranks #{item.rank} by {METRICS[item.criterion]} "
        f"({_measurement(item)}) in this selection. Larger values rank first."
    )
    if item.criterion in {"total_gap", "corridor_gap"}:
        text += f" The tree radius is {report.settings.radius_m:g} m."
    if item.criterion == "corridor_gap":
        text += f" The corridor extends {report.settings.corridor_radius_m:g} m on each side."
    if item.rank != 1 or sum(row.rank == 1 for row in group.items) > 1:
        text += " " + _leaders(group)
    elif len(group.items) == 1:
        text += " This is the only positive measurement in its group."
    else:
        second = group.items[1]
        text += f" The next highest measurement is {_measurement(second)} on {second.subject_id}."
    return f"{text} {item.limitation}"


def explain_change(before: InsightList, after: InsightList, objective: Objective,
                   selected: InsightSchema | None) -> str:
    old = ranked_group(before, objective)
    new = ranked_group(after, objective)
    if old.status != "evaluated" or new.status != "evaluated":
        raise LookupError("The comparison requires two evaluated groups.")
    tree = before.settings.radius_m != after.settings.radius_m
    label = "Tree radius" if tree else "Route corridor on each side"
    start = before.settings.radius_m if tree else before.settings.corridor_radius_m
    end = after.settings.radius_m if tree else after.settings.corridor_radius_m
    text = (
        f"{label} changed from {start:g} m to {end:g} m. "
        f"The ranking uses {METRICS[objective]} in the same area. "
        f"At {start:g} m, {_leaders(old)} At {end:g} m, {_leaders(new)}"
    )
    if selected:
        current = next((row for row in new.items if row.insight_id == selected.insight_id), None)
        now = f"#{current.rank} ({_measurement(current)})" if current else "unranked (0.00 m)"
        text += f" {selected.subject_id} went from #{selected.rank} ({_measurement(selected)}) to {now}."
    if objective == "corridor_gap":
        text += " Demo routes do not measure pedestrian demand."
    return text + " Tree proximity does not measure shade."
