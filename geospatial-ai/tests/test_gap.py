"""B06.3 hand-computed lengths and per-request access checks."""

import json
from math import sqrt

import geopandas as gpd
import pytest
from pydantic import ValidationError
from pyproj import Transformer
from shapely import LineString, MultiPolygon, Point, box, transform
from shapely.geometry import mapping, shape

from geospatial_ai.adapters import qtsc_discovery as adapter
from geospatial_ai.orchestration.discovery import UNAVAILABLE, discover_qtsc_gaps
from geospatial_ai.schemas.discovery import DiscoveryRequest
from geospatial_ai.schemas.gap import GapResult, GapSettings
from geospatial_ai.spatial.gap import road_gaps

CRS = "EPSG:32648"
SITE = box(0, -5, 100, 5)
WHOLE = DiscoveryRequest(scope="whole_site")


def line(start, end):
    return LineString([(start, 0), (end, 0)])


def layer(features):
    return gpd.GeoSeries(features, crs=CRS)


def scan(points, *, area=SITE, road=None, radius=10):
    roads = layer({"S": line(-10, 110) if road is None else road})
    trees = layer({str(i): Point(*xy) for i, xy in enumerate(points)})
    return road_gaps(area, roads, trees, GapSettings(radius_m=radius))


def test_total_longest_and_geometry_are_distinct():
    # [0,10], [30,60], [80,100] remain. Only the in-scope 100 m are counted.
    segment, = scan([(20, 0), (70, 0)])
    assert segment.seg_id == "S" and segment.length_in_area_m == 100
    assert (segment.gap_m, segment.gap_percent, segment.longest_gap_m) == (60, 60, 30)
    parts = [shape(part.model_dump()) for part in segment.gap_parts]
    assert [part.bounds for part in parts] == [(30, 0, 60, 0), (80, 0, 100, 0), (0, 0, 10, 0)]
    assert sum(part.length for part in parts) == segment.gap_m


def test_outside_trees_affect_both_ends_and_distant_points_do_not():
    segment, = scan([(-2, 0), (106, 0), (50, 11)])
    assert segment.gap_m == segment.longest_gap_m == 88
    assert shape(segment.gap_parts[0].model_dump()).equals(line(8, 96))


def test_overlapping_and_coincident_buffers_are_counted_once():
    first, = scan([(20, 0), (25, 0), (25, 0)])
    second, = scan([(25, 0), (20, 0)])
    assert first == second
    assert first.gap_m == 75 and first.longest_gap_m == 65


def test_short_road_fully_covered_has_a_zero_measurement():
    covered, = scan([(50, 0)], road=line(50, 50.05))
    assert covered.length_in_area_m == pytest.approx(0.05)
    assert covered.gap_m == covered.longest_gap_m == covered.gap_percent == 0
    assert covered.gap_parts == ()


def test_short_road_without_nearby_trees_is_retained():
    clear, = scan([(80, 0)], road=line(50, 50.05))
    assert clear.gap_m == clear.length_in_area_m == clear.longest_gap_m
    assert clear.gap_percent == pytest.approx(100)


def test_tangent_does_not_break_continuity():
    segment, = scan([(50, 10)])
    assert segment.gap_m == segment.longest_gap_m == 100
    assert len(segment.gap_parts) == 1


def test_diagonal_chord_matches_circle_with_buffer_tolerance():
    # A 10 m circle at perpendicular distance 6 m covers a 16 m chord.
    segment, = scan([(50, 6)])
    assert segment.gap_m == pytest.approx(100 - 2 * sqrt(10**2 - 6**2), abs=0.002)
    assert segment.longest_gap_m == pytest.approx(42, abs=0.001)


@pytest.mark.parametrize("selection", [
    SITE.difference(box(30, -2, 60, 2)),
    MultiPolygon([box(0, -1, 30, 1), box(60, -1, 100, 1)]),
])
def test_disconnected_scope_does_not_join_separate_lengths(selection):
    segment, = scan([(200, 0)], area=selection)
    assert (segment.length_in_area_m, segment.gap_m, segment.longest_gap_m) == (70, 70, 40)
    assert len(segment.gap_parts) == 2


