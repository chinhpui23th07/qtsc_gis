"""Measure positive-area overlaps in the projected discovery workspace."""

from geopandas import GeoSeries
from shapely import MultiPolygon, Polygon, union_all
from shapely.geometry import mapping

from geospatial_ai.schemas.conflict import ParkingOverlap

from .discovery import polygon_parts, validate_polygon_layer, validate_surface


def parking_overlaps(area: Polygon | MultiPolygon, parking: GeoSeries, buildings: GeoSeries
                     ) -> tuple[int, tuple[ParkingOverlap, ...]]:
    """Inputs use the same metric CRS, keyed by stable source IDs."""
    validate_surface(area)
    for layer in (parking, buildings):
        validate_polygon_layer(layer)

    footprints = buildings[buildings.intersects(area)].intersection(area)
    footprints = footprints[footprints.area > 0]
    checked = 0
    measurements = []
    for parking_id, lot in parking[parking.intersects(area)].intersection(area).items():
        if lot.area <= 0:
            continue
        checked += 1
        pieces = footprints[footprints.intersects(lot)].intersection(lot)
        pieces = pieces[pieces.area > 0]
        if pieces.empty:
            continue
        # Union after clipping is equivalent to intersecting with the union.
        # Preserve every contributing ID, including coincident footprints.
        overlap = union_all([part for geom in pieces for part in polygon_parts(geom)])
        measurements.append((parking_id, lot.area, tuple(sorted(pieces.index)), overlap))

    measurements.sort(key=lambda row: (-row[3].area, row[0]))
    findings = []
    for position, (parking_id, denominator, building_ids, overlap) in enumerate(measurements, 1):
        rank = position
        if findings and overlap.area == findings[-1].overlap_m2:
            rank = findings[-1].rank
        findings.append(ParkingOverlap(
            rank=rank, parking_id=parking_id, building_ids=building_ids,
            parking_in_area_m2=denominator, overlap_m2=overlap.area,
            overlap_percent=min(100.0, 100.0 * overlap.area / denominator),
            crs="EPSG:32648", overlap_geometry=mapping(overlap),
        ))
    return checked, tuple(findings)
