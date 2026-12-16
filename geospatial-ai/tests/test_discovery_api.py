"""In-memory B06.9 API checks. Only synthetic layer geometry is read."""

import json
from shutil import copyfile

import geopandas as gpd
import httpx
import pytest
from pyproj import Transformer
from shapely import LineString, Point, box, transform
from shapely.geometry import mapping, shape

from geospatial_ai.adapters import qtsc_discovery as adapter
from geospatial_ai.api.app import ROOT, create_app
from geospatial_ai.orchestration import discovery as engine

pytestmark = pytest.mark.anyio
WHOLE = {"request_id": "test-area", "selection": {"scope": "whole_site"}}
TO_WEB = Transformer.from_crs(32648, 4326, always_xy=True)


def selection(surface):
    polygon = transform(surface, TO_WEB.transform, interleaved=False)
    return {"scope": "polygon", "polygon": mapping(polygon)}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def service(tmp_path, monkeypatch):
    for name in ("configs/qtsc_demo.json", "configs/qtsc_discovery.json"):
        dest = tmp_path / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        copyfile(ROOT / name, dest)
    config = adapter.load_config(tmp_path)
    demo = tmp_path / adapter.DEMO
    demo.mkdir(parents=True)
    datasets = [
        {**spec.model_dump(exclude={"id_field"}), "role": role, "fields": {spec.id_field: None},
         "areas": [config.project], "coverage": {"start": config.snapshot.isoformat()}, "quality": "usable"}
        for role, spec in config.layers.items() if role in adapter.DEMO_ROLES
    ]
    (demo / "catalog.json").write_text(json.dumps({"schema_version": "1.0", "datasets": datasets}))
    grants = tmp_path / "configs/qtsc_discovery_grants.local.json"
    grants.write_text(json.dumps({s.dataset_id: s.dataset_version for s in config.layers.values()}))
    features = {
        "boundary": box(678000, 1200300, 678200, 1200500),
        "parking": box(678000, 1200300, 678010, 1200310),
        "buildings": box(678005, 1200295, 678020, 1200310),
        "roads": LineString([(678020, 1200350), (678120, 1200350)]),
        "trees": Point(678070, 1200350),
        "pedestrian_routes": LineString([(678025, 1200350), (678105, 1200350)]),
    }
    reads = []

    def read(cfg, catalog, role, root):
        matches = catalog.query(cfg.requirement(role))
        if not matches.candidates:
            raise LookupError("Hidden source")
        reads.append(role)
        return matches.candidates[0], gpd.GeoSeries({"demo": features[role]}, crs=32648)

    monkeypatch.setattr(engine, "read_layer", read)
    transport = httpx.ASGITransport(app=create_app(tmp_path))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, grants, reads


@pytest.mark.parametrize("objective,metres", [("total_gap", 80), ("corridor_gap", 70)])
async def test_survey_keeps_exact_evidence_and_objective(service, objective, metres):
    client, _, reads = service
    data = (await client.post("/discover", json={
        **WHOLE, "objective": objective, "corridor_radius_m": 5,
    })).json()
    survey = data["survey"]
    item = data["groups"][0]["items"][0]
    assert survey["objective"] == objective
    assert survey["evidence_ids"] == [item["evidence_id"]]
    assert item["metrics"][objective]["value"] == pytest.approx(metres)
    assert len(item["feature_ids"]) == 2
    assert len(reads) == len(set(reads)) == 6
    assert set(survey["required_inputs"]) == {"evaluate_proposal", "spatial_optimization"}
    assert "geometry" not in survey
    assert (await client.post("/discover", json={**WHOLE, "survey": survey})).status_code == 422


