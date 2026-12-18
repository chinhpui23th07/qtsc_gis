"""B02 analytical vectors, independent of the private QTSC layers."""

import json
from datetime import datetime
from itertools import pairwise
from math import hypot, pi
from pathlib import Path

import pytest
from pydantic import ValidationError
from shapely.geometry import shape

from geospatial_ai.adapters.qtsc_demo import read_demo_layer
from geospatial_ai.agents.datasets import pole_requirements
from geospatial_ai.orchestration.pole import evaluate_demo_pole, evaluate_pole
from geospatial_ai.schemas.canonical import CanonicalDataSchema
from geospatial_ai.schemas.pole import PoleAssessment, PolePoint, PoleRules
from geospatial_ai.semantic.catalog import LocalCatalog

ROOT = Path(__file__).resolve().parents[1]
RULES = PoleRules.model_validate_json((ROOT / "configs/pole_demo_rules.json").read_bytes())
CRS = "EPSG:32648"
TIME = datetime.fromisoformat("2026-12-15T12:00:00+07:00")


def feature(role, name, kind, coordinates):
    return CanonicalDataSchema(
        feature_id=name, entity_type=role, status="simulated", crs=CRS,
        provenance=dict(source="Analytical vector", dataset_id=role, dataset_version="1",
                        layer=role, source_feature_id=name),
        geometry=dict(type=kind, coordinates=coordinates),
    )


def rectangle(role, name, left, bottom, right, top):
    return feature(role, name, "Polygon", [[(left, bottom), (right, bottom), (right, top),
                                            (left, top), (left, bottom)]])


def line(name, x):
    return feature("underground_utilities", name, "LineString", [(x, -10), (x, 10)])


def layers():
    return {
        "boundary": [rectangle("boundary", "site", -20, -20, 20, 20)],
        "underground_utilities": [line("cable", 0)],
        "buildings": [rectangle("buildings", "building", 10, -5, 15, 5)],
    }


def run(x, y=0, *, data=None, rules=RULES):
    source = data if data is not None else layers()
    return evaluate_pole(PolePoint(crs=CRS, coordinates=(x, y)), rules, snapshot=TIME,
                         read=lambda role: source.get(role, []))


@pytest.mark.parametrize(("x", "expected"), [
    (0, "fail"), (1.999999, "fail"), (2, "review"), (-2, "review"),
    (2.000001, "pass"), (4, "pass"),
])
def test_perpendicular_distance_to_line_and_buffer(x, expected):
    result = run(x)
    check = result.utility_2d
    assert check.status == expected and check.threshold_m == 2
    assert check.nearest_m == pytest.approx(abs(x), abs=1e-12)
    buffer = shape(check.buffer.model_dump())
    assert buffer.is_valid and buffer.bounds == (x - 2, -2, x + 2, 2)
    assert buffer.area == pytest.approx(pi * 4, rel=0.0005)
    item, = check.evidence
    witness = shape(item.measurement.model_dump())
    assert witness.is_valid and witness.length == pytest.approx(abs(x))
    assert witness.geom_type == ("Point" if x == 0 else "LineString")
    assert witness.coords[-1] == (0, 0)
    assert result.clearance_3d.status == "unknown" and not result.clearance_3d.evidence
    assert PoleAssessment.model_validate_json(result.model_dump_json()) == result


@pytest.mark.parametrize(("x", "distance", "status"), [
    (8, 2, "pass"), (9, 1, "review"), (9.5, 0.5, "fail"),
    (10, 0, "fail"), (12, 0, "fail"),
])
def test_building_buffer_intersection_and_contact(x, distance, status):
    check = run(x).building_2d
    assert check.threshold_m == 1 and check.nearest_m == distance
    assert check.status == status
    evidence, = check.evidence
    assert evidence.feature.feature_id == "building"
    footprint = shape(evidence.feature.geometry.model_dump())
    assert shape(check.buffer.model_dump()).intersects(footprint) == (distance <= 1)


def test_endpoint_distance_uses_finite_segment():
    check = run(3, 14).utility_2d
    assert check.nearest_m == 5  # 3 m east and 4 m north of the upper endpoint
    assert check.evidence[0].measurement.coordinates == [(3, 14), (0, 10)]


