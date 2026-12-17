"""In-memory B08.3 tests. All project geometry is synthetic."""

import json
from shutil import copyfile

import geopandas as gpd
import httpx
import pytest
from pyproj import Transformer
from shapely import Point, box, transform
from shapely.geometry import mapping, shape

from experiments.prepare_qtsc_energy import build
from experiments import routing_eval
from geospatial_ai.adapters import qtsc_discovery as adapter
from geospatial_ai.adapters import qtsc_energy
from geospatial_ai.api.app import ROOT, create_app
from geospatial_ai.orchestration.energy import RULES

pytestmark = pytest.mark.anyio
WHOLE = {"request_id": "energy-1", "selection": {"scope": "whole_site"}}
TO_WEB = Transformer.from_crs(32648, 4326, always_xy=True)
SITE = box(678000, 1200300, 678200, 1200500)
TOWER = box(678010, 1200310, 678040, 1200350)


def web(polygon):
    return transform(polygon, TO_WEB.transform, interleaved=False)


def select(bounds):
    return {"request_id": "area-1", "selection": {"scope": "polygon", "polygon": mapping(web(bounds))}}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client(tmp_path, monkeypatch):
    async def no_cloud(*args, **kwargs):
        pytest.fail("Energy lookups must be local")

    monkeypatch.setattr("geospatial_ai.orchestration.assistant.propose", no_cloud)
    (tmp_path / "configs").mkdir()
    for name in ("configs/qtsc_demo.json", "configs/qtsc_discovery.json", qtsc_energy.SETTINGS, RULES):
        copyfile(ROOT / name, tmp_path / name)
    config = adapter.load_config(tmp_path)
    pins = {layer.dataset_id: layer.dataset_version for layer in config.layers.values()}
    (tmp_path / "configs/qtsc_discovery_grants.local.json").write_text(json.dumps(pins))

    def layer(config, catalog, role, root):
        spec = config.layers[role]
        versions = json.loads((root / "configs/qtsc_discovery_grants.local.json").read_text())
        if versions.get(spec.dataset_id) != spec.dataset_version:
            raise LookupError("Private grant details")
        if role == "boundary":
            return spec, gpd.GeoSeries([SITE], index=["edge"], crs=config.working_crs)
        assert role == "buildings"
        return spec, gpd.GeoSeries([TOWER, box(678100, 1200400, 678150, 1200450)],
                                   index=["B137", "B001"], crs=config.working_crs)

    monkeypatch.setattr(qtsc_energy, "read_layer", layer)
    monkeypatch.setattr("geospatial_ai.orchestration.energy.read_layer", layer)
    build(tmp_path / qtsc_energy.FOLDER, tmp_path)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(tmp_path)),
                                 base_url="http://test") as transport:
        yield transport


async def test_full_area_and_evidence(client):
    response = await client.post("/discover/energy", json=WHOLE)
    assert response.status_code == 200
    data = response.json()
    assert data["request_id"] == "energy-1" and data["area_m2"] == 40000
    assert data["clipped"] is False
    assert len(data["buildings"]) == 2
    shapes = {f["id"]: shape(f["geometry"]) for f in data["geojson"]["features"]}
    assert set(shapes) == {"scope", "B137", "B001"}
    for row in data["buildings"]:
        assert shapes[row["building_id"]].contains(Point(row["marker"]))
        assert 106 < row["marker"][0] < 107 and 10 < row["marker"][1] < 11
    tower = next(b for b in data["buildings"] if b["building_id"] == "B137")
    assert tower["energy"]["value"] == 12500 and tower["co2"]["value"] == 4620
    assert tower["co2"]["level"] == "high" and tower["co2"]["threshold"] == 4500
    assert tower["grid_kwh_day"] == 11000 and tower["renewable_percent"] == 12
    assert "120.00 kg CO₂/day above" in tower["co2"]["reason"]
    assert not any(s in response.text.lower() for s in ("simulated", "manifest", ".gpkg", "grants", "source_version"))


async def test_partial_footprint_is_not_prorated_and_ranks_are_local(client):
    data = (await client.post("/discover/energy", json=select(box(677970, 1200290, 678020, 1200320)))).json()
    assert data["clipped"] and 390 < data["area_m2"] < 410
    row, = data["buildings"]
    assert row["building_id"] == "B137" and row["energy"]["value"] == 12500
    assert row["co2"]["rank"] == row["energy"]["rank"] == 1
    polygon = shape(data["geojson"]["features"][1]["geometry"])
    assert polygon.equals_exact(web(TOWER), tolerance=1e-9, normalize=True)


