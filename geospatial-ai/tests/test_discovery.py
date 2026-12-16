"""B06.1 tests. Extra roles use synthetic data and isolated in-memory grants."""

import json
from hashlib import sha256

import geopandas as gpd
import pytest
from pydantic import ValidationError
from pyproj import Transformer
from shapely import LineString, Point, box, transform
from shapely.geometry import mapping, shape

from geospatial_ai.adapters import qtsc_discovery as adapter
from geospatial_ai.orchestration.discovery import (
    INVALID, NO_COVERAGE, NO_TARGET, UNAVAILABLE, discover_area, discover_qtsc,
)
from geospatial_ai.schemas.discovery import DiscoveryRequest, DiscoveryResult
from geospatial_ai.schemas.dataset import CatalogSchema, TimeWindow
from geospatial_ai.semantic.catalog import LocalCatalog
from geospatial_ai.spatial.discovery import select_area

CONFIG = adapter.load_config()
METRES = CONFIG.working_crs
WEB = Transformer.from_crs(METRES, 4326, always_xy=True)
WHOLE = DiscoveryRequest(scope="whole_site")
B01_GRANTS = set(json.loads((adapter.ROOT / "configs/qtsc_demo_grants.json").read_text()).items())


def polygon_request(surface):
    wgs = transform(surface, WEB.transform, interleaved=False)
    return DiscoveryRequest(scope="polygon", polygon=mapping(wgs))


def by_role(result):
    return {layer.dataset.role: layer for layer in result.layers}


def blockers(result):
    return {check.analysis: check.blockers for check in result.analyses}


@pytest.mark.parametrize("ring", [
    [], [(0, 0), (1, 0), (0, 1)], [(0, 0), (1, 0), (1, 1), (0, 1)],
    [(0, 0), (1, 1), (1, 0), (0, 1), (0, 0)],
    [(0, 0), (1, 0), (2, 0), (0, 0)],
    [(0, 0), (1, 0), (0, 1, 2), (0, 0)],
    [(10, 106), (11, 106), (10, 107), (10, 106)],
    [(0, 0), (181, 0), (0, 1), (0, 0)],
    [(0, 0), (float("nan"), 0), (0, 1), (0, 0)],
    [(179, 0), (-179, 0), (179, 1), (179, 0)],
])
def test_invalid_polygon(ring):
    with pytest.raises(ValidationError):
        DiscoveryRequest(scope="polygon", polygon={"type": "Polygon", "coordinates": [ring]})


@pytest.mark.parametrize("payload", [
    {}, {"scope": "polygon"}, {"scope": "whole_site", "polygon": mapping(box(0, 0, 1, 1))},
    {"scope": "whole_site", "crs": "EPSG:32648"}, {"scope": "whole_site", "grants": []},
    {"scope": "polygon", "polygon": mapping(Point(106, 10))},
])
def test_request_cannot_override_source_context(payload):
    with pytest.raises(ValidationError):
        DiscoveryRequest.model_validate(payload)


def test_metric_area_clipping_holes_and_disconnected_parts():
    site = box(678000, 1200300, 678100, 1200400)
    partial = polygon_request(box(678050, 1200320, 678150, 1200380))
    selected, projected = select_area(partial, site, METRES)
    assert selected.clipped and selected.area_m2 == pytest.approx(3000, abs=0.01)
    assert projected.bounds == pytest.approx((678050, 1200320, 678100, 1200380), abs=0.001, rel=0)
    outer = box(678010, 1200310, 678090, 1200390)
    hole = box(678020, 1200320, 678030, 1200330)
    selected, _ = select_area(polygon_request(outer.difference(hole)), site, METRES)
    assert not selected.clipped and selected.area_m2 == pytest.approx(6300, abs=0.01)
    assert len(selected.geometry.coordinates) == 2
    split = site.difference(box(678040, 1200320, 678060, 1200410))
    strip = box(678010, 1200340, 678090, 1200370)
    selected, _ = select_area(polygon_request(strip), split, METRES)
    assert selected.geometry.type == "MultiPolygon"
    assert selected.area_m2 == pytest.approx(1800, abs=0.01)


def test_shared_boundary_has_no_area():
    site = box(678000, 1200300, 678100, 1200400)
    touching = box(678100, 1200300, 678150, 1200400)
    assert select_area(polygon_request(touching), site, METRES) is None


