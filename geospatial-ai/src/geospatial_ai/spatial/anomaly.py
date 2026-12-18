"""Detect footprint parts extending across the official site boundary."""

from dataclasses import dataclass

from geopandas import GeoSeries
from shapely import MultiPolygon, Polygon, get_parts, union_all

from .discovery import measurable_parts, polygon_parts, validate_polygon_layer, validate_surface


@dataclass(frozen=True)
class BoundaryCrossing:
    building_id: str
    rank: int
    crossing_parts_m2: float
    outside: Polygon | MultiPolygon


def boundary_crossings(
    site: Polygon | MultiPolygon, selection: Polygon | MultiPolygon, buildings: GeoSeries,
) -> tuple[int, tuple[BoundaryCrossing, ...]]:
    """Filter by positive area in the selection, but measure against the original site."""
    validate_surface(site)
    validate_surface(selection)
    validate_polygon_layer(buildings)
    if any(not isinstance(key, str) or not key.strip() for key in buildings.index):
        raise ValueError("Expected non-empty building IDs.")
    scope = site if selection is site else site.intersection(selection)
    checked = 0
    measurements = []
    for key, footprint in buildings[buildings.intersects(scope)].items():
        # Separate wings on opposite sides do not constitute a crossing.
        candidates = [part for part in get_parts(footprint)
                      if any(measurable_parts(part.intersection(scope)))]
        if not candidates:
            continue
        checked += 1
        outside = []
        total = 0.0
        for part in candidates:
            if site.covers(part):
                continue
            difference = part.difference(site)
            if difference.area > 0:
                outside.extend(polygon_parts(difference))
                total += part.area
        if outside:
            measurements.append((key, total, union_all(outside)))

    measurements.sort(key=lambda row: (-row[2].area, row[0]))
    findings = []
    for position, (key, total, geometry) in enumerate(measurements, 1):
        rank = position
        if findings and geometry.area == findings[-1].outside.area:
            rank = findings[-1].rank
        findings.append(BoundaryCrossing(key, rank, total, geometry))
    return checked, tuple(findings)