async def test_boundary_crossing_opt_in_and_custom_selection(service):
    client, _, reads = service
    original = (await client.post("/discover", json=WHOLE)).json()
    assert len(original["groups"]) == 3
    body = {**WHOLE, "include_boundary_checks": True}
    for region in (WHOLE["selection"], selection(box(678006, 1200305, 678010, 1200309))):
        reads.clear()
        data = (await client.post("/discover", json={**body, "selection": region})).json()
        assert len(reads) == len(set(reads)) == 6
        assert len(data["groups"]) == 4
        group = data["groups"][-1]
        assert group["kind"] == "spatial_anomaly" and group["criterion"] == "outside_area"
        assert group["status"] == "evaluated" and not group["blockers"]
        hit, = group["items"]
        assert hit["rank"] == 1 and hit["subject_id"] == "demo"
        assert hit["metrics"]["outside_area"] == {"value": 75, "unit": "m²"}
        assert hit["metrics"]["crossing_parts_area"]["value"] == 225
        assert hit["metrics"]["outside_share"]["value"] == pytest.approx(100 / 3)
        assert len(hit["sources"]) == 2
        feature, = [f for f in data["geojson"]["features"] if f["id"] in hit["feature_ids"]]
        assert feature["properties"]["evidence_id"] == hit["evidence_id"]
        polygon = shape(feature["geometry"])
        assert polygon.exterior.is_ccw
        assert polygon.equals_exact(shape(selection(box(678005, 1200295, 678020, 1200300))["polygon"]),
                                    tolerance=1e-10, normalize=True)
    remote = selection(box(678150, 1200400, 678170, 1200420))
    empty = (await client.post("/discover", json={**body, "selection": remote})).json()
    assert empty["groups"][-1]["status"] == "no_targets"
    assert (await client.post("/discover", json={**body, "include_boundary_checks": 1})).status_code == 422


@pytest.mark.parametrize("denied", ["boundary", "buildings", "parking"])
async def test_boundary_crossing_access_depends_only_on_site_and_buildings(service, denied):
    client, path, reads = service
    config = adapter.load_config()
    grants = json.loads(path.read_text())
    del grants[config.layers[denied].dataset_id]
    path.write_text(json.dumps(grants))
    data = (await client.post("/discover", json={**WHOLE, "include_boundary_checks": True})).json()
    assert denied not in reads
    group = data["groups"][-1]
    assert group["kind"] == "spatial_anomaly"
    if denied == "parking":
        assert group["status"] == "evaluated" and len(group["items"]) == 1
        assert next(g for g in data["groups"] if g["kind"] == "spatial_conflict")["status"] == "blocked"
    else:
        assert group["status"] == "blocked" and group["blockers"] and not group["items"]
        assert not any(f["properties"]["kind"] == "spatial_anomaly" for f in data["geojson"]["features"])


async def ask_area(client, scan, question, item=None, **extra):
    return await client.post("/discover/follow-up", json={
        "request_id": "ask", "run_id": scan["run_id"], "question": question,
        "evidence_id": item["evidence_id"] if item else None, **extra,
    })


async def test_followup_reuses_exact_evidence_while_new_radius_reads_layers(service):
    client, _, reads = service
    area = selection(box(678010, 1200310, 678140, 1200400))
    first = (await client.post("/discover", json={**WHOLE, "selection": area})).json()
    item = first["groups"][0]["items"][0]
    reads.clear()
    reply = (await ask_area(client, first, "Why is this area ranked first?", item)).json()
    assert reply["status"] == "explanation" and reply["scan"] is None
    assert reply["run_id"] == first["run_id"] and reply["evidence_id"] == item["evidence_id"]
    assert "80.00 m" in reply["message"] and "10 m" in reply["message"]
    assert not reads
    changed = (await ask_area(client, first, "What changes at 15 meters?", item)).json()
    assert changed["status"] == "recalculated" and len(reads) == len(set(reads)) == 6
    assert "80.00 m" in changed["message"] and "70.00 m" in changed["message"]
    second = changed["scan"]
    assert second["run_id"] != first["run_id"] and second["request_id"] == "ask"
    assert second["geojson"]["features"][0] == first["geojson"]["features"][0]
    assert second["tree_radius_m"] == 15 and second["corridor_radius_m"] == 10
    updated = second["groups"][0]["items"][0]
    assert updated["insight_id"] == item["insight_id"] and updated["evidence_id"] != item["evidence_id"]
    assert second["survey"]["evidence_ids"] == [updated["evidence_id"]]
    reads.clear()
    assert (await ask_area(client, second, "Explain this", item)).status_code == 409
    answer = (await ask_area(client, second, "Explain this", updated)).json()
    assert "70.00 m" in answer["message"] and "80.00 m" not in answer["message"]
    original = (await ask_area(client, first, "Explain this", item)).json()
    assert "80.00 m" in original["message"] and not reads


async def test_followup_explicit_corridor_and_fixed_tree_radius(service):
    client, _, reads = service
    data = (await client.post("/discover", json={**WHOLE, "objective": "corridor_gap"})).json()
    reads.clear()
    reply = (await ask_area(client, data, "Set the corridor radius to 5 m")).json()
    assert reply["scan"]["tree_radius_m"] == 10 and reply["scan"]["corridor_radius_m"] == 5
    assert "75.00 m" in reply["message"] and "70.00 m" in reply["message"]
    assert len(reads) == 6


