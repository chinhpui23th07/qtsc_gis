"""Fixed-cardinality maximum-weight independent set for disjoint tree shadows."""

from dataclasses import dataclass
from math import fsum
from random import Random
from typing import Literal

from .tree_sites import TreeProblem

Selection = tuple[int, ...]
SearchStatus = Literal["optimal", "feasible", "infeasible", "unconfirmed", "insufficient_candidates"]
DEFAULT_NODE_LIMIT = 512


@dataclass(frozen=True)
class SearchResult:
    status: SearchStatus
    selected: Selection | None
    upper_m2: float | None
    nodes: int


def ranked(problem: TreeProblem) -> Selection:
    return tuple(sorted(range(len(problem.ids)), key=lambda i: (-problem.gains[i], problem.ids[i])))


def pack(problem: TreeProblem, count: int, *, seed: int | None = None) -> Selection:
    """Greedy marginal gain, or a reproducible random permutation. May stop short."""
    if type(count) is not int or count < 1:
        raise ValueError("Expected a positive tree count.")
    if seed is None:
        order = ranked(problem)
    else:
        if type(seed) is not int:
            raise ValueError("Expected an integer seed.")
        order = sorted(range(len(problem.ids)), key=problem.ids.__getitem__)
        Random(seed).shuffle(order)
    chosen = []
    blocked = set()
    for i in order:
        if i not in blocked:
            chosen.append(i)
            blocked.update(problem.conflicts[i])
            if len(chosen) == count:
                break
    return tuple(chosen)


def _leaders(problem: TreeProblem, order: Selection, need: int) -> Selection:
    """Upper bound via disjoint cliques. At most one tree fits in each clique.

    Scan by descending gain. Once we have 'need' leaders, every unprocessed site
    is worth at most the last leader, even if each forms a new singleton clique.
    """
    leaders = []
    groups = []
    membership = {}
    for i in order:
        neighbors = problem.conflicts[i]
        adjacent = {membership[j] for j in neighbors if j in membership}
        for group in sorted(adjacent):
            if groups[group] <= neighbors:
                groups[group].add(i)
                membership[i] = group
                break
        else:
            membership[i] = len(groups)
            groups.append({i})
            leaders.append(i)
            if len(leaders) == need:
                break
    return tuple(leaders)


def solve(problem: TreeProblem, count: int, *, initial: Selection = (),
          node_limit: int = DEFAULT_NODE_LIMIT) -> SearchResult:
    """Branch on conflicting leaders. Keep a valid upper bound on early termination."""
    if type(count) is not int or count < 1 or type(node_limit) is not int or node_limit < 1:
        raise ValueError("Expected a positive tree count and search budget.")
    chosen = set(initial)
    if initial and (len(initial) != count or len(chosen) != count
                    or any(not 0 <= i < len(problem.ids) or chosen & problem.conflicts[i] for i in initial)):
        raise ValueError("The initial layout must be complete and compatible.")
    if len(problem.ids) < count:
        return SearchResult("insufficient_candidates", None, None, 0)

    def score(indices: Selection) -> float:
        return fsum(problem.gains[i] for i in indices)

    best = initial or None
    value = score(initial) if initial else -1.0
    pending = [(ranked(problem), (), float("inf"))]
    nodes = 0
    while pending and nodes < node_limit:
        order, fixed, parent_bound = pending.pop()
        nodes += 1
        need = count - len(fixed)
        if parent_bound <= value or len(order) < need:
            continue
        leaders = _leaders(problem, order, need)
        if len(leaders) < need:
            continue
        layout = fixed + leaders
        upper = score(layout)
        if upper <= value:
            continue
        group = set(leaders)
        pivot = next((i for i in leaders if problem.conflicts[i] & group), None)
        if pivot is None:
            best, value = layout, upper
            continue
        # Every feasible layout either includes this site or excludes it.
        rest = tuple(i for i in order if i != pivot)
        compatible = tuple(i for i in rest if i not in problem.conflicts[pivot])
        pending.append((rest, fixed, upper))
        pending.append((compatible, fixed + (pivot,), upper))

    bound = max((b for _, _, b in pending), default=-1.0)
    if bound > value:
        return SearchResult("feasible" if best else "unconfirmed", best, bound, nodes)
    if best is None:
        return SearchResult("infeasible", None, None, nodes)
    return SearchResult("optimal", best, value, nodes)
