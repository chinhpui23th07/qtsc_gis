"""Search local grid points, then verify the winning point through B02."""

from dataclasses import dataclass
from math import floor, hypot
from typing import Literal, Self

from pydantic import Field, model_validator
from shapely import STRtree, distance, points
from shapely.geometry import shape

from geospatial_ai.orchestration.pole import LayerReader, evaluate_pole
from geospatial_ai.schemas._base import Contract, Text
from geospatial_ai.schemas.pole import PoleAssessment, PolePoint
from geospatial_ai.spatial.proximity import EPSILON_M


class SearchSettings(Contract, frozen=True):
    version: Text
    radius_m: float = Field(gt=0)
    step_m: float = Field(gt=0)
    minimum_gain_m: float = Field(gt=0)

    @model_validator(mode="after")
    def check_grid(self) -> Self:
        if not 1 <= self.radius_m / self.step_m <= 50:
            raise ValueError("Use between 1 and 50 grid steps per radius.")
        return self


@dataclass(frozen=True)
class SearchResult:
    status: Literal["found", "blocked", "no_candidate"]
    message: str
    sampled: int = 0
    candidate: PoleAssessment | None = None
    shift_m: float | None = None


def _margin(result: PoleAssessment) -> float:
    return min(check.nearest_m - check.threshold_m
               for check in (result.utility_2d, result.building_2d))


def find_nearby(original: PoleAssessment, read: LayerReader, settings: SearchSettings) -> SearchResult:
    if original.site.status != "pass":
        return SearchResult("blocked", "Select a point inside the site before searching.")
    checks = (original.utility_2d, original.building_2d)
    if any(c.status == "unknown" or c.nearest_m is None for c in checks):
        return SearchResult("blocked", "Both building and utility data are required for comparison.")

    site = shape(original.boundary.geometry.model_dump())
    radius, step = settings.radius_m, settings.step_m
    n = floor(radius / step)
    offsets = [(i * step, j * step) for i in range(-n, n + 1) for j in range(-n, n + 1)
               if 0 < hypot(i, j) * step <= radius]
    x, y = original.point.coordinates
    candidates = points([(x + dx, y + dy) for dx, dy in offsets])
    rules = original.rules
    edge = max(rules.utility_radius_m, rules.building_radius_m)
    eligible = site.contains(candidates) & (distance(candidates, site.boundary) >= edge - EPSILON_M)
    margins = []
    for role, limit in (("underground_utilities", rules.utility_radius_m),
                        ("buildings", rules.building_radius_m)):
        records = read(role)
        if not records:
            return SearchResult("blocked", "The comparison layers are unavailable.")
        index = STRtree([shape(f.geometry.model_dump()) for f in records])
        nearest = index.geometries.take(index.nearest(candidates))
        margins.append(distance(candidates, nearest) - limit)

    # If both tests already pass, require a meaningful improvement over the original.
    already_clear = all(c.status == "pass" for c in checks)
    target = _margin(original) + settings.minimum_gain_m if already_clear else 0
    ranked = []
    for i, (dx, dy) in enumerate(offsets):
        margin = min(margins[0][i], margins[1][i])
        if eligible[i] and margin > EPSILON_M and margin + EPSILON_M >= target:
            ranked.append((hypot(dx, dy), -margin, dx, dy))

    for shift, _, dx, dy in sorted(ranked):
        point = PolePoint(coordinates=(x + dx, y + dy), crs=original.point.crs)
        result = evaluate_pole(point, rules, snapshot=original.snapshot, read=read)
        if not all(c.status == "pass" for c in (result.site, result.utility_2d, result.building_2d)):
            continue
        if _margin(result) + EPSILON_M < target:
            continue
        reason = ("The smallest 2D clearance margin increases by at least "
                  f"{settings.minimum_gain_m:g} m." if already_clear else
                  "Both mapped distances exceed the demo thresholds at the new point.")
        return SearchResult("found", f"Move {shift:.2f} m to the nearest qualifying grid point. {reason}",
                            len(offsets), result, shift)
    return SearchResult("no_candidate",
                        f"No qualifying improvement on the {step:g} m grid within {radius:g} m.",
                        len(offsets))
