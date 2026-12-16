"""B06.6 fixed-scope ranking checks using hand-computed centreline lengths."""

import json

import geopandas as gpd
import pytest
from pydantic import ValidationError
from pyproj import Transformer
from shapely import LineString, Point, box, transform
from shapely.affinity import translate
from shapely.geometry import mapping

from geospatial_ai.adapters import qtsc_discovery as adapter
from geospatial_ai.orchestration import discovery as engine
from geospatial_ai.schemas.discovery import DiscoveryRequest
from geospatial_ai.schemas.sensitivity import SensitivityResult

WHOLE = DiscoveryRequest(scope="whole_site")


def road(length, y):
    return LineString([(0, y), (length, y)])


def selection(x, y, width=10):
    to_web = Transformer.from_crs(32648, 4326, always_xy=True)
    poly = translate(box(x, y, x + width, y + 10), 678000, 1200300)
    return DiscoveryRequest(scope="polygon", polygon=mapping(
        transform(poly, to_web.transform, interleaved=False),
    ))


@pytest.fixture
def scene(monkeypatch):
    cfg = adapter.load_config()
    roles = {role: (v.dataset_id, v.dataset_version) for role, v in cfg.layers.items()}
    layers = {
        "boundary": {"site": box(-10, -100, 180, 210)},
        "roads": {"C": road(30, 120), "A": road(100, 0), "B": road(50, 60),
                  "D": road(10, 180), "E": road(30, -60)},
        "trees": {"T1": Point(25, 0), "T2": Point(75, 0),
                  "T3": Point(5, 180), "T4": Point(15, -60)},
        "pedestrian_routes": {"walk": road(40, 60)},
    }
    seen = []

    def read(config, catalog, role, root):
        match = catalog.query(config.requirement(role))
        if not match.candidates:
            raise LookupError("Restricted source")
        seen.append(role)
        if role not in layers:
            raise FileNotFoundError("Missing private file")
        return match.candidates[0], gpd.GeoSeries(
            {key: translate(g, 678000, 1200300) for key, g in layers[role].items()},
            crs="EPSG:32648",
        )

    monkeypatch.setattr(engine, "read_layer", read)
    return roles, layers, seen


def run(scene, objective="total_gap", request=WHOLE, **options):
    return engine.discover_qtsc_sensitivity(
        request, grants=set(scene[0].values()), objective=objective, **options,
    )


def table(result):
    return {r.seg_id: [(s.length_m, s.rank) for s in r.scores] for r in result.rows}


def test_rank_reversals_drops_and_unchanged_scores(scene):
    result = run(scene)
    assert result.status == "evaluated"
    assert scene[2] == ["boundary", "roads", "trees"]
    assert result.settings.corridor_radius_m is None
    assert [s.tree_radius_m for s in result.rows[0].scores] == [10, 15, 20]
    # A loses four times the radius, while B and C retain the same lengths.
    assert table(result) == {
        "A": [(60, 1), (40, 2), (20, 3)],
        "B": [(50, 2), (50, 1), (50, 1)],
        "C": [(30, 3), (30, 3), (30, 2)],
        "D": [(0, None)] * 3, "E": [(10, 4), (0, None), (0, None)],
    }
    first, second = result.comparisons
    assert first.changed_segment_ids == ("A", "B", "E")
    assert second.changed_segment_ids == ("A", "C")
    assert first.leaders_before == ("A",) and first.leaders_after == ("B",)
    assert "A went from 60.00 m to 40.00 m" in first.explanation
    assert "B went from 50.00 m to 50.00 m" in first.explanation
    assert second.leaders_before == second.leaders_after == ("B",)
    assert "other ranks changed" in second.explanation
    assert SensitivityResult.model_validate_json(result.model_dump_json()) == result


def test_corridor_is_prepared_once_and_never_changes(scene, monkeypatch):
    original = engine.prepare_corridors
    calls = []

    def prepare(*args):
        calls.append(args[2:])
        return original(*args)

    monkeypatch.setattr(engine, "prepare_corridors", prepare)
    result = run(scene, "corridor_gap", corridor_radius_m=5)
    assert calls == [(5, 64)]
    assert scene[2] == ["boundary", "roads", "trees", "pedestrian_routes"]
    assert result.settings.corridor_radius_m == 5
    assert table(result)["B"] == [(45, 1)] * 3
    assert table(result)["A"] == [(0, None)] * 3
    assert all(not c.changed_segment_ids for c in result.comparisons)
    assert all(c.leaders_before == c.leaders_after == ("B",) for c in result.comparisons)
    assert "tested radii" in result.limitation and "pedestrian traffic" in result.limitation


def test_tie_appears_then_breaks_without_id_tiebreak(scene):
    scene[1]["roads"]["B"] = road(40, 60)
    result = run(scene)
    first, second = result.comparisons
    assert first.leaders_after == second.leaders_before == ("A", "B")
    assert first.leaders_before == ("A",) and second.leaders_after == ("B",)
    assert table(result)["C"][1] == (30, 3)
    assert table(result)["A"][1] == table(result)["B"][1] == (40, 1)


