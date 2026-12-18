"""B06.2 hand-computed geometry cases and access-scoped orchestration."""

import json

import geopandas as gpd
import pytest
from pyproj import Transformer
from shapely import MultiPolygon, Point, box, transform
from shapely.geometry import mapping, shape

from geospatial_ai.adapters import qtsc_discovery as adapter
from geospatial_ai.orchestration.discovery import UNAVAILABLE, discover_qtsc_conflicts
from geospatial_ai.schemas.conflict import ConflictResult
from geospatial_ai.schemas.discovery import DiscoveryRequest
from geospatial_ai.spatial.conflict import parking_overlaps

CRS = "EPSG:32648"
SITE = box(0, 0, 100, 100)
LOT = box(0, 0, 10, 10)
WHOLE = DiscoveryRequest(scope="whole_site")


def layer(features):
    return gpd.GeoSeries(features, crs=CRS)


def scan(footprints, *, area=SITE, lots=None):
    return parking_overlaps(area, layer(lots if lots is not None else {"P": LOT}), layer(footprints))


def test_overlapping_footprints_preserve_ids_without_double_counting():
    # 6 x 8 + 5 x 8 - 2 x 8 = 72, even with an exact duplicate footprint.
    checked, (hit,) = scan({
        "B2": box(5, 1, 12, 9), "B1": box(1, 1, 7, 9),
        "B3": box(1, 1, 7, 9), "touch": box(10, 0, 11, 1),
    })
    assert checked == 1
    assert hit.parking_id == "P" and hit.building_ids == ("B1", "B2", "B3")
    assert (hit.parking_in_area_m2, hit.overlap_m2, hit.overlap_percent) == (100, 72, 72)
    assert hit.status == "review" and hit.rank == 1 and hit.crs == CRS
    assert shape(hit.overlap_geometry.model_dump()).equals(box(1, 1, 10, 9))


def test_denominator_and_building_ids_are_local_to_selection():
    checked, (hit,) = scan({"in": box(4, 0, 9, 10), "out": box(7, 0, 8, 3)},
                           area=box(2, 2, 6, 8))
    assert checked == 1 and hit.building_ids == ("in",)
    assert (hit.parking_in_area_m2, hit.overlap_m2, hit.overlap_percent) == (24, 12, 50)
    assert shape(hit.overlap_geometry.model_dump()).equals(box(4, 2, 6, 8))


@pytest.mark.parametrize("building", [
    box(10, 3, 12, 6), box(10, 10, 11, 11), box(12, 12, 15, 15),
])
def test_edge_point_and_disjoint_do_not_produce_findings(building):
    assert scan({"B": building}) == (1, ())


def test_parking_only_touching_scope_is_not_a_denominator():
    assert scan({"B": LOT}, area=box(10, 0, 15, 10)) == (0, ())


def test_holes_and_mixed_contacts_are_preserved_as_area_only():
    area = MultiPolygon([LOT.difference(box(1, 1, 3, 3)), box(20, 0, 30, 10)])
    _, (hit,) = scan({"B": box(0, 0, 20, 10)}, area=area, lots={"P": SITE})
    geometry = shape(hit.overlap_geometry.model_dump())
    assert geometry.geom_type == "Polygon" and not geometry.covers(Point(2, 2))
    assert geometry.area == hit.overlap_m2 == 96 and hit.parking_in_area_m2 == 196
    assert hit.overlap_percent == pytest.approx(100 * 96 / 196)


def test_multipart_overlap_and_full_coverage():
    area = MultiPolygon([box(0, 0, 2, 10), box(8, 0, 10, 10)])
    _, (hit,) = scan({"A": LOT}, area=area)
    assert hit.overlap_geometry.type == "MultiPolygon"
    assert hit.overlap_m2 == 40 and hit.overlap_percent == 100
    assert shape(hit.overlap_geometry.model_dump()).equals(area)


def test_ranking_uses_area_not_percentage_and_keeps_equal_ranks():
    lots = {"Z": box(0, 0, 10, 10), "B": box(11, 0, 15, 5), "A": box(16, 0, 19, 5),
            "C": box(20, 0, 21, 1)}
    buildings = {"big": box(0, 0, 10, 5), "small": box(12, 0, 21, 5)}
    checked, hits = scan(buildings, lots=lots)
    assert checked == 4
    assert [(h.rank, h.parking_id, h.overlap_m2) for h in hits] == [
        (1, "Z", 50), (2, "A", 15), (2, "B", 15), (4, "C", 1),
    ]
    assert hits[0].overlap_percent == 50 and hits[1].overlap_percent == 100
    assert scan(buildings, lots=dict(reversed(lots.items()))) == (checked, hits)


def test_boundary_noise_does_not_count_or_erase_a_real_patch():
    strip = box(10 - 1e-9, 0, 11, 4)
    assert scan({"A": strip}) == (1, ())
    patch = box(9.999, 5, 10.001, 5.001)
    _, (hit,) = scan({"A": MultiPolygon([strip, patch])})
    assert hit.overlap_m2 == pytest.approx(1e-6)
    assert shape(hit.overlap_geometry.model_dump()).is_valid


