"""B03 HTTP contract and independent checks against the offline B02 path."""

import json
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import httpx
import pytest
from pyproj import Transformer
from shapely import transform
from shapely.geometry import box, mapping, shape

from geospatial_ai.api.app import ROOT, app, create_app
from geospatial_ai.orchestration.pole import evaluate_demo_pole
from geospatial_ai.schemas.canonical import CanonicalDataSchema
from geospatial_ai.schemas.pole import PolePoint, PoleRules
from geospatial_ai.semantic.catalog import LocalCatalog

pytestmark = pytest.mark.anyio
QUESTION = {"question": "Can I install a utility pole here?"}
ACTION = {"action": "evaluate_utility_pole"}
A = {"type": "Point", "coordinates": [106.62875675019478, 10.854109865341961]}
FOLDER = ROOT / "data/demo/qtsc-v1"
CONFIG = ROOT / "configs"
GRANTS = "qtsc_demo_grants.json"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def client_for(application):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test")


@pytest.fixture
async def client():
    async with client_for(app) as connection:
        yield connection


@pytest.fixture
def snapshot():
    if not FOLDER.exists():
        pytest.skip("Build the private B01 snapshot for local GIS integration checks.")
    return FOLDER


@pytest.mark.parametrize("body", [ACTION, QUESTION, {"question": "Can I place a power pole at QTSC?"}])
async def test_missing_point_asks_for_selection(client, body):
    response = await client.post("/analyze", json={**body, "request_id": "selection-1"})
    result = response.json()
    assert response.status_code == 200 and result["status"] == "needs_input"
    assert result["field"] == "point" and result["request_id"] == "selection-1"
    assert "Select a point" in result["message"] and "checks" not in result


@pytest.mark.parametrize("question", [
    "Where can I install a power pole?", "Can I install two utility poles here?",
    "Can I install a utility pole in Hanoi?", "Can I install a utility pole in Zone C?",
    "Can I install a utility pole here with a 10 m buffer?",
    "I want to plant 50 trees at QTSC to improve the walking experience.",
    "Do not install a utility pole here.", "Can I install a utility pole here in 2030?",
])
async def test_unhandled_intents_do_not_trigger_analysis(client, question):
    response = await client.post("/analyze", json={"question": question, "point": A})
    assert response.status_code == 200 and response.json()["status"] == "unsupported"
    assert "geojson" not in response.json()


async def test_ambiguous_task_needs_confirmation(client):
    response = await client.post("/analyze", json={"question": "Install a utility pole.", "point": A})
    assert response.json()["status"] == "needs_input" and response.json()["field"] == "action"


@pytest.mark.parametrize("invalid", [
    {}, {"question": "  "}, {**ACTION, **QUESTION}, {"action": "install_tree"},
    {**ACTION, "grants": ["all"]}, {**ACTION, "crs": "EPSG:32648"},
    {**ACTION, "point": {"type": "LineString", "coordinates": [[0, 1], [1, 2]]}},
    {**ACTION, "point": {**A, "coordinates": [10.85, 106.62]}},
    {**ACTION, "point": {**A, "coordinates": [678041, 1200325]}},
    {**ACTION, "point": {**A, "coordinates": [106, 10, 0]}},
    {**ACTION, "point": {**A, "coordinates": [True, 10]}},
    {**ACTION, "point": {**A, "coordinates": ["106", 10]}},
    {**ACTION, "point": {**A, "crs": "EPSG:3857"}},
])
async def test_invalid_body_is_rejected(client, invalid):
    response = await client.post("/analyze", json=invalid)
    assert response.status_code == 422 and response.json()["detail"]
    assert "geojson" not in response.json()


async def test_nonfinite_number_is_rejected_without_echo(client):
    response = await client.post(
        "/analyze", headers={"Content-Type": "application/json"},
        content='{"action":"evaluate_utility_pole","point":{"type":"Point","coordinates":[NaN,10]}}',
    )
    assert response.status_code == 422 and "NaN" not in response.text