async def test_followup_clarifies_missing_selection_and_ambiguous_changes(service):
    client, _, reads = service
    scan = (await client.post("/discover", json={**WHOLE, "include_boundary_checks": True})).json()
    reads.clear()
    for question in ("Why is this area ranked first?", "What changes?", "What about 30 m?",
                     "Set the route radius to 5 m"):
        reply = (await ask_area(client, scan, question)).json()
        assert reply["status"] == "clarify" and reply["scan"] is None
    for group in scan["groups"][1:]:
        item = group["items"][0]
        answer = (await ask_area(client, scan, "Explain this ranking", item)).json()
        metric = item["metrics"][group["criterion"]]
        assert f"{metric['value']:.2f} {metric['unit']}" in answer["message"]
        assert (await ask_area(client, scan, "What changes at 15 meters?", item)).json()["status"] == "clarify"
    assert (await ask_area(client, scan, "What changes at 10 m?")).json()["status"] == "unchanged"
    for bad in ({"grants": {}}, {"tree_radius_m": 15}, {"metrics": {}}, {"selection": {}}, {"answer": ""}):
        assert (await ask_area(client, scan, "Explain this", **bad)).status_code == 422
    assert not reads


@pytest.mark.parametrize("change", ["revoke", "version", "snapshot", "expired", "unknown", "missing"])
async def test_followup_refuses_stale_context_without_echoing_data(service, monkeypatch, change):
    client, path, reads = service
    data = (await client.post("/discover", json=WHOLE)).json()
    item = data["groups"][0]["items"][0]
    reads.clear()
    if change == "revoke":
        grants = json.loads(path.read_text())
        del grants[adapter.load_config().layers["trees"].dataset_id]
        path.write_text(json.dumps(grants))
    elif change in ("version", "snapshot"):
        config = path.with_name("qtsc_discovery.json")
        value = json.loads(config.read_text())
        if change == "version":
            value["layers"]["trees"]["dataset_version"] = "f" * 64
        else:
            value["snapshot"] = "2026-12-16T12:00:00+07:00"
        config.write_text(json.dumps(value))
    elif change == "expired":
        monkeypatch.setattr("geospatial_ai.api.discovery_followup.monotonic", lambda: float("inf"))
    elif change == "unknown":
        data["run_id"] = "00000000-0000-4000-8000-000000000001"
    else:
        path.unlink()
    for question in ("Explain this ranking", "What changes at 15 m?"):
        response = await ask_area(client, data, question, item)
        assert response.status_code == 409 and "Scan again" in response.text
        assert str(path) not in response.text and item["evidence_id"] not in response.text
    assert not reads


async def test_followup_missing_inputs_cannot_explain_or_compare(service):
    client, path, reads = service
    grants = json.loads(path.read_text())
    del grants[adapter.load_config().layers["trees"].dataset_id]
    path.write_text(json.dumps(grants))
    data = (await client.post("/discover", json=WHOLE)).json()
    reads.clear()
    assert data["groups"][0]["status"] == "blocked"
    answer = (await ask_area(client, data, "What changes at 15 m?")).json()
    assert answer["status"] == "clarify" and answer["scan"] is None
    assert "0.00 m" not in answer["message"] and not reads


async def test_followup_evicts_oldest_run(service, monkeypatch):
    client, _, _ = service
    monkeypatch.setattr("geospatial_ai.api.discovery_followup.MAX_SCANS", 1)
    old = (await client.post("/discover", json=WHOLE)).json()
    current = (await client.post("/discover", json=WHOLE)).json()
    assert (await ask_area(client, old, "Explain this")).status_code == 409
    assert (await ask_area(client, current, "Explain this")).status_code == 200


async def test_geojson_links_and_units(service):
    client, _, reads = service
    response = await client.post("/discover", json=WHOLE)
    assert response.status_code == 200
    assert ".gpkg" not in response.text and "EPSG:32648" not in response.text
    data = response.json()
    assert data["request_id"] == "test-area" and data["sensitivity"] is None
    assert data["groups"][0]["criterion"] == "total_gap"
    assert len(reads) == len(set(reads)) == 6
    features = {f["id"]: f for f in data["geojson"]["features"]}
    assert len(features) == len(data["geojson"]["features"])
    assert shape(features.pop("scope")["geometry"]).exterior.is_ccw
    for group in data["groups"]:
        item, = group["items"]
        assert item["sources"] and group["status"] == "evaluated"
        if group["kind"] == "spatial_conflict":
            assert item["metrics"]["overlap_area"] == {"value": 50, "unit": "m²"}
        if group["kind"] == "spatial_gap":
            assert len(item["feature_ids"]) == 2
            assert item["metrics"]["total_gap"] == {"value": 80, "unit": "m"}
        for key in item["feature_ids"]:
            feature = features.pop(key)
            assert feature["properties"]["evidence_id"] == item["evidence_id"]
            part = shape(feature["geometry"])
            assert part.is_valid and 106 < part.bounds[0] < 107 and 10 < part.bounds[1] < 11
            if part.geom_type == "Polygon":
                assert part.exterior.is_ccw
    assert not features


