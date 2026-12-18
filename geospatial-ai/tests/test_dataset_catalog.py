"""T08a metadata checks using illustrative layers and explicit access grants."""

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from geospatial_ai.agents.datasets import requirements_for_goal
from geospatial_ai.agents.goals import answer_goal, decompose_goal
from geospatial_ai.agents.intent import parse_intent
from geospatial_ai.schemas.dataset import (
    CatalogSchema, DatasetMatch, DatasetRequirementSchema, TimeWindow,
)
from geospatial_ai.semantic.catalog import LocalCatalog

PATH = Path(__file__).parent / "fixtures" / "catalog_en.json"
SAMPLE = CatalogSchema.model_validate_json(PATH.read_bytes())
GRANTS = {(d.dataset_id, d.dataset_version) for d in SAMPLE.datasets}
PROJECT = {"crs": "EPSG:32648", "timezone": ZoneInfo("Asia/Ho_Chi_Minh")}
NOON = datetime.fromisoformat("2030-06-01T12:00:00+07:00")


def walking():
    text = "I want to plant 50 trees at QTSC to improve the walking experience."
    return answer_goal(decompose_goal(parse_intent(text)), "task", "Find new locations")


def shade(metric="Shaded sidewalk area", when="noon"):
    choice = answer_goal(walking(), "metric", metric)
    return answer_goal(choice, "time_window", f"{when} on June 1, 2030")


def pole():
    state = decompose_goal(parse_intent("Can I install a utility pole here?"))
    return answer_goal(answer_goal(state, "task", "Evaluate a proposal"), "scope", "QTSC")


def needs(goal):
    return {r.role: r for r in requirements_for_goal(goal, **PROJECT, demo=True, as_of=NOON)}


def test_only_person_minutes_requires_occupancy():
    area = needs(shade())
    people = needs(shade("Shaded person-minutes", "11:00 to 14:00"))
    assert set(area) == {"sidewalks", "existing_canopy", "proposed_canopy", "buildings", "solar_position"}
    assert set(people) == set(area) | {"pedestrian_occupancy"}
    assert all(r.when == TimeWindow(start=NOON) for r in area.values())
    assert all(r.when == TimeWindow(start="2030-06-01T04:00Z", end="2030-06-01T07:00Z")
               for r in people.values())
    catalog = LocalCatalog.from_json(PATH, grants=GRANTS)
    assert all(len(catalog.query(r).candidates) == 1 for r in people.values())
    missing = LocalCatalog.from_json(PATH, grants=GRANTS - {("example_pedestrian_occupancy", "1")})
    assert all(not missing.query(r).blocked for r in area.values())
    assert [k for k, r in people.items() if missing.query(r).blocked] == ["pedestrian_occupancy"]


def test_pole_requires_lines_and_footprints_without_height_or_depth_claims():
    layers = needs(pole())
    assert set(layers) == {"boundary", "buildings", "underground_utilities"}
    assert not layers["buildings"].fields
    assert layers["underground_utilities"].geometries == ("LineString",)
    catalog = LocalCatalog.from_json(PATH, grants=GRANTS)
    for r in layers.values():
        assert DatasetRequirementSchema.model_validate_json(r.model_dump_json()) == r
        result = catalog.query(r)
        assert not result.blocked and not result.gaps and len(result.candidates) == 1
        assert DatasetMatch.model_validate_json(result.model_dump_json()) == result
        candidate, = result.candidates
        assert candidate.source == "T08a metadata fixture"
        assert candidate.dataset_version == "1" and candidate.status == "simulated"


def test_unresolved_choices_and_missing_snapshot_remain_open():
    for goal in (walking(), answer_goal(walking(), "metric", "Shaded sidewalk area"),
                 decompose_goal(parse_intent("Can I install a utility pole here?"))):
        with pytest.raises(ValueError, match="pending"):
            needs(goal)
    with pytest.raises(ValueError, match="snapshot"):
        requirements_for_goal(pole(), **PROJECT)


def test_sample_layers_require_explicit_demo_mode():
    catalog = LocalCatalog.from_json(PATH, grants=GRANTS)
    for r in requirements_for_goal(shade(), **PROJECT):
        assert catalog.query(r).gaps == ("status",)


def test_hidden_versions_and_absent_layers_are_indistinguishable():
    request = needs(pole())["underground_utilities"]
    empty = LocalCatalog(CatalogSchema(schema_version="1.0", datasets=()), grants=set())
    denied = LocalCatalog.from_json(PATH, grants={("example_underground_utilities", "2")})
    result = denied.query(request)
    assert result.model_dump_json() == empty.query(request).model_dump_json()
    assert result.blocked and result.gaps == ("unavailable",)
    assert "example_underground_utilities" not in result.model_dump_json()
    optional = request.model_copy(update={"required": False})
    assert not denied.query(optional).blocked


