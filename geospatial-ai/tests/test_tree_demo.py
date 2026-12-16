"""B07.2 analytical fixtures and isolated read permissions for tree scenario inputs."""

import json
from datetime import datetime, timedelta
from math import pi
from shutil import copyfile

import geopandas as gpd
import httpx
import pandas as pd
import pytest
from pydantic import ValidationError
from shapely import LineString, Point, box

from experiments.prepare_qtsc_trees import build, join_heights, validate_bands, write_bundle
from geospatial_ai.adapters.qtsc_demo import file_version
from geospatial_ai.adapters.qtsc_discovery import DEMO, DEMO_ROLES, ROOT, load_config
from geospatial_ai.adapters.qtsc_trees import (
    BUNDLE, FIELDS, FOLDER, GRANTS, HEIGHTS, SETTINGS, TreeScenario, check_table,
    data_path, read_tree_layer, source_versions,
)
from geospatial_ai.api.app import create_app
from geospatial_ai.api.tree_plan import plan_qtsc_trees
from geospatial_ai.orchestration.tree_candidates import RULES, screen_qtsc_trees
from geospatial_ai.orchestration.tree_optimization import compare_trees
from geospatial_ai.orchestration.tree_shade import prepare_qtsc_shade
from geospatial_ai.schemas.dataset import TimeWindow
from geospatial_ai.schemas.tree_plan import TreeRequest
from geospatial_ai.spatial.solar import solar_angles
from geospatial_ai.spatial.tree_demo import crowns, roadside_bands

SCENARIO = TreeScenario.model_validate_json((ROOT / SETTINGS).read_bytes())
NOON = TimeWindow(start="2030-06-01T12:00:00+07:00")
SITE = box(0, -10, 100, 10)


def series(shapes, crs=32648):
    return gpd.GeoSeries(shapes, crs=crs)


def bands(roads=None, widths=None):
    return roadside_bands(
        SITE, series({"R": LineString([(0, 0), (100, 0)])}) if roads is None else roads,
        {"R": 8} if widths is None else widths,
        series({"B": box(10, 4, 20, 6)}), series({"P": box(40, -8, 50, -6)}),
        walk_m=2, survey_m=2,
    )


def test_two_sides_have_known_areas_after_exclusions():
    sidewalks, zones = bands()
    assert sidewalks.segment_id.tolist() == zones.segment_id.tolist() == ["R"]
    assert sidewalks.area.sum() == pytest.approx(380)
    assert zones.area.sum() == pytest.approx(380)
    assert sidewalks.geometry.item().intersection(zones.geometry.item()).area == 0
    assert sidewalks.geometry.item().covers(Point(4, 5))
    assert not sidewalks.geometry.item().covers(Point(12, 5))
    assert zones.geometry.item().covers(Point(20, -7))
    assert not zones.geometry.item().covers(Point(42, -7))


def test_junction_ownership_is_stable_and_area_is_unique():
    roads = series({"Y": LineString([(30, -10), (30, 10)]), "X": LineString([(0, 0), (100, 0)])})
    widths = {"Y": 5, "X": 8}
    for first, second in zip(bands(roads, widths), bands(roads.iloc[::-1], widths)):
        assert first.segment_id.tolist() == second.segment_id.tolist() == ["X", "Y"]
        assert first.geom_equals(second).all()
        assert first.area.sum() == pytest.approx(first.geometry.union_all().area, abs=1e-7)


@pytest.mark.parametrize("widths", [{}, {"R": -1}, {"R": 0}, {"R": float("nan")}, {"Q": 8}])
def test_invalid_or_unmatched_widths(widths):
    with pytest.raises(ValueError):
        bands(widths=widths)


def test_wrong_crs_and_overlap_are_rejected():
    with pytest.raises(ValueError):
        bands(series({"R": LineString([(0, 0), (100, 0)])}, 4326))
    sidewalks, zones = bands()
    with pytest.raises(ValueError):
        validate_bands(SITE, box(0, 0, 1, 1), sidewalks, sidewalks)
    with pytest.raises(ValueError):
        validate_bands(SITE, box(0, 0, 80, 8), sidewalks, zones)