def test_diagonal_tangency_does_not_depend_on_buffer_polygon_resolution():
    result = run(9.4, 5.8)
    assert result.building_2d.nearest_m == pytest.approx(hypot(0.6, 0.8))
    assert result.building_2d.status == "review"


def test_multiple_contacts_and_nearest_ties_have_deterministic_order():
    data = layers()
    data["underground_utilities"] = [line("c", 2), line("b", -1), line("a", 1), line("far", 6)]
    check = run(0, data=data).utility_2d
    assert [(item.feature.feature_id, item.relation) for item in check.evidence] == [
        ("a", "inside"), ("b", "inside"), ("c", "touching"),
    ]
    assert check.status == "fail"
    data["underground_utilities"] = [line("b", 5), line("a", -5), line("far", 6)]
    assert [hit.feature.feature_id for hit in run(0, data=data).utility_2d.evidence] == ["a", "b"]


@pytest.mark.parametrize(("x", "status"), [(20, "review"), (21, "fail"), (-20, "review")])
def test_no_asset_read_when_outside_or_on_boundary(x, status):
    def read(role):
        assert role == "boundary"
        return layers()[role]

    result = evaluate_pole(PolePoint(coordinates=(x, 0), crs=CRS), RULES, snapshot=TIME, read=read)
    assert result.site.status == status
    for check in (result.building_2d, result.utility_2d):
        assert check.status == "unknown" and check.buffer is None and not check.evidence


@pytest.mark.parametrize("drift", [-1e-9, 0, 1e-9])
def test_round_trip_noise_on_site_buffer_and_line(drift):
    assert run(20 + drift).site.status == "review"
    assert run(18 + drift).utility_2d.status == "pass"
    assert run(19 + drift).building_2d.status == "pass"
    hit, = run(drift).utility_2d.evidence
    assert hit.measurement.type == "Point" and hit.distance_m == abs(drift)
    assert run(20.001).site.status == "fail"
    assert run(19.999).site.status == "pass"
    assert run(18.001).utility_2d.status == "review"
    assert run(19.001).building_2d.status == "review"
    assert run(0.001).utility_2d.evidence[0].measurement.type == "LineString"


def test_partial_coverage_needs_review_but_preserves_conflicts():
    result = run(19.5)
    assert result.utility_2d.status == result.building_2d.status == "review"
    data = layers()
    data["underground_utilities"] = [line("edge", 19)]
    assert run(19.5, data=data).utility_2d.status == "fail"


def test_missing_boundary_blocks_both_checks():
    result = run(1, data={})
    assert result.site.status == result.utility_2d.status == result.building_2d.status == "unknown"
    assert result.boundary is None


def test_missing_layer_does_not_mask_an_independent_failure():
    data = layers()
    del data["underground_utilities"]
    result = run(11, data=data)
    assert result.utility_2d.status == "unknown" and result.utility_2d.nearest_m is None
    assert result.building_2d.status == "fail"


def test_changing_rules_recomputes_buffer_and_decision_without_changing_distance():
    small = PoleRules.model_validate({**RULES.model_dump(), "version": "test", "utility_radius_m": 1})
    first = run(1.5)
    second = run(1.5, rules=small)
    assert first.run_id != second.run_id
    assert first.utility_2d.nearest_m == second.utility_2d.nearest_m == 1.5
    assert first.utility_2d.status == "fail" and second.utility_2d.status == "pass"
    assert first.utility_2d.buffer != second.utility_2d.buffer
    assert second.rules.version == "test" and second.rules.source == RULES.source


@pytest.mark.parametrize("crs", ["EPSG:4326", "EPSG:2263", "EPSG:999999"])
def test_reject_nonmetric_and_unknown_crs(crs):
    with pytest.raises(ValidationError):
        PolePoint(crs=crs, coordinates=(0, 0))


@pytest.mark.parametrize("coordinates", [(1, 2, 3), (float("nan"), 1), ("1", 2), (True, 1)])
def test_reject_invalid_point(coordinates):
    with pytest.raises(ValidationError):
        PolePoint(crs=CRS, coordinates=coordinates)