def test_small_positive_intersection_is_not_rounded_away():
    _, (hit,) = scan({"A": box(9.99999, 0, 11, 1)})
    assert hit.overlap_m2 == pytest.approx(0.00001)


def test_wrong_units_or_duplicate_ids_fail_closed():
    with pytest.raises(ValueError, match="32648"):
        parking_overlaps(SITE, gpd.GeoSeries([LOT], crs=4326), layer({"B": SITE}))
    with pytest.raises(ValueError, match="unique"):
        parking_overlaps(SITE, layer({"P": LOT}), gpd.GeoSeries([LOT, SITE], index=["A", "A"], crs=CRS))


@pytest.mark.parametrize("bad", [{}, {"B": Point(1, 1)}, {"B": box(0, 0, 0, 0)}])
def test_missing_or_invalid_footprints_do_not_mean_no_overlap(bad):
    with pytest.raises(ValueError, match="polygon"):
        scan(bad)


@pytest.fixture
def inputs(monkeypatch):
    """Replace only feature reads, preserving B06.1 catalog and grant checks."""
    config = adapter.load_config()
    site = box(677900, 1200200, 678100, 1200400)
    lots = {"P": box(678000, 1200300, 678010, 1200310)}
    buildings = {"B": box(678005, 1200300, 678015, 1200310)}
    sources = {"boundary": {"S": site}, "parking": lots, "buildings": buildings}
    seen = []
    original = adapter.read_layer

    def read(cfg, catalog, role, root):
        match = catalog.query(cfg.requirement(role))
        if not match.candidates:
            return original(cfg, catalog, role, root)
        seen.append(role)
        if role not in sources:
            raise FileNotFoundError("Do not expose private paths.")
        return match.candidates[0], layer(sources[role])

    monkeypatch.setattr("geospatial_ai.orchestration.discovery.read_layer", read)
    grants = {role: (spec.dataset_id, spec.dataset_version) for role, spec in config.layers.items()}
    return sources, seen, grants


def selection(x, y, width=10):
    web = Transformer.from_crs(CRS, 4326, always_xy=True)
    surface = transform(box(x, y, x + width, y + 10), web.transform, interleaved=False)
    return DiscoveryRequest(scope="polygon", polygon=mapping(surface))


def test_single_read_per_layer_and_scope_recalculation(inputs):
    _, seen, grants = inputs
    full = discover_qtsc_conflicts(WHOLE, grants=set(grants.values()))
    assert seen == ["boundary", "parking", "buildings"]
    assert full.status == "evaluated" and full.targets_checked == 1
    assert full.findings[0].overlap_percent == 50
    assert ConflictResult.model_validate_json(full.model_dump_json()) == full
    sub = discover_qtsc_conflicts(selection(678004, 1200300, 4), grants=set(grants.values()))
    assert sub.findings[0].parking_in_area_m2 == pytest.approx(40)
    assert sub.findings[0].overlap_percent == pytest.approx(75)
    assert sub.discovery.area.area_m2 == pytest.approx(40)


def test_missing_and_denied_are_indistinguishable(inputs):
    sources, seen, grants = inputs
    del sources["parking"]
    missing = discover_qtsc_conflicts(WHOLE, grants=set(grants.values()))
    seen.clear()
    del grants["parking"]
    denied = discover_qtsc_conflicts(WHOLE, grants=set(grants.values()))
    assert "parking" not in seen and denied == missing
    assert denied.status == "blocked" and denied.targets_checked is None
    assert not denied.findings and denied.discovery.analyses[0].blockers == (UNAVAILABLE,)
    assert "parking" not in denied.model_dump_json() and "private" not in denied.model_dump_json()


def test_revoked_building_grant_prevents_reuse(inputs):
    _, seen, grants = inputs
    assert discover_qtsc_conflicts(WHOLE, grants=set(grants.values())).findings
    seen.clear()
    del grants["buildings"]
    denied = discover_qtsc_conflicts(WHOLE, grants=set(grants.values()))
    assert "buildings" not in seen and "buildings" not in denied.model_dump_json()
    assert denied.status == "blocked" and not denied.findings
    empty = discover_qtsc_conflicts(selection(677950, 1200300), grants=set(grants.values()))
    assert empty.status == "blocked" and empty.targets_checked is None


def test_no_target_no_overlap_and_outside_are_distinct(inputs):
    _, seen, roles = inputs
    grants = set(roles.values())
    empty = discover_qtsc_conflicts(selection(677950, 1200300), grants=grants)
    assert empty.status == "no_targets" and empty.targets_checked == 0
    clear = discover_qtsc_conflicts(selection(678000, 1200300, 3), grants=grants)
    assert clear.status == "evaluated" and clear.targets_checked == 1 and not clear.findings
    seen.clear()
    outside = discover_qtsc_conflicts(selection(678500, 1200300), grants=grants)
    assert seen == ["boundary"] and outside.status == "blocked"
    assert outside.discovery.area is None and outside.targets_checked is None


def test_current_local_grants_cannot_read_unlisted_parking():
    grants = set(json.loads((adapter.ROOT / "configs/qtsc_demo_grants.json").read_text()).items())
    result = discover_qtsc_conflicts(WHOLE, grants=grants)
    assert result.status == "blocked" and not result.findings
    assert "parking" not in result.model_dump_json()