def test_building_height_join_by_id_not_position():
    footprints = series({"B": box(0, 0, 1, 1), "A": box(2, 2, 4, 4)})
    attrs = pd.DataFrame({"id": ["A", "B"], "h_m": [7, 14], "src_h": ["estimate", "known"]})
    result = join_heights(footprints, attrs)
    assert result.height.to_list() == [14, 7] and result.src_h.to_list() == ["known", "estimate"]
    for bad in (["A", "A"], ["B", "C"], ["A", None]):
        with pytest.raises(ValueError):
            join_heights(footprints, attrs.assign(id=bad))
    with pytest.raises(ValueError):
        check_table(result.assign(height=0), "buildings", SCENARIO)


def test_crown_area_and_template_are_explicit():
    points = series({"tree": Point(15, 25)})
    disk = crowns(points, 3, 5)
    assert disk.area.item() == pytest.approx(pi * 9, rel=0.0005)
    assert disk.center_x.item() == 15 and disk.center_y.item() == 25
    check_table(disk, "existing_canopy", SCENARIO)
    for altered in (disk.assign(center_x=16), disk.assign(radius=4), disk.assign(height=0)):
        with pytest.raises(ValueError):
            check_table(altered, "existing_canopy", SCENARIO)
    with pytest.raises(ValueError):
        check_table(crowns(series({"A": Point(1, 2), "B": Point(3, 4)}), 3, 5),
                    "proposed_canopy", SCENARIO)


def test_sun_direction_timezone_and_equinox():
    # Near the equinox at the Greenwich equator, 09:00 and 15:00 are near 45 degrees.
    for hour, heading in ((9, 90), (15, 270)):
        instant = datetime.fromisoformat(f"2030-03-21T{hour:02d}:00:00+00:00")
        azimuth, elevation = solar_angles(instant, 0, 0)
        assert azimuth == pytest.approx(heading, abs=2)
        assert elevation == pytest.approx(45, abs=3)
    morning = solar_angles(SCENARIO.start, 106.63, 10.85)
    evening = solar_angles(SCENARIO.end - timedelta(minutes=1), 106.63, 10.85)
    assert 0 < morning[0] < 90 and 270 < evening[0] < 360
    assert solar_angles(NOON.start, 106.63, 10.85)[1] > 75
    with pytest.raises(ValueError):
        solar_angles(datetime(2030, 6, 1, 12), 106.63, 10.85)


@pytest.mark.parametrize("changes", [
    {"end": SCENARIO.start}, {"start": "2030-06-01T11:00:00Z"},
    {"start": "2030-06-01T11:00:30+07:00"}, {"crs": "EPSG:4326"}, {"proposed_radius_m": 0},
])
def test_scenario_rejects_inconsistent_units_and_dates(changes):
    with pytest.raises(ValidationError):
        TreeScenario.model_validate({**SCENARIO.model_dump(), **changes})


def solar_table():
    return pd.DataFrame([{"timestamp": dt.isoformat(), "azimuth": 120.0,
                          "elevation": 90.0 if dt.hour == 9 else 65.0} for dt in SCENARIO.instants()])


def test_missing_duplicate_or_invalid_sun_samples():
    sun = solar_table()
    assert len(sun) == 660
    check_table(sun, "solar_position", SCENARIO)
    for bad in (sun.iloc[1:], sun.assign(timestamp="same"), sun.assign(azimuth=360),
                sun.assign(elevation=0), sun.assign(elevation=91)):
        with pytest.raises(ValueError):
            check_table(bad, "solar_position", SCENARIO)


