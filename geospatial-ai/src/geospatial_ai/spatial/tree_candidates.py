"""Deterministic point screening in projected metres. No shade ranking or field approval."""

from collections import defaultdict
from dataclasses import dataclass
from math import ceil, dist, floor, isfinite
from typing import Literal

import geopandas as gpd
import shapely
from pydantic import Field
from shapely import Point, STRtree

from geospatial_ai.schemas._base import Contract, Text

from .discovery import polygon_parts, validate_polygon_layer


class ScreeningRules(Contract):
    version: Text
    source: Text
    grid_step_m: int = Field(strict=True, gt=0)
    pit_radius_m: float = Field(strict=True, gt=0)
    field_checks: tuple[Text, ...] = Field(min_length=1)


@dataclass(frozen=True, slots=True)
class Candidate:
    candidate_id: str
    segment_id: str
    point: Point
    edge_m: float
    nearest_tree_id: str
    existing_distance_m: float
    sidewalk_distance_m: float | None
    state: Literal["eligible_demo", "rejected", "unverified"]
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class Screening:
    requested: int
    candidates: dict[str, Candidate]
    existing_spacing_m: float
    new_spacing_m: float
    witness: tuple[str, ...]
    status: Literal["sufficient_demo", "insufficient_candidates", "unconfirmed"]

    def validate_layout(self, ids: tuple[str, ...]) -> None:
        """Check the entire requested layout, including conflicts across segments."""
        if len(ids) != self.requested or len(set(ids)) != self.requested:
            raise ValueError("Supply exactly the requested number of distinct locations.")
        points = []
        for key in ids:
            site = self.candidates.get(key)
            if not site or site.state != "eligible_demo" or site.existing_distance_m < self.existing_spacing_m:
                raise ValueError("Unknown or ineligible tree location.")
            points.append(site.point)
        index = STRtree(points)
        for i, point in enumerate(points):
            for j in index.query(point, predicate="dwithin", distance=self.new_spacing_m):
                if j < i and point.distance(points[j]) < self.new_spacing_m:
                    raise ValueError("New trees are too close to each other.")


def _grid(zones: gpd.GeoSeries, step: int) -> dict[tuple[int, int], str]:
    """Anchor at projected (0, 0). Assign shared edges to the first segment ID."""
    owners = {}
    for segment, zone in zones.sort_index().items():
        for part in polygon_parts(zone):
            west, south, east, north = part.bounds
            xs = range(ceil(west / step) * step, floor(east / step) * step + 1, step)
            ys = range(ceil(south / step) * step, floor(north / step) * step + 1, step)
            if not xs or not ys:
                continue
            # Include boundaries for diagnostics. Bound the temporary mask on long strips.
            rows = max(1, 65536 // len(xs))
            for start in range(0, len(ys), rows):
                block = ys[start:start + rows]
                mask = shapely.intersects_xy(part, list(xs), [[y] for y in block])
                for row, col in zip(*mask.nonzero()):
                    owners.setdefault((xs[col], block[row]), segment)
    return owners


def _witness(candidates: dict[str, Candidate], spacing: float, requested: int) -> tuple[str, ...]:
    """Try one deterministic packing. A short packing is not an upper bound."""
    buckets = defaultdict(list)
    chosen = []
    for key, site in candidates.items():
        if site.state != "eligible_demo":
            continue
        xy = (site.point.x, site.point.y)
        x, y = (floor(v / spacing) for v in xy)
        if any(dist(xy, other) < spacing
               for i in range(x - 1, x + 2) for j in range(y - 1, y + 2)
               for other in buckets.get((i, j), ())):
            continue
        buckets[x, y].append(xy)
        chosen.append(key)
        if len(chosen) == requested:
            break
    return tuple(chosen)


def screen_candidates(zones: gpd.GeoSeries, sidewalks: gpd.GeoSeries, existing: gpd.GeoSeries, *,
                      requested: int, rules: ScreeningRules, strip_width_m: float,
                      existing_radius_m: float, proposed_radius_m: float) -> Screening:
    """Use segment-indexed survey/walk polygons and tree-indexed existing centres."""
    if type(requested) is not int or requested < 1:
        raise ValueError("Expected a positive whole number of trees.")
    if not all(isfinite(v) and v > 0 for v in (strip_width_m, existing_radius_m, proposed_radius_m)):
        raise ValueError("Expected positive finite dimensions in metres.")
    for layer in zones, sidewalks:
        validate_polygon_layer(layer)
    if (existing.empty or existing.crs != zones.crs or not existing.index.is_unique
            or not existing.geom_type.eq("Point").all() or not existing.is_valid.all()
            or existing.is_empty.any() or existing.has_z.any() or shapely.has_m(existing.array).any()):
        raise ValueError("Expected existing tree centres in the survey CRS.")
    for layer in zones, sidewalks, existing:
        if not all(isinstance(k, str) and k.strip() for k in layer.index):
            raise ValueError("Expected nonempty segment and tree IDs.")

    old_gap = existing_radius_m + proposed_radius_m
    new_gap = 2 * proposed_radius_m
    owners = _grid(zones, rules.grid_step_m)
    if not owners:
        return Screening(requested, {}, old_gap, new_gap, (), "insufficient_candidates")
    coords = sorted(owners)
    points = shapely.points(coords)
    # Internal segment seams do not constrain pit clearance. Holes do.
    boundary = shapely.union_all(zones.sort_index().array).boundary
    edges = STRtree(shapely.get_parts(boundary))
    clearances = shapely.distance(points, edges.geometries[edges.nearest(points)])
    walks = shapely.distance(points, [sidewalks.get(owners[xy]) for xy in coords])
    trees = existing.sort_index()
    pairs, distances = STRtree(trees.array).query_nearest(points, return_distance=True)
    nearest = {}
    for row, tree, distance in zip(*pairs, distances):
        # STRtree does not guarantee traversal order for equidistant trees.
        nearest[row] = min(nearest.get(row, (float("inf"), "")), (float(distance), trees.index[tree]))

    candidates = {}
    for i, (x, y) in enumerate(coords):
        segment = owners[x, y]
        distance, tree_id = nearest[i]
        edge = float(clearances[i])
        walk = float(walks[i]) if segment in sidewalks.index else None
        reasons = []
        if edge < rules.pit_radius_m:
            reasons.append("insufficient_pit_clearance")
        if distance < old_gap:
            reasons.append("too_close_to_existing_tree")
        rejected = bool(reasons)
        if walk is None:
            reasons.append("missing_sidewalk_segment")
        elif walk > strip_width_m + 1e-7:
            reasons.append("sidewalk_link_unverified")
        state = "rejected" if rejected else "unverified" if reasons else "eligible_demo"
        key = f"g{rules.grid_step_m}:{x}:{y}"
        candidates[key] = Candidate(key, segment, points[i], edge, tree_id, distance, walk,
                                    state, tuple(reasons) or ("passed_demo_checks",))

    witness = _witness(candidates, new_gap, requested)
    count = sum(site.state == "eligible_demo" for site in candidates.values())
    status = ("sufficient_demo" if len(witness) == requested else
              "insufficient_candidates" if count < requested else "unconfirmed")
    result = Screening(requested, candidates, old_gap, new_gap, witness, status)
    if status == "sufficient_demo":
        result.validate_layout(witness)
    return result