def test_only_positive_length_counts_even_for_mixed_intersections():
    assert scan([(20, 0)], road=line(-10, 0)) == ()
    assert scan([(20, 0)], road=line(-10, -5)) == ()
    # A point at the corner and a separate length inside the same scope.
    road = LineString([(-5, 5), (0, 5), (0, 10), (10, 10), (10, 0)])
    segment, = scan([(80, 0)], road=road)
    assert segment.length_in_area_m == segment.gap_m == segment.longest_gap_m == 5


def test_bends_measure_along_the_centreline_and_keep_ids_separate():
    roads = layer({"S3": line(0, 6), "S2": line(6, 12),
                   "S1": LineString([(0, 0), (5, 0), (5, 5)])})
    rows = road_gaps(SITE, roads, layer({"T": Point(50, 0)}), GapSettings(radius_m=2))
    assert [(r.seg_id, r.longest_gap_m) for r in rows] == [("S1", 10), ("S2", 6), ("S3", 6)]


def test_closed_road_wraps_at_start_vertex():
    road = LineString([(10, 0), (20, 0), (20, 4), (10, 4), (10, 0)])
    segment, = scan([(15, 0)], radius=1, road=road)
    assert segment.length_in_area_m == 28 and segment.longest_gap_m == segment.gap_m == 26


def test_return_to_junction_preserves_source_order():
    road = LineString([(0, 0), (5, 0), (10, 0), (10, 4), (5, 4), (5, 0)])
    segment, = scan([(80, 0)], road=road)
    assert segment.gap_m == segment.longest_gap_m == 23
    assert shape(segment.gap_parts[0].model_dump()).equals_exact(road, 1e-9)


def test_covered_loop_cannot_shortcut_through_shared_vertex():
    road = LineString([(0, 0), (5, 0), (10, 0), (10, 4), (5, 4), (5, 0), (5, -4)])
    segment, = scan([(10, 2)], radius=1, road=road)
    assert segment.gap_m == 25 and segment.longest_gap_m == 14
    assert [shape(p.model_dump()).length for p in segment.gap_parts] == [14, 11]


def test_self_crossing_and_retraced_lines():
    crossing = LineString([(1, 0), (5, 4), (1, 4), (5, 0)])
    segment, = scan([(80, 0)], road=crossing)
    assert segment.longest_gap_m == pytest.approx(crossing.length)
    assert len(segment.gap_parts) == 1
    retraced = LineString([(1, 0), (2, 0), (1, 0), (1, 4)])
    segment, = scan([(80, 0)], road=retraced)
    assert segment.length_in_area_m == segment.gap_m == 5
    assert segment.longest_gap_m == 4


@pytest.mark.parametrize("radius", [0, -1, True, "10", float("inf"), float("nan")])
def test_reject_bad_radii_before_loading_data(radius, monkeypatch):
    monkeypatch.setattr("geospatial_ai.orchestration.discovery.load_config",
                        lambda *_: pytest.fail("Unexpected data read"))
    with pytest.raises(ValidationError):
        discover_qtsc_gaps(WHOLE, grants=set(), radius_m=radius)


@pytest.mark.parametrize("trees", [
    layer({}), layer({"T": line(1, 3)}), layer({"T": Point(1, 2, 3)}),
    gpd.GeoSeries([Point(106, 10)], index=["T"], crs=4326),
])
def test_invalid_tree_layer_never_yields_a_full_gap(trees):
    with pytest.raises(ValueError):
        road_gaps(SITE, layer({"S": line(0, 5)}), trees, GapSettings(radius_m=1))


def test_duplicate_road_segment_ids_are_rejected():
    roads = gpd.GeoSeries([line(1, 2), line(3, 4)], index=["S", "S"], crs=CRS)
    with pytest.raises(ValueError, match="unique"):
        road_gaps(SITE, roads, layer({"T": Point(1, 0)}), GapSettings(radius_m=1))