@pytest.mark.parametrize("offset,expected", [(-0.001, ["B137"]), (0, []), (0.001, [])])
async def test_touching_building_edge_is_not_positive_area(client, offset, expected):
    area = box(678040 + offset, 1200310, 678050, 1200350)
    result = await client.post("/discover/energy", json=select(area))
    assert [item["building_id"] for item in result.json()["buildings"]] == expected


async def test_empty_and_outside_are_distinct(client):
    empty = (await client.post("/discover/energy", json=select(box(678060, 1200310, 678080, 1200340)))).json()
    assert empty["area_m2"] > 0 and not empty["buildings"]
    assert [f["id"] for f in empty["geojson"]["features"]] == ["scope"]
    outside = (await client.post("/discover/energy", json=select(box(677500, 1200310, 677900, 1200400)))).json()
    assert outside["area_m2"] is None and not outside["buildings"] and not outside["geojson"]["features"]


@pytest.mark.parametrize("role", ["buildings", "boundary", "table"])
async def test_revocation_and_stale_snapshot_block_rescan(client, tmp_path, role):
    assert (await client.post("/discover/energy", json=WHOLE)).status_code == 200
    if role == "table":
        (tmp_path / qtsc_energy.FOLDER / qtsc_energy.TABLE).write_bytes(b"invalid")
    else:
        path = tmp_path / "configs/qtsc_discovery_grants.local.json"
        grants = json.loads(path.read_text())
        del grants[adapter.load_config(tmp_path).layers[role].dataset_id]
        path.write_text(json.dumps(grants))
    response = await client.post("/discover/energy", json=WHOLE)
    assert response.status_code == 503
    assert response.json() == {"detail": "Cannot verify local building data or access."}
    reply = await ask(client, "Show high CO2 buildings")
    assert reply["action"] == "none" and reply["status"] in ("access_denied", "data_gap")
    assert "Private" not in reply["message"] and "B137" not in reply["message"]


async def ask(client, question):
    response = await client.post("/assistant", json={"request_id": "local", "question": question})
    assert response.status_code == 200, response.text
    assert "simulated" not in response.text.lower()
    return response.json()


@pytest.mark.parametrize("question,metric,level,top", [
    ("Show high electricity use", "energy", "high", None),
    ("Show CO₂ warnings", "co2", "warning", None),
    ("Which buildings have high carbon emissions?", "co2", "high", None),
    ("Which buildings exceed the energy threshold?", "energy", "alerts", None),
    ("Show electricity use under the warning threshold.", "energy", "normal", None),
    ("Which buildings use less electricity than the warning threshold?", "energy", "normal", None),
    ("Show CO₂ below the warning threshold.", "co2", "normal", None),
    ("Show buildings above the CO2 warning threshold.", "co2", "alerts", None),
    ("Show the three buildings with the highest CO2 emissions.", "co2", "all", 3),
    ("Show normal CO2 levels", "co2", "normal", None),
    ("Which building uses the most electricity?", "energy", "all", 1),
    ("Top 2 grid CO2 emitters", "co2", "all", 2),
])
async def test_daily_assistant(client, question, metric, level, top):
    answer = await ask(client, question)
    assert (answer["task"], answer["action"], answer["status"]) == (
        "discover_insights", "energy", "ready_for_tool")
    assert answer["energy_view"] == {"metric": metric, "level": level, "top": top, "building_id": None}
    data = (await client.post("/discover/energy", json=WHOLE)).json()
    matches = [row for row in data["buildings"] if level in ("all", row[metric]["level"])
               or level == "alerts" and row[metric]["level"] != "normal"]
    message = answer["message"]
    assert f"{len(matches)} of 2 buildings" in message and data["day_local"] in message
    for row in matches:
        assert (row["building_id"] in message) == (top is None or row[metric]["rank"] <= top)


async def test_energy_bank_stays_local_with_synthetic_buildings(client, tmp_path):
    cases = [c for c in routing_eval.read_bank(with_energy=True) if c.local_only]
    report = await routing_eval.evaluate(cases, routing_eval.Proposals("replay", 0, tmp_path), root=tmp_path)
    assert not report["errors"] and not report["skipped"]
    assert report["local_only"] == [c.id for c in cases]
    metrics = report["energy_routes"]
    assert metrics["exact"]["hits"] == 32, metrics["mismatches"]
    assert metrics["energy_view"]["hits"] == 13
    assert metrics["unwanted_tool"]["hits"] == 0