def test_actual_b01_grants_and_round_trip():
    result = discover_qtsc(WHOLE, grants=B01_GRANTS)
    assert result.area.area_m2 == pytest.approx(468147.93, abs=0.01)
    assert not result.area.clipped
    assert shape(result.area.geometry.model_dump()).contains(Point(106.62875675, 10.85410986))
    assert set(by_role(result)) == {"boundary", "buildings"}
    assert by_role(result)["buildings"].candidates_in_area == 209
    assert all(check.blockers for check in result.analyses)
    payload = result.model_dump_json()
    assert DiscoveryResult.model_validate_json(payload) == result
    for name in ("parking", "trees", "roads", "pedestrian_routes", "underground_utilities"):
        assert name not in payload


def test_missing_or_hidden_boundary_stops_before_io(monkeypatch):
    monkeypatch.setattr(adapter, "read_demo_layer", lambda *_: pytest.fail("Access denied"))
    denied = discover_qtsc(WHOLE, grants=set())
    empty = LocalCatalog(CatalogSchema(schema_version="1.0", datasets=()), grants=set())
    missing = discover_area(WHOLE, config=CONFIG, catalog=empty)
    assert denied == missing and denied.area is None and denied.area_blocker == UNAVAILABLE
    assert not denied.layers and "boundary" not in denied.model_dump_json()


def test_outside_real_site_inside_envelope_stops_after_boundary(monkeypatch):
    seen = []
    original = adapter.read_demo_layer

    def record(folder, match):
        seen.append(match.requirement.role)
        return original(folder, match)

    monkeypatch.setattr(adapter, "read_demo_layer", record)
    request = polygon_request(box(677474, 1200694, 677476, 1200696))
    result = discover_qtsc(request, grants=B01_GRANTS)
    assert seen == ["boundary"]
    assert result.area is None and result.area_blocker and not result.layers
    assert all(not a.available for a in result.analyses)


@pytest.fixture
def synthetic(monkeypatch):
    def web(geom):
        return transform(geom, WEB.transform, interleaved=False)

    sources = {
        "roads": [LineString([(677980, 1200300), (678020, 1200300)])],
        "trees": [Point(678012, 1200300)],
        "parking": [web(box(678030, 1200300, 678040, 1200310))],
        "pedestrian_routes": [web(LineString([(678012, 1200300), (678015, 1200300)]))],
    }
    frames = {
        role: gpd.GeoSeries(items, index=["fixture"], crs=CONFIG.layers[role].crs)
        for role, items in sources.items()
    }

    def read(root, layer, key):
        if layer.role not in frames:
            pytest.fail("Attempt to read a restricted layer")
        if layer.role == "roads":
            assert key == "seg_id"
        return frames[layer.role]

    monkeypatch.setattr(adapter, "_read_source", read)
    grants = B01_GRANTS | {
        (CONFIG.layers[r].dataset_id, CONFIG.layers[r].dataset_version) for r in sources
    }
    return frames, grants


def test_recompute_area_and_preserve_buffer_inputs(synthetic):
    _, grants = synthetic
    full = discover_qtsc(WHOLE, grants=grants)
    assert len(full.layers) == 6 and all(a.available for a in full.analyses)
    assert by_role(full)["pedestrian_routes"].dataset.status == "simulated"
    sub = discover_qtsc(polygon_request(box(677990, 1200290, 678010, 1200310)), grants=grants)
    assert sub.area.area_m2 == pytest.approx(400, abs=0.01) and not sub.area.clipped
    assert by_role(sub)["trees"].candidates_in_area == 0
    assert by_role(sub)["roads"].candidates_in_area == 1
    assert blockers(sub) == {"spatial_conflict": (NO_TARGET,), "spatial_gap": (), "cross_layer": ()}


def test_revocation_hides_names_and_keeps_independent_checks(synthetic):
    frames, grants = synthetic
    del frames["trees"]
    spec = CONFIG.layers["trees"]
    grants.remove((spec.dataset_id, spec.dataset_version))
    result = discover_qtsc(WHOLE, grants=grants)
    assert "trees" not in result.model_dump_json()
    assert blockers(result) == {
        "spatial_conflict": (), "spatial_gap": (UNAVAILABLE,), "cross_layer": (UNAVAILABLE,),
    }