async def test_openapi_and_angular_preflight(client):
    description = (await client.get("/openapi.json")).json()
    assert "/analyze" in description["paths"]
    for origin, expected in (("http://localhost:4200", 200), ("https://example.org", 400)):
        response = await client.options("/analyze", headers={
            "Origin": origin, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        })
        assert response.status_code == expected
        assert response.headers.get("access-control-allow-origin") == (origin if expected == 200 else None)


async def test_map_and_question_match_and_have_independent_run_ids(client, snapshot):
    results = []
    for i, payload in enumerate([QUESTION, ACTION, {"question": "Check a utility pole at this point."}]):
        response = await client.post("/analyze", json={**payload, "request_id": str(i), "point": A})
        result = response.json()
        assert result["status"] == "evaluated" and result.pop("request_id") == str(i)
        results.append(result)
    assert len({r.pop("run_id") for r in results}) == len(results)
    assert results[0] == results[1] == results[2]


@pytest.mark.parametrize(("x", "y"), [
    (678041, 1200325), (678045, 1200325), (678011, 1200258), (677475, 1200695),
])
async def test_geojson_tracks_b02_evidence(client, snapshot, x, y):
    grants = set(json.loads((CONFIG / GRANTS).read_text()).items())
    direct = evaluate_demo_pole(
        PolePoint(crs="EPSG:32648", coordinates=(x, y)),
        PoleRules.model_validate_json((CONFIG / "pole_demo_rules.json").read_bytes()),
        folder=snapshot, catalog=LocalCatalog.from_json(snapshot / "catalog.json", grants=grants),
        area="QTSC", crs="EPSG:32648", snapshot=datetime.fromisoformat("2026-12-15T12:00:00+07:00"),
    )
    lon, lat = Transformer.from_crs(32648, 4326, always_xy=True).transform(x, y)
    point = {"type": "Point", "coordinates": [lon, lat]}
    response = await client.post("/analyze", json={**QUESTION, "point": point})
    result = response.json()
    assert response.status_code == 200 and result["measurement_crs"] == "EPSG:32648"
    assert result["rule_version"] == direct.rules.version
    assert result["geojson"]["type"] == "FeatureCollection"
    items = result["geojson"]["features"]
    features = {f["id"]: f for f in items}
    assert len(features) == len(items) and features["proposal"]["geometry"] == point
    assert ".gpkg" not in response.text and "configs/" not in response.text
    to_metres = Transformer.from_crs(4326, 32648, always_xy=True)
    for feature in items:
        geom = shape(feature["geometry"])
        assert geom.is_valid and feature["type"] == "Feature"
        west, south, east, north = geom.bounds
        assert 106 < west <= east < 107 and 10 < south <= north < 11
        if geom.geom_type == "Polygon":
            assert geom.exterior.is_ccw
    for name in ("site", "utility_2d", "building_2d", "clearance_3d"):
        actual, expected = result["checks"][name], getattr(direct, name)
        assert actual["status"] == expected.status and actual["threshold_m"] == expected.threshold_m
        assert actual["nearest_m"] == pytest.approx(expected.nearest_m, abs=1e-6)
        linked = [features[key] for key in actual["feature_ids"]]
        assert all(f["properties"]["check"] == name for f in linked)
        for evidence in expected.evidence:
            key = evidence.feature.feature_id
            assert key in actual["feature_ids"]
            source = features[key]["properties"]
            assert source["dataset_version"] == evidence.feature.provenance.dataset_version
            assert source["distance_m"] == pytest.approx(evidence.distance_m, abs=1e-6)
            witness, = [f for f in linked if f["properties"].get("target_id") == key]
            measurement = transform(shape(witness["geometry"]), to_metres.transform, interleaved=False)
            assert measurement.length == pytest.approx(evidence.distance_m, abs=1e-6)
        if expected.buffer:
            buffer, = [f for f in linked if f["properties"]["kind"] == "buffer"]
            polygon = transform(shape(buffer["geometry"]), to_metres.transform, interleaved=False)
            assert polygon.hausdorff_distance(shape(expected.buffer.model_dump())) < 1e-6