@pytest.fixture
def bundle(tmp_path):
    (tmp_path / "configs").mkdir()
    for filename in ("qtsc_demo.json", "qtsc_discovery.json", SETTINGS.name):
        copyfile(ROOT / "configs" / filename, tmp_path / "configs" / filename)
    config = load_config(tmp_path)
    versions = source_versions(config, tmp_path)
    # Isolated metadata for synthetic tests. Never modify the actual local grant files.
    upstream = tmp_path / DEMO
    upstream.mkdir(parents=True)
    datasets = [
        {**spec.model_dump(exclude={"id_field"}), "role": role, "fields": {spec.id_field: None},
         "areas": [config.project], "coverage": {"start": config.snapshot.isoformat()}, "quality": "usable"}
        for role, spec in config.layers.items() if role in DEMO_ROLES
    ]
    (upstream / "catalog.json").write_text(json.dumps({"schema_version": "1.0", "datasets": datasets}))
    grants = {k: v for k, v in versions.items() if k != HEIGHTS}
    (tmp_path / "configs/qtsc_discovery_grants.local.json").write_text(json.dumps(grants))
    folder = tmp_path / FOLDER
    folder.mkdir()
    walks, zones = bands()
    buildings = join_heights(series({"B": box(10, 4, 20, 6)}),
                             pd.DataFrame({"id": ["B"], "h_m": [8.0], "src_h": ["estimate"]}))
    frames = dict(sidewalks=walks, survey_zones=zones, buildings=buildings,
                  existing_canopy=crowns(series({"T": Point(50, 6)}), 3, 5),
                  proposed_canopy=crowns(series({"template": Point(50, 0)}), 3, 5),
                  solar_position=solar_table())
    write_bundle(folder, frames, SCENARIO, versions, {}, tmp_path)
    approved = {HEIGHTS: versions[HEIGHTS], BUNDLE: file_version(folder / "manifest.json")}
    (tmp_path / GRANTS).write_text(json.dumps(approved))
    return dict(grants=set(grants.items()), config=config, root=tmp_path)


@pytest.fixture
def confirmed_screening(bundle):
    root = bundle["root"]
    copyfile(ROOT / RULES, root / RULES)
    request = TreeRequest(
        request_id="screen",
        question="Find locations for 50 trees at QTSC to maximize shaded sidewalk area at noon on June 1, 2030.",
    )
    plan = plan_qtsc_trees(request, root, "QTSC", "EPSG:32648")
    assert plan.status == "metadata_matched"
    return plan


def test_screening_uses_confirmed_quantity_and_separate_survey_layer(bundle, confirmed_screening):
    run = screen_qtsc_trees(confirmed_screening, grants=bundle["grants"], root=bundle["root"])
    assert run.result.requested == 50 and run.result.status == "unconfirmed"
    assert run.matched_segments == 1 and run.missing_segments == 0
    assert run.versions["survey_zones"] == file_version(data_path(bundle["root"] / FOLDER, "survey_zones"))
    assert run.versions["screening"] == file_version(bundle["root"] / RULES)
    assert run.result.candidates["g1:50:7"].state == "rejected"
    # The parking exclusion ends at x=50. A pit centred on that edge does not fit.
    assert run.result.candidates["g1:50:-7"].reasons == ("insufficient_pit_clearance",)
    assert run.result.candidates["g1:51:-7"].state == "eligible_demo"


@pytest.mark.parametrize("change", ["revoked", "stale", "survey_changed", "needs_input", "constraint"])
def test_screening_does_not_reuse_incomplete_or_stale_plans(bundle, confirmed_screening, change):
    root = bundle["root"]
    plan = confirmed_screening
    if change == "revoked":
        bundle["grants"].clear()
    elif change == "stale":
        next(e for e in plan.shade_inputs if e.requirement.role == "sidewalks").dataset_version = "old"
    elif change == "survey_changed":
        path = data_path(root / FOLDER, "survey_zones")
        path.write_bytes(path.read_bytes() + b" ")
    elif change == "needs_input":
        request = TreeRequest(request_id="pending", question="Find locations for trees at QTSC.")
        plan = plan_qtsc_trees(request, root, "QTSC", "EPSG:32648")
        assert plan.status == "needs_input"
    else:
        plan.goal.intent.stated.constraints.append("Stay 8 metres from entrances.")
    with pytest.raises(ValueError if change in ("needs_input", "constraint") else LookupError):
        screen_qtsc_trees(plan, grants=bundle["grants"], root=root)