@pytest.mark.parametrize(("changes", "gap"), [
    ({"role": "roads"}, "unavailable"),
    ({"geometry": "Point"}, "geometry"),
    ({"fields": {}}, "field:height"),
    ({"fields": {"height": "ft"}}, "unit:height"),
    ({"fields": {"height": None}}, "unit:height"),
    ({"crs": "EPSG:4326"}, "crs"),
    ({"crs": None}, "crs"),
    ({"areas": ["Other"]}, "area"),
    ({"coverage": None}, "time"),
    ({"coverage": {"start": "2030-06-01T04:00Z", "end": "2030-06-01T05:00Z"}}, "time"),
    ({"quality": "empty"}, "quality"),
    ({"quality": "draft"}, "quality"),
    ({"status": "unknown"}, "status"),
    ({"source": "Unapproved source"}, "source"),
    ({"dataset_version": "2"}, "version"),
])
def test_visible_but_incompatible_dataset(changes, gap):
    request = needs(shade())["buildings"].model_copy(update={
        "source": "T08a metadata fixture", "dataset_version": "1",
    })
    layer = next(d for d in SAMPLE.datasets if d.role == request.role)
    record = {**layer.model_dump(), **changes}
    config = CatalogSchema(schema_version="1.0", datasets=[record])
    grants = {(layer.dataset_id, record["dataset_version"])}
    result = LocalCatalog(config, grants=grants).query(request)
    assert result.blocked and result.gaps == (gap,) and not result.candidates


def test_compatible_version_wins_without_disclosing_hidden_metadata():
    request = needs(pole())["underground_utilities"]
    layer = next(d for d in SAMPLE.datasets if d.role == request.role)
    hidden = layer.model_copy(update={"dataset_version": "private", "geometry": "Point"})
    old = layer.model_copy(update={"dataset_version": "0", "quality": "empty"})
    catalog = LocalCatalog(CatalogSchema(schema_version="1.0", datasets=(hidden, old, layer)),
                           grants=GRANTS | {(layer.dataset_id, "0")})
    only_old = LocalCatalog(CatalogSchema(schema_version="1.0", datasets=(hidden, old)),
                            grants={(layer.dataset_id, "0")})
    assert only_old.query(request).gaps == ("quality",)
    match = catalog.query(request)
    assert match.candidates == (layer,) and not match.gaps
    match.candidates[0].fields.clear()
    assert catalog.query(request).candidates == (layer,)


def test_temporal_coverage_must_contain_the_entire_period():
    window = needs(shade("Shaded person-minutes", "11:00 to 14:00"))["solar_position"].when
    instant = TimeWindow(start=NOON)
    assert window.covers(window) and window.covers(instant) and instant.covers(instant)
    assert not instant.covers(window)
    assert not TimeWindow(start=window.start, end=NOON).covers(window)
    assert not TimeWindow(start=NOON, end=window.end).covers(window)
    assert window.covers(TimeWindow(start=window.start))
    assert not window.covers(TimeWindow(start=window.end))


@pytest.mark.parametrize("values", [
    {"start": "2030-06-01T12:00"},
    {"start": NOON, "end": NOON},
    {"start": NOON, "end": "2030-06-01T04:59Z"},
])
def test_invalid_time_windows(values):
    with pytest.raises(ValidationError):
        TimeWindow(**values)


def test_reject_duplicate_versions_and_invalid_requirements():
    layer = SAMPLE.datasets[0]
    with pytest.raises(ValidationError, match="unique"):
        CatalogSchema(schema_version="1.0", datasets=(layer, layer))
    raw = needs(shade())["buildings"].model_dump()
    for override in ({"geometries": ["Table"]}, {"crs": None}, {"allowed_statuses": ["unknown"]},
                     {"schema_version": "2.0"}, {"grants": ["all"]}):
        with pytest.raises(ValidationError):
            DatasetRequirementSchema.model_validate({**raw, **override})


@pytest.mark.parametrize("crs", ["EPSG:999999", "EPSG:5703"])
def test_reject_unknown_and_vertical_only_crs(crs):
    with pytest.raises(ValidationError, match="CRS"):
        requirements_for_goal(shade(), crs=crs, timezone=PROJECT["timezone"])


def test_other_proposals_do_not_inherit_pole_requirements():
    goal = decompose_goal(parse_intent("Evaluate a parking lot at QTSC."))
    with pytest.raises(ValueError, match="No dataset requirements"):
        needs(goal)


def test_catalog_uses_a_snapshot_of_granted_versions():
    schema = CatalogSchema.model_validate_json(PATH.read_bytes())
    catalog = LocalCatalog(schema, grants=GRANTS)
    request = needs(shade())["sidewalks"]
    layer = next(d for d in schema.datasets if d.role == request.role)
    layer.dataset_version = "private"
    assert catalog.query(request).candidates[0].dataset_version == "1"