async def test_map_edge_contact_blocks_search_before_asset_reads(client, monkeypatch):
    # Straight edges are interpolated differently in the two coordinate systems.
    site = box(678000, 1200300, 678350, 1200650)
    boundary = CanonicalDataSchema(
        feature_id="site", entity_type="boundary", status="simulated", crs="EPSG:32648",
        provenance=dict(source="Synthetic square", dataset_id="boundary", dataset_version="1",
                        layer="boundary", source_feature_id="site"),
        geometry=mapping(site),
    )
    reads = []

    def read(role):
        reads.append(role)
        return [boundary] if role == "boundary" else []

    monkeypatch.setattr("geospatial_ai.api.app.demo_layer_reader", lambda *args: read)
    web = Transformer.from_crs(32648, 4326, always_xy=True)

    async def query(coords, search=False):
        reads.clear()
        inputs = {"question": "Find a better spot nearby."} if search else ACTION
        response = await client.post("/analyze", json={
            **inputs, "point": {"type": "Point", "coordinates": coords},
        })
        assert response.status_code == 200
        return response.json()

    first = await query(web.transform(678175, 1200475))
    published, = [shape(f["geometry"]) for f in first["geojson"]["features"]
                  if f["properties"]["kind"] == "boundary"]
    for a, b in pairwise(published.exterior.coords):
        for fraction in (0.25, 0.5, 0.75):
            point = [x + (y - x) * fraction for x, y in zip(a, b)]
            result = await query(point, search=True)
            assert reads == ["boundary"]
            assert result["checks"]["site"]["status"] == "review"
            assert all(result["checks"][name]["status"] == "unknown" for name in ("utility_2d", "building_2d"))
            assert result["comparison"]["status"] == "blocked"
            assert result["comparison"]["sampled"] == 0 and result["comparison"]["candidate"] is None
            assert result["geojson"]["features"][0]["geometry"]["coordinates"] == point

    for shift, expected in [(-0.001, "fail"), (0, "review"), (0.001, "pass")]:
        result = await query(web.transform(678175, 1200300 + shift))
        assert result["checks"]["site"]["status"] == expected


async def test_unavailable_catalog_and_partial_data(snapshot):
    with TemporaryDirectory(dir=ROOT) as temporary:
        root = Path(temporary)
        configs = root / "configs"
        configs.mkdir()
        for filename in ("qtsc_demo.json", "pole_demo_rules.json", GRANTS):
            copyfile(CONFIG / filename, configs / filename)
        folder = root / "data/demo/qtsc-v1"
        folder.mkdir(parents=True)
        async with client_for(create_app(root)) as local:
            async def query():
                return await local.post("/analyze", json={**ACTION, "point": A})

            response = await query()
            assert response.status_code == 503 and str(root) not in response.text
            for filename in ("catalog.json", "boundary.gpkg", "buildings.gpkg"):
                copyfile(snapshot / filename, folder / filename)
            partial = (await query()).json()
            assert partial["checks"]["utility_2d"]["status"] == "unknown"
            assert partial["checks"]["building_2d"]["status"] == "pass"
            copyfile(snapshot / "underground_utilities.gpkg", folder / "underground_utilities.gpkg")
            assert (await query()).json()["checks"]["utility_2d"]["status"] == "fail"
            grants = json.loads((configs / GRANTS).read_text())
            del grants["qtsc_demo_underground_utilities"]
            (configs / GRANTS).write_text(json.dumps(grants))
            denied = await query()
            assert "DEMO-S" not in denied.text and "qtsc_demo_underground_utilities" not in denied.text
            assert denied.json()["checks"] == partial["checks"]