def test_shade_recomputes_for_the_selected_minute_and_checks_layout(bundle, confirmed_screening):
    root = bundle["root"]

    def prepare(clock):
        request = TreeRequest(
            request_id="shade",
            question=f"Find locations for 2 trees at QTSC to maximize shaded sidewalk area "
                     f"at {clock} on June 1, 2030.",
        )
        plan = plan_qtsc_trees(request, root, "QTSC", "EPSG:32648")
        return prepare_qtsc_shade(plan, root=root, grants=bundle["grants"])

    morning, noon = prepare("09:17"), prepare("12:00")
    assert noon.instant == NOON.start and (morning.instant.hour, morning.instant.minute) == (9, 17)
    assert set(noon.screening.versions) == set(FIELDS) | {"scenario", "screening"}
    assert set(noon.scene.buildings) == {"B"} and set(noon.scene.existing) == {"T"}
    ids = ("g1:25:7", "g1:33:7")
    assert morning.candidate_shadow(ids[0]).centroid.distance(Point(25, 7)) < 1e-9
    assert morning.evaluate(ids).added.area > noon.evaluate(ids).added.area > 0
    with pytest.raises(ValueError, match="too close"):
        noon.evaluate((ids[0], "g1:26:7"))
    with pytest.raises(ValueError, match="eligible"):
        noon.candidate_shadow("g1:50:7")
    short = prepare_qtsc_shade(confirmed_screening, root=root, grants=bundle["grants"])
    with pytest.raises(ValueError, match="exactly"):
        short.evaluate(short.screening.result.witness)


@pytest.mark.parametrize("change", ["revoked", "buildings", "solar_position", "changed_sun"])
def test_shade_rechecks_versions_and_permissions(bundle, confirmed_screening, change):
    root = bundle["root"]
    if change == "revoked":
        bundle["grants"].clear()
    elif change == "changed_sun":
        path = data_path(root / FOLDER, "solar_position")
        path.write_bytes(path.read_bytes() + b" ")
    else:
        next(e for e in confirmed_screening.shade_inputs if e.requirement.role == change).dataset_version = "old"
    with pytest.raises(LookupError):
        prepare_qtsc_shade(confirmed_screening, grants=bundle["grants"], root=root)


def test_optimization_preserves_the_confirmed_request_and_detects_shortage(bundle, confirmed_screening):
    root = bundle["root"]
    large = prepare_qtsc_shade(confirmed_screening, root=root, grants=bundle["grants"])
    shortage = compare_trees(large, seed=42)
    assert shortage.eligible > 50 and shortage.status == "infeasible"
    assert all(row.change is None and row.placed < 50 for row in shortage.layouts)

    request = TreeRequest(
        request_id="small",
        question="Find locations for 3 trees at QTSC to maximize shaded sidewalk area at noon on June 1, 2030.",
    )
    plan = plan_qtsc_trees(request, root, "QTSC", "EPSG:32648")
    small = prepare_qtsc_shade(plan, root=root, grants=bundle["grants"])
    result = compare_trees(small, seed=42)
    assert result.eligible == shortage.eligible and result.status == "optimal"
    assert small.screening.versions == large.screening.versions and small.instant == large.instant
    assert len(result.layouts) == 3
    for row in result.layouts:
        assert len(row.ids) == 3 and row.change.before.equals(large.scene.before)
        small.screening.result.validate_layout(row.ids)
        assert row.change.added.area <= result.upper_m2 + 1e-6


def tree_payload(count):
    return {"request_id": "test", "question": f"Find locations for {count} trees at QTSC to maximize "
            "shaded sidewalk area at 12:00 on June 1, 2030."}


