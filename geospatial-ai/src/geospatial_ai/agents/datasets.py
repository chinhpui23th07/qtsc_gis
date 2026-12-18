"""Translate confirmed goals into metadata requirements for the first demo cases."""

from datetime import datetime
from zoneinfo import ZoneInfo

from geospatial_ai.schemas.dataset import DatasetRequirementSchema, TimeWindow
from geospatial_ai.schemas.goal import GoalDecomposition

from .goals import parse_goal_period


def pole_requirements(
    area: str, crs: str, snapshot: datetime, *, demo: bool = False,
) -> tuple[DatasetRequirementSchema, ...]:
    """Shared by a confirmed English goal and the structured map interaction."""
    polygons = ("Polygon", "MultiPolygon")
    return tuple(
        DatasetRequirementSchema(
            role=role, geometries=types, fields=fields, crs=crs, area=area,
            when=TimeWindow(start=snapshot),
            allowed_statuses=("measured", "estimated", "simulated") if demo else ("measured",),
        )
        for role, types, fields in (
            ("boundary", polygons, {}),
            ("buildings", polygons, {}),
            ("underground_utilities", ("LineString",), {"asset_id": None}),
        )
    )


def requirements_for_goal(
    goal: GoalDecomposition, *, crs: str, timezone: ZoneInfo,
    as_of: datetime | None = None, demo: bool = False,
) -> tuple[DatasetRequirementSchema, ...]:
    """Use trusted project settings. An undated pole check needs a snapshot time."""
    intent = goal.intent
    stated = intent.stated
    if intent.clarifications or not stated.scope:
        raise ValueError("Resolve the pending questions and confirm the area first.")

    polygons = ("Polygon", "MultiPolygon")
    metric = goal.selected
    if metric and metric.key in {"shaded_area", "shaded_person_minutes"}:
        basis = "instant" if metric.key == "shaded_area" else "interval"
        period = parse_goal_period(stated.time_window or "", basis)
        if not period:
            raise ValueError("Confirm the local evaluation time for the selected measure.")
        _, start, end = period
        when = TimeWindow(start=start.replace(tzinfo=timezone),
                          end=end.replace(tzinfo=timezone) if end else None)
        layers = [
            ("sidewalks", polygons, {"segment_id": None}),
            ("existing_canopy", polygons, {"height": "m"}),
            ("proposed_canopy", polygons, {"height": "m"}),
            ("buildings", polygons, {"height": "m"}),
            ("solar_position", ("Table",), {"azimuth": "deg", "elevation": "deg", "timestamp": None}),
        ]
        if metric.key == "shaded_person_minutes":
            layers.append(("pedestrian_occupancy", ("Table",), {
                "segment_id": None, "occupancy": "people", "interval_start": None, "interval_end": None,
            }))
    elif (intent.task == "evaluate_proposal" and not metric
          and (stated.entity or "").casefold() in {"utility pole", "power pole", "electricity pole"}
          and (stated.action or "").casefold() in {"install", "place", "put"}):
        if as_of is None or stated.time_window:
            raise ValueError("This undated pole check needs an explicit project snapshot time.")
        return pole_requirements(stated.scope, crs, as_of, demo=demo)
    else:
        raise ValueError("No dataset requirements are defined for this goal.")

    return tuple(
        DatasetRequirementSchema(
            role=role, geometries=geometries, fields=fields,
            crs=None if geometries == ("Table",) else crs,
            area=stated.scope, when=when,
            allowed_statuses=("measured", "estimated", "simulated") if demo else ("measured",),
        )
        for role, geometries, fields in layers
    )
