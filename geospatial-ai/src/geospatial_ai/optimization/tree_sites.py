"""Score all eligible tree centres at a single instant and index spacing conflicts."""

from dataclasses import dataclass
from math import hypot, isfinite

import shapely
from shapely import STRtree

from geospatial_ai.orchestration.tree_shade import ShadeRun
from geospatial_ai.spatial.discovery import polygon_parts


@dataclass(frozen=True)
class TreeProblem:
    ids: tuple[str, ...]
    gains: tuple[float, ...]
    conflicts: tuple[frozenset[int], ...]

    def __post_init__(self) -> None:
        n = len(self.ids)
        if (len(set(self.ids)) != n or len(self.gains) != n or len(self.conflicts) != n
                or not all(isfinite(v) and v >= 0 for v in self.gains)):
            raise ValueError("Expected distinct IDs with one finite nonnegative gain per site.")
        for i, neighbors in enumerate(self.conflicts):
            if any(j == i or not 0 <= j < n or i not in self.conflicts[j] for j in neighbors):
                raise ValueError("Expected symmetric conflicts between distinct sites.")


def build_problem(run: ShadeRun) -> TreeProblem:
    """All new shadows are translations of one disk. Compatible disks have disjoint interiors."""
    pool = run.screening.result
    template = run.template_shadow
    centre = template.centroid
    radius = max(hypot(x - centre.x, y - centre.y) for x, y in shapely.get_coordinates(template))
    if 2 * radius > pool.new_spacing_m + 1e-7:
        raise ValueError("Overlapping proposed shadows require a different objective.")

    ids = tuple(sorted(k for k, c in pool.candidates.items() if c.state == "eligible_demo"))
    if not ids:
        return TreeProblem((), (), ())
    points = [pool.candidates[key].point for key in ids]
    tree = STRtree(points)
    left, right = tree.query(points, predicate="dwithin", distance=pool.new_spacing_m)
    distances = shapely.distance(tree.geometries[left], tree.geometries[right])
    conflicts = [set() for _ in ids]
    for i, j, d in zip(left, right, distances):
        if i != j and d < pool.new_spacing_m:
            conflicts[i].add(int(j))

    # Clip each shadow to the previously sunny sidewalk pieces in its vicinity.
    sunny = run.scene.sidewalks.difference(run.scene.before)
    parts = STRtree(list(polygon_parts(sunny)))
    gains = [0.0] * len(ids)
    for start in range(0, len(ids), 256):
        shadows = [run.candidate_shadow(k) for k in ids[start:start + 256]]
        rows, cols = parts.query(shadows, predicate="intersects")
        clipped = shapely.intersection([shadows[i] for i in rows], parts.geometries[cols])
        for row, area in zip(rows, shapely.area(clipped)):
            gains[start + row] += float(area)
    return TreeProblem(ids, tuple(gains), tuple(map(frozenset, conflicts)))