@pytest.mark.anyio
async def test_tree_comparison_api_geometry_counts_and_shortage(bundle, confirmed_screening):
    from pyproj import Transformer
    from shapely import transform
    from shapely.geometry import shape

    project = Transformer.from_crs(4326, 32648, always_xy=True)
    root = bundle["root"]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(root)), base_url="http://test") as c:
        rows = []
        for count in (2, 3, 50):
            response = await c.post("/trees/optimize", json=tree_payload(count))
            assert response.status_code == 200
            data = response.json()
            rows.append(data)
            assert data["request_id"] == "test" and data["status"] == "compared"
            assert data["requested"] == count and data["instant"] == NOON.start.isoformat()
            assert data["seed"] == 42 and data["spacing_m"] == 6
            assert "g1:" not in response.text and ".gpkg" not in response.text
            features = {f["id"]: f for f in data["geojson"]["features"]}
            assert len(features) == len(data["geojson"]["features"])
            assert {row["method"] for row in data["layouts"]} == {"random", "greedy", "branch_and_bound"}
            for row in data["layouts"]:
                if count == 50:
                    assert not features and not row["ids"] and row["added_m2"] is row["after_m2"] is None
                    assert data["solver_status"] == "infeasible"
                    continue
                assert len(set(row["ids"])) == row["placed"] == count
                total = 0
                for key in row["ids"]:
                    feature = features[key]
                    props = feature["properties"]
                    point = transform(shape(feature["geometry"]), project.transform, interleaved=False)
                    assert point.x == pytest.approx(round(point.x), abs=1e-7)
                    assert abs(point.y) == pytest.approx(7) and props["nearest_m"] >= 6
                    if props["added_m2"] > 0:
                        shade = features[key + "-shade"]
                        assert shade["properties"]["target_id"] == key
                        poly = transform(shape(shade["geometry"]), project.transform, interleaved=False)
                        assert poly.area == pytest.approx(props["added_m2"], abs=1e-6)
                        total += poly.area
                assert total == pytest.approx(row["added_m2"], abs=1e-6)
                assert row["after_m2"] == pytest.approx(data["before_m2"] + total, abs=1e-6)
        assert len({r["run_id"] for r in rows}) == 3 and len({r["stamp"] for r in rows}) == 1


@pytest.mark.anyio
@pytest.mark.parametrize("change", ["tree_grant", "source_grant", "rules", "stamp", "file"])
async def test_tree_verify_rejects_stale_or_revoked_evidence(bundle, confirmed_screening, change):
    root = bundle["root"]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(root)), base_url="http://test") as c:
        data = (await c.post("/trees/optimize", json=tree_payload(2))).json()
        check = {k: data[k] for k in ("instant", "stamp", "request_id")}
        assert (await c.post("/trees/verify", json=check)).json() == check
        if change == "tree_grant":
            (root / GRANTS).unlink()
        elif change == "source_grant":
            (root / "configs/qtsc_discovery_grants.local.json").write_text("{}")
        elif change == "rules":
            path = root / RULES
            path.write_bytes(path.read_bytes() + b" ")
        elif change == "stamp":
            check["stamp"] = "0" * 64
        else:
            path = data_path(root / FOLDER, "survey_zones")
            path.write_bytes(path.read_bytes() + b" ")
        assert (await c.post("/trees/verify", json=check)).status_code == 409
        if change in ("tree_grant", "source_grant", "file"):
            retry = await c.post("/trees/optimize", json=tree_payload(2))
            assert "geojson" not in retry.json() and ".gpkg" not in retry.text


@pytest.mark.anyio
async def test_tree_access_changed_during_computation(bundle, confirmed_screening, monkeypatch):
    from geospatial_ai.api import tree_optimization

    root = bundle["root"]
    original = tree_optimization.compare_trees

    def revoke(*args, **kwargs):
        result = original(*args, **kwargs)
        (root / GRANTS).write_text("{}")
        return result

    monkeypatch.setattr(tree_optimization, "compare_trees", revoke)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(root)), base_url="http://test") as c:
        response = await c.post("/trees/optimize", json=tree_payload(3))
        assert response.status_code == 409 and "geojson" not in response.json()


@pytest.mark.anyio
async def test_tree_optimization_replays_english_clarifications(bundle, confirmed_screening):
    payload = {"request_id": "ask", "question": "I want to plant 3 trees at QTSC to improve the walking experience.",
               "answers": []}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(bundle["root"])),
                                 base_url="http://test") as c:
        for field, answer in [("task", "Find new locations"), ("metric", "Shaded sidewalk area"),
                              ("time_window", "noon on June 1, 2030")]:
            data = (await c.post("/trees/optimize", json=payload)).json()
            assert data["status"] == "needs_input" and data["field"] == field and "geojson" not in data
            payload["answers"].append(dict(field=field, answer=answer))
        assert (await c.post("/trees/optimize", json=payload)).json()["status"] == "compared"
        payload["answers"][1]["answer"] = "Shaded person-minutes"
        payload["answers"][2]["answer"] = "11:00 to 14:00 on 2030-06-01"
        blocked = (await c.post("/trees/optimize", json=payload)).json()
        assert blocked["status"] == "data_gap" and "geojson" not in blocked
        for extra in ("grants", "plan", "layouts", "seed"):
            assert (await c.post("/trees/optimize", json={**payload, extra: 1})).status_code == 422