def test_tied_leaders_stay_tied_with_reordered_inputs(scene):
    scene[1]["roads"]["F"] = road(50, 60)
    a = run(scene)
    scene[1]["roads"] = dict(reversed(scene[1]["roads"].items()))
    b = run(scene)
    assert a.rows == b.rows and a.comparisons == b.comparisons
    assert a.comparisons[1].leaders_after == ("B", "F")
    assert a.run_id != b.run_id


def test_last_rank_disappears_and_zero_is_not_a_winner(scene):
    scene[1]["roads"] = {"E": road(30, -60)}
    result = run(scene)
    first, second = result.comparisons
    assert first.leaders_before == ("E",) and first.leaders_after == ()
    assert first.changed_segment_ids == ("E",)
    assert second.changed_segment_ids == second.leaders_after == ()
    assert "No positive lengths" in second.explanation


def test_no_overlap_is_distinct_from_missing_routes(scene):
    scene[1]["pedestrian_routes"]["walk"] = road(50, 30)
    result = run(scene, "corridor_gap")
    assert result.status == "evaluated" and len(result.rows) == 5
    assert all(r.insight_id is None for r in result.rows)
    assert all(score.length_m == 0 and score.rank is None for r in result.rows for score in r.scores)


@pytest.mark.parametrize("objective,group", [("total_gap", 1), ("corridor_gap", 2)])
def test_every_measurement_matches_its_own_b065_run(scene, objective, group):
    result = run(scene, objective)
    for i, radius in enumerate((10, 15, 20)):
        report = engine.discover_qtsc_insights(
            WHOLE, grants=set(scene[0].values()), tree_radius_m=radius,
        )
        items = {item.subject_id: item for item in report.groups[group].items}
        assert report.discovery.area == result.discovery.area
        for row in result.rows:
            score = row.scores[i]
            if score.rank is None:
                assert row.seg_id not in items and score.length_m == 0
            else:
                item = items[row.seg_id]
                assert row.insight_id == item.insight_id
                assert score.length_m == item.metrics[objective].value and score.rank == item.rank


def test_clipped_scope_is_fixed_across_scenarios(scene):
    result = run(scene, request=selection(-20, -5, 50))
    assert result.discovery.area.clipped and len(result.rows) == 1
    assert [s.length_m for s in result.rows[0].scores] == pytest.approx([15, 10, 5])
    assert all(c.leaders_after == ("A",) for c in result.comparisons)


def test_no_targets_and_outside(scene):
    empty = run(scene, request=selection(120, 0))
    assert empty.status == "no_targets" and not empty.rows and not empty.comparisons
    scene[2].clear()
    outside = run(scene, request=selection(210, 0))
    assert outside.status == "blocked" and not outside.rows
    assert scene[2] == ["boundary"]


@pytest.mark.parametrize("role", ["boundary", "roads", "trees", "pedestrian_routes"])
def test_revoked_or_missing_input_never_switches_objective(scene, role):
    roles, layers, seen = scene
    assert run(scene, "corridor_gap").status == "evaluated"
    del layers[role]
    missing = run(scene, "corridor_gap")
    seen.clear()
    dataset_id, version = roles.pop(role)
    denied = run(scene, "corridor_gap")
    assert role not in seen
    assert missing.discovery == denied.discovery
    for result in (missing, denied):
        assert result.status == "blocked" and not result.rows and not result.comparisons
        assert result.settings.objective == "corridor_gap"
        assert dataset_id not in result.model_dump_json() and version not in result.model_dump_json()
    if role == "pedestrian_routes":
        assert run(scene).status == "evaluated"


@pytest.mark.parametrize("objective,radius", [
    ("other", None), ("total_gap", 10), ("corridor_gap", -5), ("corridor_gap", 0),
    ("corridor_gap", True), ("corridor_gap", float("nan")), ("corridor_gap", float("inf")),
])
def test_invalid_settings_rejected_before_data_access(scene, objective, radius):
    with pytest.raises(ValidationError):
        run(scene, objective, corridor_radius_m=radius)
    assert not scene[2]


@pytest.mark.parametrize("invalid", ["radius", "length", "leader", "changes", "rank", "wrong_order"])
def test_invalid_comparisons_rejected(scene, invalid):
    data = run(scene).model_dump(mode="json")
    if invalid == "radius":
        data["rows"][0]["scores"][1]["tree_radius_m"] = 10
    elif invalid == "length":
        data["rows"][0]["scores"][1]["length_m"] = 90
    elif invalid == "leader":
        data["comparisons"][0]["leaders_after"] = []
    elif invalid == "changes":
        data["comparisons"][1]["changed_segment_ids"] = []
    elif invalid == "wrong_order":
        data["rows"][1]["scores"][0]["rank"] = 7
    else:
        data["rows"][0]["scores"][0]["rank"] = None
    with pytest.raises(ValidationError):
        SensitivityResult.model_validate(data)


def test_default_grants_do_not_expand():
    grants = set(json.loads((adapter.ROOT / "configs/qtsc_demo_grants.json").read_text()).items())
    result = engine.discover_qtsc_sensitivity(WHOLE, grants=grants, objective="total_gap")
    assert result.status == "blocked" and not result.rows