async def test_comparison_reuses_single_read_and_honors_radii(service):
    client, _, reads = service
    data = (await client.post("/discover", json={
        **WHOLE, "objective": "corridor_gap", "compare_radii": True,
        "tree_radius_m": 15, "corridor_radius_m": 5,
    })).json()
    assert len(reads) == len(set(reads)) == 6
    first = data["groups"][0]
    assert first["criterion"] == data["sensitivity"]["objective"] == "corridor_gap"
    assert first["items"][0]["metrics"]["corridor_gap"]["value"] == pytest.approx(60)
    scores = data["sensitivity"]["rows"][0]["scores"]
    assert [s["tree_radius_m"] for s in scores] == [10, 15, 20]
    assert [s["length_m"] for s in scores] == pytest.approx([70, 60, 50])


async def test_compare_total_with_active_route_layer(service):
    client, _, _ = service
    data = (await client.post("/discover", json={**WHOLE, "compare_radii": True})).json()
    assert data["coverage"] and data["sensitivity"]["objective"] == "total_gap"
    scores = data["sensitivity"]["rows"][0]["scores"]
    assert [s["length_m"] for s in scores] == pytest.approx([80, 70, 60])


async def test_access_refreshed_and_fail_closed(service):
    client, path, reads = service
    grants = json.loads(path.read_text())
    route = adapter.load_config().layers["pedestrian_routes"]
    grants[route.dataset_id] = "other-version"
    path.write_text(json.dumps(grants))
    data = (await client.post("/discover", json={
        **WHOLE, "objective": "corridor_gap", "compare_radii": True,
    })).json()
    assert data["sensitivity"] is None and data["coverage"] is None
    assert data["survey"] is None
    assert data["groups"][0]["status"] == "blocked"
    assert data["groups"][0]["items"] == [] and "pedestrian_routes" not in reads
    assert all(g["status"] == "evaluated" for g in data["groups"][1:])
    for content in ("{}", "invalid", None):
        if content is None:
            path.unlink()
        else:
            path.write_text(content)
        response = await client.post("/discover", json=WHOLE)
        if content == "{}":
            assert response.json()["area_blocker"] and not response.json()["geojson"]["features"]
        else:
            assert response.status_code == 503
        assert str(path) not in response.text


async def test_clipped_empty_and_outside(service):
    client, _, _ = service
    inside = selection(box(678175, 1200450, 678225, 1200470))
    data = (await client.post("/discover", json={**WHOLE, "selection": inside})).json()
    assert data["clipped"] and data["area_m2"] == pytest.approx(500, abs=0.01)
    assert all(g["status"] == "no_targets" for g in data["groups"])
    assert data["survey"] is None
    assert [f["id"] for f in data["geojson"]["features"]] == ["scope"]
    outside = selection(box(678300, 1200450, 678400, 1200470))
    data = (await client.post("/discover", json={**WHOLE, "selection": outside})).json()
    assert data["area_blocker"] and data["area_m2"] is None
    assert data["survey"] is None
    assert data["geojson"]["features"] == []


@pytest.mark.parametrize("payload", [
    {"grants": {"hidden": "v1"}}, {"objective": "combined"},
    {"tree_radius_m": 11}, {"corridor_radius_m": 0}, {"compare_radii": "yes"},
    {"selection": {"scope": "polygon"}},
    {"selection": {"scope": "polygon", "polygon": mapping(box(10, 106, 11, 107))}},
    {"selection": {"scope": "polygon", "polygon": {
        "type": "Polygon", "coordinates": [[[106, 10], [107, 11], [106, 11], [107, 10], [106, 10]]],
    }}},
])
async def test_reject_invalid_settings_and_geometry_before_reads(service, payload):
    client, _, reads = service
    assert (await client.post("/discover", json={**WHOLE, **payload})).status_code == 422
    assert not reads
