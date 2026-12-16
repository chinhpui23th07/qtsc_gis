"""Intersect the B06.3 evidence with the union of walking route corridors."""

from dataclasses import dataclass
from math import fsum

from geopandas import GeoSeries
from shapely import (
    MultiLineString, MultiPolygon, Polygon, buffer, get_parts, line_merge, union_all,
)
from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry

from geospatial_ai.schemas.cross_layer import (
    CorridorCoverage, CorridorOverlap, CrossLayerSettings,
)
from geospatial_ai.schemas.gap import RoadGap
from geospatial_ai.spatial.gap import check_metric_layer


@dataclass(frozen=True)
class RouteCorridors:
    by_id: dict[str, BaseGeometry]
    combined: BaseGeometry
    routes_total: int
    routes_in_area: int


def prepare_corridors(
    area: Polygon | MultiPolygon, routes: GeoSeries, radius_m: float, quad_segs: int,
) -> RouteCorridors:
    """Build the fixed route footprint once per selection, including nearby routes."""
    check_metric_layer(routes, "LineString")
    corridors = {}
    for key, route in routes.items():
        polygon = buffer(route, radius_m, quad_segs=quad_segs)
        if polygon.intersects(area):
            corridors[key] = polygon
    return RouteCorridors(
        by_id=corridors, combined=union_all(list(corridors.values())),
        routes_total=len(routes), routes_in_area=int(routes.intersects(area).sum()),
    )


def measure_corridors(
    area: Polygon | MultiPolygon, gaps: tuple[RoadGap, ...], routes: GeoSeries,
    settings: CrossLayerSettings,
) -> tuple[dict[str, CorridorOverlap], CorridorCoverage]:
    prepared = prepare_corridors(area, routes, settings.corridor_radius_m, settings.quad_segs)
    return measure_prepared_corridors(gaps, prepared)


def measure_prepared_corridors(
    gaps: tuple[RoadGap, ...], prepared: RouteCorridors,
) -> tuple[dict[str, CorridorOverlap], CorridorCoverage]:
    """Intersect already clipped gaps with the same fixed footprint at every radius."""
    if len({gap.seg_id for gap in gaps}) != len(gaps):
        raise ValueError("Each road segment must occur only once.")
    corridors, combined = prepared.by_id, prepared.combined
    overlaps = {}
    for gap in gaps:
        parts = []
        ids = []
        if gap.gap_parts and not combined.is_empty:
            lines = MultiLineString([part.coordinates for part in gap.gap_parts])
            # Overlapping and duplicate corridors contribute length only once.
            parts = list(get_parts(line_merge(lines.intersection(combined))))
            if parts:
                ids = sorted(key for key, polygon in corridors.items()
                             if lines.intersection(polygon).length > 0)
        overlaps[gap.seg_id] = CorridorOverlap(
            length_m=fsum(part.length for part in parts),
            parts=tuple(mapping(part) for part in parts), route_ids=tuple(ids),
        )

    total = fsum(gap.gap_m for gap in gaps)
    near = fsum(overlap.length_m for overlap in overlaps.values())
    coverage = CorridorCoverage(
        routes_total=prepared.routes_total, routes_in_area=prepared.routes_in_area,
        corridors_reaching_area=len(corridors), total_gap_m=total, gap_in_corridors_m=near,
        gap_in_corridors_percent=min(100.0, 100.0 * near / total) if total else None,
    )
    return overlaps, coverage
