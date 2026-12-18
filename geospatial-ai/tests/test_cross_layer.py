"""B06.4 hand-computed comparisons and access-scoped integration checks."""

import json

import geopandas as gpd
import pytest
from pydantic import ValidationError
from pyproj import Transformer
from shapely import LineString, Point, box, transform
from shapely.geometry import mapping, shape

from geospatial_ai.adapters import qtsc_discovery as adapter
from geospatial_ai.insights.cross_layer import compare_gaps, explain_comparison
from geospatial_ai.orchestration.discovery import (
    UNAVAILABLE, discover_qtsc_cross_layer, discover_qtsc_gaps,
)
from geospatial_ai.schemas.cross_layer import CrossLayerResult, CrossLayerSettings
from geospatial_ai.schemas.discovery import DiscoveryRequest
from geospatial_ai.spatial.cross_layer import measure_corridors
from geospatial_ai.spatial.gap import road_gaps

SITE = box(0, -5, 100, 45)
WHOLE = DiscoveryRequest(scope="whole_site")


def layer(features):
    return gpd.GeoSeries(features, crs="EPSG:32648")


def horizontal(start, end, y=0):
    return LineString([(start, y), (end, y)])


def vertical(x):
    return LineString([(x, -15), (x, 50)])


def measure(routes, *, roads=None, tree=None, area=SITE, radius=5):
    settings = CrossLayerSettings(radius_m=5, corridor_radius_m=radius)
    roads = roads if roads is not None else {"A": horizontal(-20, 120)}
    trees = {"T": tree if tree is not None else Point(5, 44)}
    gaps = road_gaps(area, layer(roads), layer(trees), settings)
    overlaps, coverage = measure_corridors(area, gaps, layer(routes), settings)
    return compare_gaps(gaps, overlaps), coverage


def test_union_prevents_double_counting_and_keeps_contributing_ids():
    routes = {"r2": vertical(24), "r1": vertical(20), "duplicate": vertical(20)}
    (row,), coverage = measure(routes)
    # [15,25] and [19,29] have six metres in common.
    assert row.corridor.length_m == 14
    assert row.corridor.route_ids == ("duplicate", "r1", "r2")
    assert shape(row.corridor.parts[0].model_dump()).equals(horizontal(15, 29))
    assert coverage.routes_total == coverage.routes_in_area == coverage.corridors_reaching_area == 3
    assert coverage.total_gap_m == 100 and coverage.gap_in_corridors_m == 14
    assert coverage.gap_in_corridors_percent == 14
    assert measure(dict(reversed(routes.items())))[0] == (row,)


def test_objective_switch_changes_leader_and_keeps_zero_unranked():
    rows, coverage = measure(
        {"walk": horizontal(10, 50, 20)},
        roads={"A": horizontal(0, 100), "B": horizontal(0, 70, 20)},
    )
    a, b = rows
    assert (a.gap.seg_id, a.gap_rank, a.corridor_rank) == ("A", 1, None)
    assert a.corridor.length_m == 0 and not a.corridor.parts
    assert (b.gap.seg_id, b.gap_rank, b.corridor_rank) == ("B", 2, 1)
    assert b.corridor.length_m == 50
    assert coverage.gap_in_corridors_percent == pytest.approx(100 * 50 / 170)
    message = explain_comparison(rows, 5)
    assert "100.00 m (A)" in message and "50.00 m (B)" in message
    assert "None of the gaps on A" in message


def test_rank_ties_and_unequal_objectives():
    roads = {"Z": horizontal(0, 50), "A": horizontal(0, 50, 10), "B": horizontal(0, 22, 20)}
    rows, _ = measure({"r": vertical(20)}, roads=roads)
    assert [(r.gap.seg_id, r.gap_rank, r.corridor_rank) for r in rows] == [
        ("A", 1, 1), ("Z", 1, 1), ("B", 3, 3),
    ]
    assert "A, Z" in explain_comparison(rows, 5)


def test_multiple_gap_parts_and_separate_corridors():
    (row,), _ = measure({"r1": vertical(10), "r2": vertical(50), "r3": vertical(80)},
                        tree=Point(50, 0))
    assert row.gap.gap_m == 90
    assert row.corridor.route_ids == ("r1", "r3")
    assert row.corridor.length_m == 20
    assert len(row.corridor.parts) == 2
    assert sum(shape(p.model_dump()).length for p in row.corridor.parts) == 20


