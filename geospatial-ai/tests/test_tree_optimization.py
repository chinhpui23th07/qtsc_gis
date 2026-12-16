"""Validate solver decisions by enumerating actual sidewalk overlays on a small strip."""

from dataclasses import replace
from datetime import datetime
from itertools import combinations

import geopandas as gpd
import pytest
from shapely import Point, box

from geospatial_ai.optimization.tree_sites import build_problem
from geospatial_ai.orchestration.tree_candidates import CandidateRun
from geospatial_ai.orchestration.tree_optimization import compare_trees
from geospatial_ai.orchestration.tree_shade import ShadeRun
from geospatial_ai.spatial.tree_candidates import ScreeningRules, screen_candidates
from geospatial_ai.spatial.tree_shade import Sun, prepare_shade


def strip(count, *, covered=False, empty=False):
    def series(values):
        return gpd.GeoSeries(values, crs=32648)

    walks = series({"A": box(0, -2, 14, 0)})
    rules = ScreeningRules(version="test", source="Hand fixture", grid_step_m=1,
                           pit_radius_m=0.5, field_checks=("Verify utilities.",))
    pool = screen_candidates(
        series({"A": box(0, 0, 5 if empty else 14, 2)}), walks, series({"T": Point(0, 1)}),
        requested=count, rules=rules, strip_width_m=2, existing_radius_m=3, proposed_radius_m=3,
    )
    block = box(0, -2, 14, 0) if covered else box(4, -2, 6, 0)
    scene = prepare_shade(
        walks, gpd.GeoDataFrame({"height": [1]}, index=["B"], geometry=[block], crs=32648),
        gpd.GeoDataFrame({"height": [5]}, index=["T"], geometry=[Point(0, 1).buffer(3)], crs=32648),
        Sun(0, 90),
    )
    return ShadeRun(datetime.fromisoformat("2030-06-01T12:00+07:00"), CandidateRun(pool, rules, {}, 1, 0),
                    scene, Point(0, 0).buffer(3, quad_segs=32))


@pytest.mark.parametrize("count", [1, 2])
def test_exact_value_matches_enumeration_by_full_polygon_overlay(count):
    run = strip(count)
    ids = tuple(f"g1:{x}:1" for x in range(6, 14))
    assert set(build_problem(run).ids) == set(ids)
    feasible = {}
    for combo in combinations(ids, count):
        if count == 1 or int(combo[1].split(":")[1]) - int(combo[0].split(":")[1]) >= 6:
            feasible[frozenset(combo)] = run.evaluate(combo).added.area
    result = compare_trees(run, seed=42)
    assert result.status == "optimal"
    assert result.upper_m2 == pytest.approx(max(feasible.values()), abs=1e-8)
    assert "branch_and_bound" in result.best_methods
    for layout in result.layouts:
        if layout.change is not None:
            assert len(layout.ids) == count
            assert layout.change.added.area == pytest.approx(feasible[frozenset(layout.ids)])
    assert result.layouts[-1].change.added.area == pytest.approx(max(feasible.values()))


def test_no_sunny_area_is_a_real_zero_and_all_complete_methods_tie():
    result = compare_trees(strip(1, covered=True), seed=42)
    assert result.best_methods == ("random", "greedy", "branch_and_bound")
    assert all(row.change.added.is_empty for row in result.layouts)
    assert result.status == "optimal" and result.upper_m2 == 0


@pytest.mark.parametrize("empty,status", [(True, "insufficient_candidates"), (False, "infeasible")])
def test_no_partial_plan_and_no_fake_zero(empty, status):
    result = compare_trees(strip(50 if empty else 3, empty=empty), seed=42)
    assert result.status == status and not result.best_methods
    assert all(row.change is None and not row.ids for row in result.layouts)
    assert result.upper_m2 is None


def test_overlap_assumption_is_checked():
    run = strip(2)
    with pytest.raises(ValueError, match="Overlapping"):
        compare_trees(replace(run, template_shadow=Point(0, 0).buffer(3.1)), seed=42)


def test_random_baseline_requires_seed():
    with pytest.raises(ValueError, match="seed"):
        compare_trees(strip(2), seed=None)
