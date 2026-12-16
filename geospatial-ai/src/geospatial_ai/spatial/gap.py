"""Measure gaps in mapped tree proximity along individual road centrelines."""

from math import fsum

from geopandas import GeoSeries
from shapely import (
    LineString, MultiPolygon, Polygon, buffer, get_parts, has_m, line_merge, union_all,
)
from shapely.geometry.base import BaseGeometry
from shapely.geometry import mapping

from geospatial_ai.schemas.gap import GapSettings, RoadGap


def check_metric_layer(layer: GeoSeries, kind: str) -> None:
    if layer.crs is None or layer.crs.to_epsg() != 32648:
        raise ValueError("Expected EPSG:32648 coordinates in metres.")
    if (not layer.index.is_unique
            or any(not isinstance(key, str) or not key.strip() for key in layer.index)):
        raise ValueError("Expected unique, nonempty source IDs.")
    if (layer.empty or not layer.geom_type.eq(kind).all() or layer.is_empty.any()
            or not layer.is_valid.all() or layer.has_z.any() or has_m(layer.array).any()):
        raise ValueError(f"Expected a populated layer of valid 2D {kind} features.")


def _continuous_parts(road: LineString, gap: BaseGeometry) -> list[LineString]:
    """Follow the original centreline through crossings and repeated vertices."""
    pieces = get_parts(line_merge(gap))
    if road.is_simple:
        return list(pieces)

    # Overlay nodes a self-crossing line at junctions and dissolves retraced edges.
    # Locate each surviving edge along the source using two interior points:
    # an endpoint alone can refer to several visits to the same junction.
    edges = []
    for piece in pieces:
        coords = list(piece.coords)
        for a, b in zip(coords, coords[1:]):
            edge = LineString([a, b])
            first = road.project(edge.interpolate(0.25, normalized=True))
            last = road.project(edge.interpolate(0.75, normalized=True))
            if first > last:
                a, b = b, a
            middle = (first + last) / 2
            edges.append((middle - edge.length / 2, middle + edge.length / 2, a, b))

    paths = []
    previous = None
    for start, end, a, b in sorted(edges):
        if (previous is not None and abs(start - previous) <= 1e-7
                and paths[-1][-1] == a):
            paths[-1].append(b)
        else:
            paths.append([a, b])
        previous = end
    if (road.is_closed and len(paths) > 1
            and paths[-1][-1] == paths[0][0] == road.coords[0]):
        paths[0] = paths.pop()[:-1] + paths[0]
    return [LineString(path) for path in paths]


def road_gaps(
    area: Polygon | MultiPolygon, roads: GeoSeries, trees: GeoSeries, settings: GapSettings,
) -> tuple[RoadGap, ...]:
    """Use the clipped centreline as denominator, retaining nearby off-site points."""
    if (not isinstance(area, (Polygon, MultiPolygon)) or area.has_z or area.has_m
            or not area.is_valid or area.area <= 0):
        raise ValueError("A valid 2D analysis surface is required.")
    check_metric_layer(roads, "LineString")
    check_metric_layer(trees, "Point")

    clipped = roads[roads.intersects(area)].intersection(area)
    clipped = clipped[clipped.length > 0]
    if clipped.empty:
        return ()

    # Query by distance to each clipped line, never by point containment in the area.
    # Reuse buffers within this call but never across radii or access contexts.
    index = trees.sindex
    buffers = {}
    segments = []
    for seg_id, line in clipped.items():
        nearby = index.query(line, predicate="dwithin", distance=settings.radius_m)
        for i in nearby:
            if i not in buffers:
                buffers[i] = buffer(trees.iloc[i], settings.radius_m, quad_segs=settings.quad_segs)
        gap = line
        if len(nearby):
            gap = line.difference(union_all([buffers[i] for i in nearby]))

        # Rejoin pieces split at a single tangent point, but never across a real gap
        # in the selection or a positive length covered by a buffer.
        parts = _continuous_parts(roads.loc[seg_id], gap)
        parts.sort(key=lambda part: -part.length)
        total = fsum(part.length for part in parts)
        segments.append(RoadGap(
            seg_id=seg_id, length_in_area_m=line.length, gap_m=total,
            gap_percent=min(100.0, 100.0 * total / line.length),
            longest_gap_m=parts[0].length if parts else 0.0,
            crs="EPSG:32648", gap_parts=tuple(mapping(part) for part in parts),
        ))
    return tuple(sorted(segments, key=lambda segment: (-segment.gap_m, segment.seg_id)))