def test_off_selection_route_can_reach_the_gap():
    (row,), coverage = measure({"outside": vertical(-2), "far": vertical(-7)})
    assert coverage.routes_total == 2 and coverage.routes_in_area == 0
    assert coverage.corridors_reaching_area == 1
    assert row.corridor.length_m == 3 and row.corridor.route_ids == ("outside",)


@pytest.mark.parametrize("x", [-5, -15])
def test_point_contact_or_distant_route_has_no_measured_overlap(x):
    rows, coverage = measure({"r": vertical(x)})
    assert rows[0].corridor.length_m == 0 and not rows[0].corridor.route_ids
    assert rows[0].corridor_rank is None and rows[0].gap_rank == 1
    assert coverage.gap_in_corridors_percent == 0
    assert "No positive gap length" in explain_comparison(rows, 5)


def test_boundary_parallel_to_centreline_counts_positive_length():
    (row,), _ = measure({"r": horizontal(20, 80, 5)})
    assert row.corridor.length_m == pytest.approx(60)


def test_fully_covered_roads_have_no_winners_or_undefined_division():
    rows, coverage = measure({"r": vertical(5)}, roads={"A": horizontal(0, 10)}, tree=Point(5, 0))
    assert rows[0].gap_rank is None and rows[0].corridor_rank is None
    assert rows[0].corridor.length_m == 0
    assert coverage.total_gap_m == 0 and coverage.gap_in_corridors_percent is None
    assert "no positive road gaps" in explain_comparison(rows, 5)


def test_mismatched_segment_ids_fail_closed():
    rows, _ = measure({"r": vertical(10)})
    with pytest.raises(ValueError, match="segment IDs"):
        compare_gaps((rows[0].gap,), {})


def test_small_positive_measurement_is_not_explained_as_zero():
    rows, _ = measure({"route": vertical(-4.999)})
    assert rows[0].corridor_rank == 1 and rows[0].corridor.length_m == pytest.approx(0.001)
    assert "less than 0.01 m" in explain_comparison(rows, 5)


@pytest.mark.parametrize("routes", [
    layer({}), layer({"bad": Point(2, 3)}),
    gpd.GeoSeries([vertical(20)], index=["bad"], crs=4326),
    gpd.GeoSeries([vertical(20), vertical(20)], index=["r", "r"], crs=32648),
])
def test_unusable_routes_do_not_mean_zero_overlap(routes):
    with pytest.raises(ValueError):
        measure_corridors(SITE, (), routes, CrossLayerSettings(radius_m=10, corridor_radius_m=10))


@pytest.mark.parametrize("field, bad", [
    ("tree_radius_m", 0), ("tree_radius_m", float("nan")), ("corridor_radius_m", -1),
    ("corridor_radius_m", True), ("corridor_radius_m", float("inf")),
])
def test_validate_radii_before_io(monkeypatch, field, bad):
    monkeypatch.setattr("geospatial_ai.orchestration.discovery.load_config",
                        lambda *_: pytest.fail("Unexpected read"))
    with pytest.raises(ValidationError):
        discover_qtsc_cross_layer(WHOLE, grants=set(), **{field: bad})


@pytest.fixture
def context(monkeypatch):
    config = adapter.load_config()
    grants = {role: (spec.dataset_id, spec.dataset_version) for role, spec in config.layers.items()}
    sources = {
        "roads": layer({"A": horizontal(678000, 678100, 1200300)}),
        "trees": layer({"T": Point(678050, 1200300)}),
        "pedestrian_routes": layer({"demo": horizontal(678020, 678080, 1200300)}).to_crs(4326),
    }
    seen = []

    def read(root, metadata, key):
        seen.append(metadata.role)
        if metadata.role not in sources:
            raise FileNotFoundError("Private source details")
        return sources[metadata.role]

    monkeypatch.setattr(adapter, "_read_source", read)
    return grants, sources, seen


def selection(x, y, width=10):
    web = Transformer.from_crs(32648, 4326, always_xy=True)
    polygon = transform(box(x, y, x + width, y + 10), web.transform, interleaved=False)
    return DiscoveryRequest(scope="polygon", polygon=mapping(polygon))