@pytest.mark.parametrize("change", [
    {"source": "different"}, {"dataset_version": "0" * 64}, {"crs": "EPSG:4326"},
    {"fields": {"id": None}}, {"areas": ("Elsewhere",)}, {"quality": "empty"},
    {"coverage": TimeWindow(start="2020-01-01T00:00:00Z")}, {"status": "unknown"},
])
def test_incompatible_catalog_never_reads_source(change, monkeypatch):
    spec = CONFIG.layers["roads"]
    meta = adapter.DatasetMetadata(
        **spec.model_dump(exclude={"id_field"}), role="roads", fields={"seg_id": None},
        areas=("QTSC",), coverage=TimeWindow(start=CONFIG.snapshot), quality="usable",
    ).model_copy(update=change)
    catalog = LocalCatalog(CatalogSchema(schema_version="1.0", datasets=(meta,)),
                           grants={(meta.dataset_id, meta.dataset_version)})
    monkeypatch.setattr(adapter, "_read_source", lambda *_: pytest.fail("Incompatible catalog"))
    with pytest.raises(LookupError):
        adapter.read_layer(CONFIG, catalog, "roads")


@pytest.mark.parametrize("points,keys,crs,reason", [
    ([], [], METRES, INVALID),
    ([Point(678000, 1200300)] * 2, ["T", "T"], METRES, INVALID),
    ([Point(678000, 1200300)], ["  "], METRES, INVALID),
    ([Point(678000, 1200300)], ["T"], "EPSG:4326", INVALID),
    ([Point(678000, 1200300, 0)], ["T"], METRES, INVALID),
    ([Point(677475, 1200695)], ["T"], METRES, NO_COVERAGE),
])
def test_bad_source_blocks_only_dependent_checks(synthetic, points, keys, crs, reason):
    frames, grants = synthetic
    frames["trees"] = gpd.GeoSeries(points, index=keys, crs=crs)
    result = discover_qtsc(WHOLE, grants=grants)
    assert "trees" not in by_role(result)
    assert blockers(result) == {"spatial_conflict": (), "spatial_gap": (reason,), "cross_layer": (reason,)}


def test_missing_or_stale_file_fails_before_gdal(tmp_path, monkeypatch):
    monkeypatch.setattr(adapter.pyogrio, "read_dataframe", lambda *_a, **_kw: pytest.fail("Stale file"))
    config = CONFIG.model_copy(deep=True)
    spec = config.layers["parking"]
    spec.source = "fixture.geojson"
    catalog = adapter.discovery_catalog(config, grants={(spec.dataset_id, spec.dataset_version)})
    with pytest.raises(FileNotFoundError):
        adapter.read_layer(config, catalog, "parking", tmp_path)
    (tmp_path / spec.source).write_bytes(b"changed")
    with pytest.raises(ValueError, match="version"):
        adapter.read_layer(config, catalog, "parking", tmp_path)


def test_route_identity_bound_to_filename_and_contents(tmp_path):
    path = tmp_path / "route-01.geojson"
    raw = json.dumps({
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {"source": "qtsc-traffic-route", "units": "WGS84"},
            "geometry": mapping(LineString([(106, 10), (106.1, 10)])),
        }],
    }).encode()
    path.write_bytes(raw)
    version = sha256(b"route-01.geojson\x00" + sha256(raw).digest()).hexdigest()
    pattern = tmp_path / "route-*.geojson"
    routes = adapter._routes(pattern, version)
    assert list(routes.index) == [path.name] and routes.crs.to_epsg() == 4326
    path.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="collection"):
        adapter._routes(pattern, version)
    path.write_bytes(raw)
    path.rename(tmp_path / "route-02.geojson")
    with pytest.raises(ValueError, match="collection"):
        adapter._routes(pattern, version)


def test_real_site_clips_an_enclosing_polygon():
    request = polygon_request(box(677400, 1199900, 678500, 1200800))
    result = discover_qtsc(request, grants=B01_GRANTS)
    assert result.area.clipped and result.area.area_m2 == pytest.approx(468147.93, abs=0.01)
    assert by_role(result)["buildings"].candidates_in_area == 209
