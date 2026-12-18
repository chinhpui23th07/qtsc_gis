"""Illustrative sidewalk and survey polygons along the authorized road network."""

from math import isfinite

import geopandas as gpd
import shapely
from shapely import MultiPolygon

from .discovery import polygon_parts, validate_polygon_layer, validate_surface

# Discard numerical fragments below one square millimetre after overlay operations.
MIN_PART_M2 = 1e-6


def _divide(roads: gpd.GeoSeries, outer, mask, site) -> gpd.GeoDataFrame:
    # At junctions the first stable road ID owns the shared area.
    bands = shapely.difference(shapely.intersection(outer, site), mask)
    index = shapely.STRtree(bands)
    records = []
    for i, band in enumerate(bands):
        if band.area <= 0:
            continue
        nearby = index.query(band, predicate="intersects")
        earlier = nearby[nearby < i]
        if len(earlier):
            band = band.difference(shapely.union_all(bands[earlier]))
        pieces = [part for part in polygon_parts(band) if part.area >= MIN_PART_M2]
        if pieces:
            geom = MultiPolygon(pieces)
            records.append(dict(segment_id=roads.index[i], geometry=geom))
    if not records:
        raise ValueError("No positive area remains for this demo band.")
    result = gpd.GeoDataFrame(records, crs=roads.crs)
    validate_polygon_layer(result.geometry)
    return result


def roadside_bands(site, roads: gpd.GeoSeries, widths_m: dict[str, float],
                   buildings: gpd.GeoSeries, parking: gpd.GeoSeries, *,
                   walk_m: float, survey_m: float) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Create disjoint bands on both sides. Survey area does not establish feasibility."""
    validate_surface(site)
    for polygons in buildings, parking:
        validate_polygon_layer(polygons)
    if (roads.empty or not roads.index.is_unique or roads.index.hasnans
            or roads.crs is None or roads.crs.to_epsg() != 32648
            or not roads.geom_type.eq("LineString").all() or not roads.is_valid.all()
            or roads.is_empty.any() or roads.has_z.any() or shapely.has_m(roads.array).any()
            or set(roads.index) != set(widths_m)
            or not all(isfinite(w) and w > 0 for w in (walk_m, survey_m, *widths_m.values()))):
        raise ValueError("Expected valid metric roads with one positive width per segment.")
    roads = roads.sort_index()
    half = roads.index.map(widths_m).to_numpy(dtype=float) / 2
    lanes = shapely.buffer(roads.array, half)
    walks = shapely.buffer(roads.array, half + walk_m, cap_style="flat")
    edges = shapely.buffer(roads.array, half + walk_m + survey_m, cap_style="flat")
    occupied = shapely.union_all([*lanes, *buildings, *parking])
    sidewalks = _divide(roads, walks, occupied, site)
    excluded = shapely.union_all([occupied, *walks])
    survey = _divide(roads, edges, excluded, site)
    return sidewalks, survey


def crowns(points: gpd.GeoSeries, radius_m: float, height_m: float) -> gpd.GeoDataFrame:
    """Approximate crowns as circular horizontal disks at one effective shade height."""
    if (points.empty or not points.index.is_unique or points.index.hasnans
            or points.crs is None or points.crs.to_epsg() != 32648
            or not points.geom_type.eq("Point").all() or not points.is_valid.all()
            or points.is_empty.any() or points.has_z.any() or shapely.has_m(points.array).any()
            or not all(isfinite(w) and w > 0 for w in (radius_m, height_m))):
        raise ValueError("Expected valid tree points and positive crown dimensions.")
    points = points.sort_index()
    return gpd.GeoDataFrame({
        "tree_id": points.index, "center_x": points.x.to_numpy(), "center_y": points.y.to_numpy(),
        "height": height_m, "radius": radius_m,
        "geometry": shapely.buffer(points.array, radius_m, quad_segs=32),
    }, crs=points.crs)