@pytest.fixture
def context(monkeypatch):
    # Keep the real catalog and permission checks, supplying only synthetic features.
    config = adapter.load_config()
    grants = {role: (spec.dataset_id, spec.dataset_version) for role, spec in config.layers.items()}
    sources = {
        "roads": layer({"S": LineString([(678000, 1200300), (678100, 1200300)])}),
        "trees": layer({"T": Point(678050, 1200300)}),
    }
    seen = []

    def read(root, metadata, key):
        seen.append(metadata.role)
        if metadata.role == "roads":
            assert key == "seg_id"
        if metadata.role not in sources:
            raise FileNotFoundError("Private source path")
        return sources[metadata.role]

    monkeypatch.setattr(adapter, "_read_source", read)
    return grants, sources, seen


def selection(x, y, width=20):
    web = Transformer.from_crs(CRS, 4326, always_xy=True)
    polygon = transform(box(x, y, x + width, y + 10), web.transform, interleaved=False)
    return DiscoveryRequest(scope="polygon", polygon=mapping(polygon))


def test_change_radius_and_area_with_off_selection_point(context):
    roles, _, seen = context
    grants = set(roles.values())
    first = discover_qtsc_gaps(WHOLE, grants=grants)
    assert first.status == "evaluated" and seen == ["roads", "trees"]
    assert first.settings.radius_m == 10 and first.settings.quad_segs == 64
    assert first.segments[0].gap_m == 80 and first.segments[0].longest_gap_m == 40
    assert {item.dataset.role for item in first.discovery.layers} == {"boundary", "roads", "trees"}
    assert GapResult.model_validate_json(first.model_dump_json()) == first
    second = discover_qtsc_gaps(WHOLE, radius_m=15, grants=grants)
    assert second.segments[0].gap_m == 70
    sub = discover_qtsc_gaps(selection(678025, 1200295), grants=grants)
    assert sub.discovery.layers[-1].candidates_in_area == 0
    assert sub.segments[0].length_in_area_m == pytest.approx(20)
    assert sub.segments[0].gap_m == pytest.approx(15)
    assert sub.segments[0].gap_percent == pytest.approx(75)


@pytest.mark.parametrize("role", ["trees", "roads"])
def test_missing_and_denied_are_identical_and_never_reuse_previous_data(context, role):
    roles, sources, seen = context
    assert discover_qtsc_gaps(WHOLE, grants=set(roles.values())).segments
    del sources[role]
    missing = discover_qtsc_gaps(WHOLE, grants=set(roles.values()))
    seen.clear()
    del roles[role]
    denied = discover_qtsc_gaps(WHOLE, grants=set(roles.values()))
    assert role not in seen and missing == denied
    assert denied.status == "blocked" and denied.segments == ()
    assert denied.discovery.analyses[0].blockers == (UNAVAILABLE,)
    assert role not in denied.model_dump_json() and "Private" not in denied.model_dump_json()


def test_empty_area_fully_covered_and_outside_have_distinct_results(context):
    roles, _, seen = context
    grants = set(roles.values())
    covered = discover_qtsc_gaps(selection(678047, 1200295, 5), grants=grants)
    assert covered.status == "evaluated" and covered.segments[0].gap_m == 0
    empty = discover_qtsc_gaps(selection(678010, 1200310), grants=grants)
    assert empty.status == "no_targets" and not empty.segments
    seen.clear()
    outside = discover_qtsc_gaps(selection(680000, 1200300), grants=grants)
    assert outside.status == "blocked" and outside.discovery.area is None and not seen


def test_default_application_grants_do_not_authorize_new_sources():
    grants = set(json.loads((adapter.ROOT / "configs/qtsc_demo_grants.json").read_text()).items())
    result = discover_qtsc_gaps(WHOLE, grants=grants)
    assert result.status == "blocked" and not result.segments
    assert "trees" not in result.model_dump_json() and "roads" not in result.model_dump_json()
