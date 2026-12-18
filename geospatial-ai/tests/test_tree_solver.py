"""Independent enumeration and edge cases for fixed-count tree placement."""

from itertools import combinations
from math import dist
from random import Random

import pytest

from geospatial_ai.optimization.tree_sites import TreeProblem
from geospatial_ai.optimization.tree_solver import pack, solve


def problem(points, gains):
    return TreeProblem(
        tuple(f"p{i}" for i in range(len(points))), tuple(gains),
        tuple(frozenset(j for j, b in enumerate(points) if i != j and dist(a, b) < 6)
              for i, a in enumerate(points)),
    )


def exhaustive(points, gains, count):
    """Calculate pair feasibility directly from coordinates, independent of solver state."""
    feasible = {}
    for subset in combinations(range(len(points)), count):
        if all(sum((a - b)**2 for a, b in zip(points[i], points[j])) >= 36
               for i, j in combinations(subset, 2)):
            feasible[subset] = sum(gains[i] for i in subset)
    return feasible


TRAP = problem([(0, 0), (-4, 0), (4, 0), (12, 0)], [10, 7, 7, 1])


def test_branching_improves_on_greedy():
    greedy = pack(TRAP, 2)
    assert greedy == (0, 3)
    result = solve(TRAP, 2, initial=greedy)
    assert result.status == "optimal" and result.nodes > 1
    assert result.upper_m2 == 14 and result.selected == (1, 2)


def test_proof_budget_preserves_bounds():
    partial = solve(TRAP, 2, node_limit=1)
    assert partial.status == "unconfirmed" and partial.selected is None
    incumbent = solve(TRAP, 2, initial=(0, 3), node_limit=1)
    assert incumbent.status == "feasible" and incumbent.selected == (0, 3)
    assert partial.upper_m2 == incumbent.upper_m2 == 17


def test_greedy_shortage_does_not_prove_infeasibility():
    case = problem([(0, 0), (-4, 0), (4, 0)], [10, 7, 7])
    assert pack(case, 2) == (0,)
    assert solve(case, 2).selected == (1, 2)
    assert solve(case, 3).status == "infeasible"
    assert solve(case, 4).status == "insufficient_candidates"
    assert solve(problem([], []), 1).selected is None


@pytest.mark.parametrize("gains", [(0, 0, 0), (2, 2, 2)])
def test_tied_optima_at_exact_spacing(gains):
    points = [(0, 0), (6, 0), (12, 0)]
    case = problem(points, gains)
    expected = exhaustive(points, gains, 2)
    assert len(expected) == 3
    for initial in ((), (1, 2)):
        search = solve(case, 2, initial=initial)
        assert search.status == "optimal"
        assert expected[search.selected] == search.upper_m2 == max(expected.values())
    assert pack(case, 2) == (0, 1)


def test_seed_is_reproducible_and_independent_of_input_order():
    a = TreeProblem(("B", "A", "C", "D"), (1,) * 4, (frozenset(),) * 4)
    b = TreeProblem(tuple(reversed(a.ids)), a.gains, a.conflicts)
    for seed in (None, 0, 42):
        assert [a.ids[i] for i in pack(a, 2, seed=seed)] == [b.ids[i] for i in pack(b, 2, seed=seed)]
    assert pack(a, 2, seed=0) != pack(a, 2, seed=42)


def test_enumerate_100_small_grids_for_five_counts():
    rng = Random(75)
    for _ in range(100):
        points = rng.sample([(x, y) for x in range(15) for y in range(12)], 9)
        gains = [rng.randrange(12) for _ in points]
        case = problem(points, gains)
        for count in range(1, 6):
            scores = exhaustive(points, gains, count)
            greedy = pack(case, count)
            result = solve(case, count, initial=greedy if len(greedy) == count else ())
            if scores:
                assert result.status == "optimal"
                assert scores[tuple(sorted(result.selected))] == max(scores.values()) == result.upper_m2
            else:
                assert result.status == "infeasible" and result.selected is None


@pytest.mark.parametrize("changes", [
    dict(count=0), dict(count=True), dict(count=1.5), dict(node_limit=0),
    dict(initial=(0, 0)), dict(initial=(0, 1)), dict(initial=(2,)), dict(initial=(1, 9)),
])
def test_bad_request_or_invalid_incumbent(changes):
    with pytest.raises(ValueError):
        solve(TRAP, **{"count": 2, **changes})


@pytest.mark.parametrize("changes", [
    dict(ids=("A", "A")), dict(gains=(0, -1)), dict(gains=(float("nan"), 0)),
    dict(conflicts=(frozenset({1}), frozenset())), dict(conflicts=(frozenset({0}), frozenset())),
])
def test_invalid_problem(changes):
    with pytest.raises(ValueError):
        TreeProblem(**{"ids": ("A", "B"), "gains": (1, 2), "conflicts": (frozenset(),) * 2, **changes})
