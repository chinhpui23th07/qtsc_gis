"""B05 analytical reference cases, controlled intent linking and local integration."""

import json
from datetime import datetime
from math import hypot

import httpx
import pytest
from pydantic import ValidationError
from pyproj import Transformer

from geospatial_ai.agents.pole_followup import followup
from geospatial_ai.api.app import EXAMPLES, ROOT, app
from geospatial_ai.insights.pole import explain
from geospatial_ai.optimization.pole import SearchSettings, find_nearby
from geospatial_ai.orchestration.pole import evaluate_pole
from geospatial_ai.schemas.canonical import CanonicalDataSchema
from geospatial_ai.schemas.pole import PolePoint, PoleRules

CRS = "EPSG:32648"
SNAPSHOT = datetime.fromisoformat("2026-12-15T12:00:00+07:00")
RULES = PoleRules.model_validate_json((ROOT / "configs/pole_demo_rules.json").read_bytes())
SEARCH = SearchSettings(version="test", radius_m=4, step_m=1, minimum_gain_m=1)


def feature(role, coords):
    line = role == "underground_utilities"
    return CanonicalDataSchema(
        feature_id=f"demo:{role}", entity_type=role, crs=CRS, status="simulated",
        provenance=dict(source="Analytical vector", dataset_id=role, dataset_version="1",
                        layer=role, source_feature_id="1"),
        geometry=dict(type="LineString" if line else "Polygon",
                      coordinates=coords if line else [coords]),
    )


def rectangle(left, right, height=20):
    return [(left, -height), (right, -height), (right, height), (left, height), (left, -height)]


def layers():
    return {
        "boundary": [feature("boundary", rectangle(-20, 20))],
        "underground_utilities": [feature("underground_utilities", [(0, -20), (0, 20)])],
        "buildings": [feature("buildings", rectangle(8, 12))],
    }


def evaluate(x, data):
    point = PolePoint(coordinates=(x, 0), crs=CRS)
    return evaluate_pole(point, RULES, snapshot=SNAPSHOT, read=data.__getitem__)


@pytest.mark.parametrize("x", [-3, -1, 0, 2, 3, 4, 7, 8, 9, 11, 17, 19])
def test_grid_matches_independent_exhaustive_reference(x):
    data = layers()
    original = evaluate(x, data)
    search = find_nearby(original, data.__getitem__, SEARCH)

    # Exact formula for the vertical line, rectangular footprint and square site.
    def margin(u):
        return min(abs(u) - 2, max(8 - u, u - 12, 0) - 1)

    ranked = []
    for u in range(-18, 19):
        for v in range(-18, 19):
            shift = hypot(u - x, v)
            if not 0 < shift <= 4 or margin(u) <= 0:
                continue
            if abs(x) <= 18 and margin(x) > 0 and margin(u) < margin(x) + 1:
                continue
            ranked.append((shift, -margin(u), u, v))
    if not ranked:
        assert search.status == "no_candidate" and search.candidate is None
        return
    shift, _, u, v = min(ranked)
    assert search.status == "found" and search.shift_m == shift
    result = search.candidate
    assert result.point.coordinates == (u, v)
    assert result.site.status == result.utility_2d.status == result.building_2d.status == "pass"
    assert result.clearance_3d.status == "unknown"
    assert result.rules == original.rules and result.snapshot == original.snapshot
    assert result.run_id != original.run_id


def test_no_candidate_excludes_tangent_points_and_does_not_claim_impossibility():
    data = layers()
    short = SEARCH.model_copy(update={"radius_m": 2})
    search = find_nearby(evaluate(0, data), data.__getitem__, short)
    assert search.status == "no_candidate" and search.sampled == 12
    assert search.candidate is None and search.shift_m is None
    assert "grid" in search.message and "within 2 m" in search.message


def test_no_search_outside_site_or_without_evidence():
    data = layers()
    outside = evaluate(21, data)
    data["underground_utilities"] = []
    incomplete = evaluate(9, data)
    for result in (outside, incomplete):
        search = find_nearby(result, lambda _: pytest.fail("No asset reads expected"), SEARCH)
        assert search.status == "blocked" and search.sampled == 0 and not search.candidate
    assert "unavailable" in explain(incomplete)
    assert "Building buildings" in explain(incomplete)
    assert "outside" in explain(outside)


@pytest.mark.parametrize("step", [0, -1, 0.001, 5])
def test_configuration_bounds_prevent_empty_or_excessive_grids(step):
    with pytest.raises(ValidationError):
        SearchSettings(version="test", radius_m=4, step_m=step, minimum_gain_m=1)