@pytest.mark.parametrize("radius", [0, -2, float("inf")])
def test_reject_invalid_threshold(radius):
    with pytest.raises(ValidationError):
        PoleRules.model_validate({**RULES.model_dump(), "building_radius_m": radius})


def test_reject_mixed_crs_and_duplicate_ids():
    data = layers()
    data["buildings"][0].crs = "EPSG:32647"
    with pytest.raises(ValueError, match="Incompatible"):
        run(3, data=data)
    data = layers()
    data["buildings"] *= 2
    with pytest.raises(ValueError, match="Duplicate"):
        run(3, data=data)


@pytest.fixture(scope="module")
def demo():
    folder = ROOT / "data/demo/qtsc-v1"
    if not folder.exists():
        pytest.skip("Build the private B01 snapshot for the QTSC integration checks.")
    grants = set(json.loads((ROOT / "configs/qtsc_demo_grants.json").read_text()).items())
    return dict(folder=folder, catalog=LocalCatalog.from_json(folder / "catalog.json", grants=grants),
                area="QTSC", crs=CRS, snapshot=TIME)


def segment_distance(point, start, end):
    """Independent vector projection clamped to the finite segment."""
    x, y = point
    a, b = start
    dx, dy = end[0] - a, end[1] - b
    squared = dx * dx + dy * dy
    if not squared:
        return hypot(x - a, y - b)
    fraction = min(1, max(0, ((x - a) * dx + (y - b) * dy) / squared))
    return hypot(x - a - fraction * dx, y - b - fraction * dy)


def test_demo_move_and_independent_distance_reference(demo):
    request = next(r for r in pole_requirements("QTSC", CRS, TIME, demo=True)
                   if r.role == "underground_utilities")
    lines = read_demo_layer(demo["folder"], demo["catalog"].query(request))
    assert len(lines) == 112
    results = []
    for x in (678041, 678045):
        point = PolePoint(crs=CRS, coordinates=(x, 1200325))
        result = evaluate_demo_pole(point, RULES, **demo)
        results.append(result)
        expected, feature_id = min(
            (segment_distance(point.coordinates, a, b), feature.feature_id)
            for feature in lines for a, b in pairwise(feature.geometry.coordinates)
        )
        hit = result.utility_2d.evidence[0]
        assert hit.distance_m == pytest.approx(expected, abs=1e-8, rel=0)
        assert hit.feature.feature_id == feature_id
        assert hit.feature.status == "simulated"
        assert result.building_2d.status == "pass"
        assert result.clearance_3d.status == "unknown"
    first, second = results
    assert first.utility_2d.status == "fail" and second.utility_2d.status == "pass"
    assert first.utility_2d.buffer != second.utility_2d.buffer
    assert first.run_id != second.run_id


def test_demo_missing_access_and_outside_site(demo):
    # Only the boundary and buildings are visible to this caller.
    grants = set(json.loads((ROOT / "configs/qtsc_demo_grants.json").read_text()).items())
    visible = {item for item in grants if item[0] != "qtsc_demo_underground_utilities"}
    limited = LocalCatalog.from_json(demo["folder"] / "catalog.json", grants=visible)
    point = PolePoint(crs=CRS, coordinates=(678011, 1200258))
    result = evaluate_demo_pole(point, RULES, **{**demo, "catalog": limited})
    assert result.utility_2d.status == "unknown" and not result.utility_2d.evidence
    assert "DEMO-S" not in result.model_dump_json()
    assert result.building_2d.status == "fail"
    assert result.building_2d.evidence[0].feature.provenance.source_feature_id == "B176"
    outside = PolePoint(crs=CRS, coordinates=(677475, 1200695))
    rejected = evaluate_demo_pole(outside, RULES, **demo)
    assert rejected.site.status == "fail" and rejected.building_2d.status == "unknown"


def test_demo_project_crs_must_match(demo):
    wrong = PolePoint(crs="EPSG:32647", coordinates=(678011, 1200258))
    with pytest.raises(ValueError, match="project CRS"):
        evaluate_demo_pole(wrong, RULES, **demo)