def test_reuse_b063_and_vary_the_two_radii_independently(context):
    roles, _, seen = context
    grants = set(roles.values())
    result = discover_qtsc_cross_layer(WHOLE, grants=grants)
    assert seen == ["roads", "trees", "pedestrian_routes"]
    assert result.status == "evaluated" and result.coverage.routes_total == 1
    assert CrossLayerResult.model_validate_json(result.model_dump_json()) == result
    assert "pedestrian traffic" in result.limitation
    assert result.segments[0].gap == discover_qtsc_gaps(WHOLE, grants=grants).segments[0]
    assert (result.coverage.total_gap_m, result.coverage.gap_in_corridors_m) == pytest.approx((80, 60))
    wide = discover_qtsc_cross_layer(WHOLE, grants=grants, corridor_radius_m=15)
    assert (wide.coverage.total_gap_m, wide.coverage.gap_in_corridors_m) == pytest.approx((80, 70))
    more = discover_qtsc_cross_layer(WHOLE, grants=grants, tree_radius_m=15)
    assert (more.coverage.total_gap_m, more.coverage.gap_in_corridors_m) == pytest.approx((70, 50))


def test_selection_clips_score_but_keeps_offsite_route(context):
    roles, _, _ = context
    result = discover_qtsc_cross_layer(selection(678005, 1200295), grants=set(roles.values()))
    assert result.coverage.routes_in_area == 0 and result.coverage.corridors_reaching_area == 1
    assert result.coverage.total_gap_m == pytest.approx(10)
    assert result.coverage.gap_in_corridors_m == pytest.approx(5)


def test_missing_or_revoked_route_yields_baseline_only(context):
    roles, sources, seen = context
    grants = set(roles.values())
    assert discover_qtsc_cross_layer(WHOLE, grants=grants).coverage
    del sources["pedestrian_routes"]
    missing = discover_qtsc_cross_layer(WHOLE, grants=grants)
    seen.clear()
    del roles["pedestrian_routes"]
    denied = discover_qtsc_cross_layer(WHOLE, grants=set(roles.values()))
    assert missing == denied and denied.status == "partial"
    assert seen == ["roads", "trees"] and denied.coverage is None
    assert denied.segments[0].gap_rank == 1 and denied.segments[0].corridor is None
    assert denied.segments[0].corridor_rank is None
    assert denied.discovery.analyses[1].blockers == (UNAVAILABLE,)
    for private in ("pedestrian_routes", "qtsc_demo_routes", "Private source details", "route-"):
        assert private not in denied.model_dump_json()


def test_missing_collection_is_unavailable(tmp_path):
    with pytest.raises(FileNotFoundError):
        adapter._routes(tmp_path / "route-*.geojson", "0" * 64)


def test_unverified_route_collection_does_not_replace_baseline(context, monkeypatch):
    roles, _, _ = context
    original = adapter._read_source

    def stale(root, metadata, key):
        if metadata.role == "pedestrian_routes":
            raise ValueError("Unverified route collection.")
        return original(root, metadata, key)

    monkeypatch.setattr(adapter, "_read_source", stale)
    result = discover_qtsc_cross_layer(WHOLE, grants=set(roles.values()))
    assert result.status == "partial" and result.coverage is None
    assert result.segments[0].gap.gap_m == 80 and result.segments[0].corridor is None
    assert result.discovery.analyses[0].available and not result.discovery.analyses[1].available
    assert "Unverified route collection" not in result.model_dump_json()


@pytest.mark.parametrize("role", ["trees", "roads", "boundary"])
def test_missing_core_input_blocks_both_objectives(context, role):
    roles, _, seen = context
    del roles[role]
    result = discover_qtsc_cross_layer(WHOLE, grants=set(roles.values()))
    assert result.status == "blocked" and result.coverage is None and not result.segments
    assert role not in seen and role not in result.model_dump_json()


def test_no_target_and_outside(context):
    roles, _, seen = context
    grants = set(roles.values())
    empty = discover_qtsc_cross_layer(selection(678000, 1200310), grants=grants)
    assert empty.status == "no_targets" and empty.coverage is None
    seen.clear()
    outside = discover_qtsc_cross_layer(selection(680000, 1200300), grants=grants)
    assert outside.status == "blocked" and not seen


def test_default_grants_do_not_enable_extra_sources():
    grants = set(json.loads((adapter.ROOT / "configs/qtsc_demo_grants.json").read_text()).items())
    result = discover_qtsc_cross_layer(WHOLE, grants=grants)
    assert result.status == "blocked" and not result.segments and result.coverage is None