@pytest.mark.parametrize(("question", "tool", "focus"), [
    ("Why this location?", "explain", "overview"),
    ("Why did this fail?", "explain", "overview"),
    ("Explain the building conflict.", "explain", "building_2d"),
    ("Why is 3D clearance unknown?", "explain", "clearance_3d"),
    ("Can you suggest a better spot nearby?", "find_nearby", "overview"),
    ("Find a better spot nearby.", "find_nearby", "overview"),
    ("Better?", "clarify", "overview"),
    ("Why this building or underground line?", "clarify", "overview"),
])
def test_semantic_links(question, tool, focus):
    choice = followup(question)
    assert (choice.tool, choice.focus) == (tool, focus)


def test_no_key_falls_back_without_a_call(monkeypatch):
    monkeypatch.delenv("GIS_LLM_API_KEY", raising=False)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: pytest.fail("Unexpected model request"))
    assert followup("Could we move this pole?").tool == "clarify"
    assert followup("Find a better spot nearby.").tool == "find_nearby"


@pytest.mark.parametrize(("reply", "expected"), [
    ('{"tool":"find_nearby"}', "find_nearby"),
    ('{"tool":"execute"}', "clarify"),
    ('{"tool":"explain","distance_m":99}', "clarify"),
    ('{"tool":"explain","focus":"unlisted"}', "clarify"),
    ("invalid JSON", "clarify"),
    (None, "clarify"),
])
def test_optional_model_accepts_only_bounded_intents(monkeypatch, reply, expected):
    monkeypatch.setenv("GIS_LLM_CHAT_URL", "https://example.invalid/chat")
    monkeypatch.setenv("GIS_LLM_MODEL", "test")
    monkeypatch.setenv("GIS_LLM_API_KEY", "unused-test-secret")

    def generate(url, **options):
        assert url == "https://example.invalid/chat"
        assert options["json"]["messages"][-1] == {"role": "user", "content": "could we move this pole"}
        assert "unused-test-secret" not in json.dumps(options["json"])
        if reply is None:
            raise httpx.ReadTimeout("No response")
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"choices": [{"message": {"content": reply}}]})

    monkeypatch.setattr(httpx, "post", generate)
    assert followup("Could we move this pole?").tool == expected


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_missing_point_and_ambiguous_goal():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        for question, field in [("Why here?", "point"), ("Find a better spot nearby.", "point"),
                                ("Better?", "goal")]:
            result = (await client.post("/analyze", json={"question": question})).json()
            assert result["status"] == "needs_input" and result["field"] == field
            assert "geojson" not in result


@pytest.mark.anyio
@pytest.mark.parametrize("key", ["question", "map"])
async def test_qtsc_explanation_comparison_and_fresh_recheck(key):
    if not (ROOT / "data/demo/qtsc-v1").exists():
        pytest.skip("The B01 snapshot is absent.")
    initial = EXAMPLES[key]["value"]["point"]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        async def send(question, point):
            response = await client.post("/analyze", json=dict(question=question, point=point, request_id="test"))
            assert response.status_code == 200
            return response.json()

        why = await send("Why this location?", initial)
        assert why["comparison"] is None
        for code in ("building_2d", "utility_2d"):
            check = why["checks"][code]
            assert f"{check['nearest_m']:.3f} m" in why["explanation"]
            assert f"radius {check['threshold_m']:g} m" in why["explanation"]
        result = await send("Find a better spot nearby.", initial)
        assert result["checks"] == why["checks"]
        search = result["comparison"]
        assert search["sampled"] == 440 and search["status"] == "found"
        alternative = search["candidate"]
        assert alternative["request_id"] == result["request_id"]
        assert alternative["snapshot"] == result["snapshot"]
        assert alternative["rule_version"] == result["rule_version"]
        new = next(f["geometry"] for f in alternative["geojson"]["features"] if f["id"] == "proposal")
        projection = Transformer.from_crs(4326, 32648, always_xy=True)
        x, y = projection.transform(*initial["coordinates"])
        u, v = projection.transform(*new["coordinates"])
        assert hypot(u - x, v - y) == pytest.approx(search["shift_m"], abs=1e-6)
        again = await send("Can I install a utility pole here?", new)
        for code in ("utility_2d", "building_2d"):
            assert again["checks"][code]["status"] == alternative["checks"][code]["status"] == "pass"
            assert again["checks"][code]["nearest_m"] == pytest.approx(
                alternative["checks"][code]["nearest_m"], abs=1e-6)
        assert alternative["checks"]["clearance_3d"]["status"] == "unknown"