def test_solar_reader_returns_only_requested_minutes(bundle):
    _, instant = read_tree_layer("solar_position", NOON, **bundle)
    assert instant.timestamp.tolist() == [NOON.start.isoformat()]
    interval = TimeWindow(start="2030-06-01T04:00Z", end="2030-06-01T07:00Z")
    _, samples = read_tree_layer("solar_position", interval, **bundle)
    assert len(samples) == 180
    assert samples.timestamp.iloc[0] == "2030-06-01T11:00:00+07:00"
    assert samples.timestamp.iloc[-1] == "2030-06-01T13:59:00+07:00"
    with pytest.raises(LookupError):
        read_tree_layer("solar_position", TimeWindow(start=NOON.start + timedelta(seconds=1)), **bundle)


def test_reader_checks_authority_coverage_and_versions(bundle):
    for role in FIELDS:
        meta, table = read_tree_layer(role, NOON, **bundle)
        assert len(table) and meta.role == role and meta.fields == FIELDS[role]
    for when in [TimeWindow(start=SCENARIO.end), TimeWindow(start=SCENARIO.start - timedelta(minutes=1))]:
        with pytest.raises(LookupError):
            read_tree_layer("solar_position", when, **bundle)
    with pytest.raises(LookupError):
        read_tree_layer("pedestrian_occupancy", NOON, **bundle)
    with pytest.raises(FileExistsError):
        build(bundle["root"])


@pytest.mark.parametrize("change", ["revoke", "height", "manifest", "geometry", "config", "absent"])
def test_revocation_and_changed_layers_fail_closed(bundle, change):
    root = bundle["root"]
    if change == "revoke":
        bundle["grants"].pop()
    elif change == "height":
        (root / GRANTS).write_text(json.dumps({BUNDLE: file_version(root / FOLDER / "manifest.json")}))
    elif change == "absent":
        (root / GRANTS).unlink()
    else:
        path = {"manifest": root / FOLDER / "manifest.json", "geometry": data_path(root / FOLDER, "sidewalks"),
                "config": root / SETTINGS}[change]
        path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(LookupError):
        read_tree_layer("sidewalks", NOON, **bundle)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_tree_api_keeps_people_blocked_and_refreshes_authority(bundle):
    payload = {"request_id": "demo", "question": "Where should I plant 50 trees at QTSC to improve walking comfort?"}
    root = bundle["root"]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(root)), base_url="http://test") as c:
        async def check(metric, when):
            response = await c.post("/trees/plan", json={**payload, "answers": [
                {"field": "metric", "answer": metric}, {"field": "time_window", "answer": when},
            ]})
            assert response.status_code == 200 and ".gpkg" not in response.text
            return response.json()

        data = await check("Shaded sidewalk area", "noon on 2030-06-01")
        assert data["status"] == "metadata_matched" and len(data["shade_inputs"]) == 5
        assert "simulated" in data["message"]
        people = await check("Shaded person-minutes", "11:00 to 14:00 on 2030-06-01")
        assert people["status"] == "data_gap"
        assert [s["requirement"]["role"] for s in people["shade_inputs"]
                if s["status"] != "matched"] == ["pedestrian_occupancy"]
        assert (await check("Shaded sidewalk area", "noon on 2030-06-02"))["status"] == "data_gap"
        (root / GRANTS).write_text("{}")
        denied = await check("Shaded sidewalk area", "noon on 2030-06-01")
        assert denied["status"] == "data_gap"
        assert all(s["dataset_id"] is None for s in denied["shade_inputs"])