@pytest.mark.parametrize("question", [
    "Do not show energy alerts.", "Don't open the CO2 map.", "Don’t show high electricity usage.",
    "Show energy alerts except high ones.", "Never display CO₂ for B137.",
    "Show energy alerts excluding high readings.", "Show CO₂ alerts EXCLUDING warnings.",
    "Skip the high electricity readings.", "Please omit normal CO2 readings.",
])
async def test_negated_requests_offer_no_energy_action(client, question):
    answer = await ask(client, question)
    assert answer["status"] == "ambiguous" and answer["action"] == "none" and answer["energy_view"] is None


async def test_local_quantity_does_not_bypass_privacy(client):
    for suffix in ("password=secret", "user@example.com", "1234567", "10.12345"):
        result = await client.post("/assistant", json={
            "request_id": "local", "question": f"Show electricity above 12000 kWh {suffix}",
        })
        assert result.status_code == 422


async def test_strict_threshold_does_not_offer_an_inclusive_view(client, tmp_path):
    path = tmp_path / RULES
    rules = json.loads(path.read_text())
    rules["energy_kwh_day"].update(warning_from=12500, high_from=15000)
    path.write_text(json.dumps(rules))
    answer = await ask(client, "Show electricity above the warning threshold.")
    assert answer["status"] == "unsupported" and answer["action"] == "none"
    assert "equal" in answer["message"]


async def test_lookup_both_readings(client):
    answer = await ask(client, "Electricity and CO₂ for b137?")
    assert answer["energy_view"]["building_id"] == "B137"
    assert "12,500.00 kWh/day" in answer["message"]
    assert "4,620.00 kg CO₂/day" in answer["message"]
    assert "120.00 kg CO₂/day above" in answer["message"]
    tma = await ask(client, "Why is CO2 high at TMA Tower Lab 6?")
    assert tma["energy_view"]["building_id"] == "B137"
    assert "120.00 kg CO₂/day above" in tma["message"]
    private = await client.post("/assistant", json={"request_id": "local", "question": "Energy B137 password=test"})
    assert private.status_code == 422


@pytest.mark.parametrize("question,status", [
    ("What is CO2?", "answerable"),
    ("Write a poem about energy", "unsupported"),
    ("Tell me about energy drinks", "unsupported"),
    ("What is clean energy?", "ambiguous"),
    ("Show high CO2 in Hanoi", "needs_input"),
    ("How much electricity is used in total?", "unsupported"),
    ("What if we change electricity consumption?", "unsupported"),
    ("How can we reduce CO₂?", "unsupported"),
    ("Recommend an energy saving plan", "unsupported"),
    ("Predict electricity use tomorrow", "unsupported"),
    ("Optimize energy consumption", "unsupported"),
    ("Show live CO2 readings", "data_gap"),
    ("Which buildings had a spike in energy use?", "data_gap"),
    ("Show electricity in this area", "needs_input"),
    ("Show CO2 for B999", "data_gap"),
    ("Show energy and CO2 rankings", "ambiguous"),
    ("High energy and parking overlaps", "ambiguous"),
    ("Top 101 energy users", "ambiguous"),
    ("Show buildings with electricity above 12000 kWh.", "ambiguous"),
    ("Which buildings emit CO₂ below the high threshold?", "unsupported"),
    ("Find clusters of high electricity consumption.", "unsupported"),
    ("Where are the CO2 hotspots?", "unsupported"),
    ("Which buildings have no CO2 readings?", "unsupported"),
    ("Which buildings have low electricity use?", "ambiguous"),
    ("Please hide CO2 alerts.", "ambiguous"),
    ("Show buildings that aren't high CO2 emitters.", "ambiguous"),
    ("Show electricity per m².", "data_gap"),
    ("Show high CO₂ levels inside buildings.", "data_gap"),
    ("Show grid electricity for B137.", "unsupported"),
    ("Show top 3 buildings by grid kWh.", "unsupported"),
    ("Buildings above 4,000 kg CO2?", "ambiguous"),
])
async def test_energy_limits(client, question, status):
    answer = await ask(client, question)
    assert answer["status"] == status
    assert answer["action"] == "none" and answer["energy_view"] is None


async def test_browser_cannot_supply_rules_or_grants(client):
    for change in ({"grants": {}}, {"energy_limits": {}}, {"building_ids": ["B137"]}, {"selection": {}}):
        assert (await client.post("/discover/energy", json={**WHOLE, **change})).status_code == 422
