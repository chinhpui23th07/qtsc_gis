"""Compare fixed-count planting methods on a single prepared QTSC shade scene."""

from dataclasses import dataclass
from math import fsum, isclose
from time import perf_counter
from typing import Literal

from geospatial_ai.optimization.tree_sites import build_problem
from geospatial_ai.optimization.tree_solver import DEFAULT_NODE_LIMIT, SearchStatus, Selection, pack, solve
from geospatial_ai.spatial.tree_shade import ShadeChange

from .tree_shade import ShadeRun

AREA_TOLERANCE_M2 = 1e-6
Method = Literal["random", "greedy", "branch_and_bound"]


@dataclass(frozen=True)
class TreeLayout:
    method: Method
    ids: tuple[str, ...]
    placed: int
    change: ShadeChange | None
    seconds: float


@dataclass(frozen=True)
class TreeComparison:
    run: ShadeRun
    seed: int
    eligible: int
    layouts: tuple[TreeLayout, ...]
    status: SearchStatus
    upper_m2: float | None
    nodes: int
    node_limit: int
    scoring_seconds: float

    @property
    def best_methods(self) -> tuple[str, ...]:
        measured = {row.method: row.change.added.area for row in self.layouts if row.change}
        if not measured:
            return ()
        best = max(measured.values())
        return tuple(name for name, area in measured.items() if best - area <= AREA_TOLERANCE_M2)


def compare_trees(run: ShadeRun, *, seed: int, node_limit: int = DEFAULT_NODE_LIMIT) -> TreeComparison:
    if type(seed) is not int:
        raise ValueError("An integer seed is required for the random baseline.")
    start = perf_counter()
    problem = build_problem(run)
    scoring_seconds = perf_counter() - start
    pool = run.screening.result
    count = pool.requested

    def measure(method: Method, indices: Selection, started: float) -> TreeLayout:
        if len(indices) != count:
            # Preserve the diagnostic count without publishing a smaller proposal or a zero score.
            return TreeLayout(method, (), len(indices), None, perf_counter() - started)
        ids = tuple(problem.ids[i] for i in indices)
        change = run.evaluate(ids)
        gain = change.added.area
        expected = fsum(problem.gains[i] for i in indices)
        for check in (expected, change.after.area - change.before.area):
            if not isclose(check, gain, abs_tol=AREA_TOLERANCE_M2, rel_tol=0):
                raise ValueError("Layout gain disagrees with the full sidewalk overlay.")
        return TreeLayout(method, ids, count, change, perf_counter() - started)

    start = perf_counter()
    random = pack(problem, count, seed=seed)
    random_row = measure("random", random, start)
    start = perf_counter()
    greedy = pack(problem, count)
    greedy_row = measure("greedy", greedy, start)
    start = perf_counter()
    index = {key: i for i, key in enumerate(problem.ids)}
    witness = tuple(index[key] for key in pool.witness)
    complete = (s for s in (greedy, witness, random) if len(s) == count)
    initial = max(complete, key=lambda s: fsum(problem.gains[i] for i in s), default=())
    search = solve(problem, count, initial=initial, node_limit=node_limit)
    proposal = measure("branch_and_bound", search.selected or (), start)
    return TreeComparison(run, seed, len(problem.ids), (random_row, greedy_row, proposal),
                          search.status, search.upper_m2, search.nodes, node_limit, scoring_seconds)
