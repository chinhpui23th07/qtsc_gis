"""Flat-ground shadows in EPSG:32648 for an instantaneous sidewalk-area comparison."""

from dataclasses import dataclass
from math import cos, isfinite, radians, sin, tan

import geopandas as gpd
import shapely
from pyproj import Proj, Transformer
from shapely import MultiPoint, MultiPolygon, Point, Polygon
from shapely.affinity import translate
from shapely.geometry.base import BaseGeometry

from .discovery import polygon_parts, validate_polygon_layer, validate_surface

Surface = Polygon | MultiPolygon


@dataclass(frozen=True)
class Sun:
    azimuth_deg: float
    elevation_deg: float
    convergence_deg: float = 0.0

    def __post_init__(self) -> None:
        if not (0 <= self.azimuth_deg < 360 and 0 < self.elevation_deg <= 90
                and isfinite(self.convergence_deg)):
            raise ValueError("Expected a valid daytime sun direction in degrees.")

    def offset(self, height_m: float) -> tuple[float, float]:
        if not isfinite(height_m) or height_m <= 0:
            raise ValueError("Expected a positive finite height in metres.")
        if self.elevation_deg == 90:
            return 0.0, 0.0
        length = height_m / tan(radians(self.elevation_deg))
        angle = radians(self.azimuth_deg - self.convergence_deg)
        # Clockwise from grid north. Shadows extend away from the sun.
        return -length * sin(angle), -length * cos(angle)


def grid_convergence(origin: Point) -> float:
    """Use the same site centroid as the solar table to convert true to grid azimuth."""
    lon, lat = Transformer.from_crs(32648, 4326, always_xy=True).transform(origin.x, origin.y)
    return Proj(32648).get_factors(lon, lat, errcheck=True).meridian_convergence


def building_shadow(footprint: Surface, height_m: float, sun: Sun) -> Surface:
    """Project a vertical prism, including courtyard walls and disjoint components."""
    validate_surface(footprint)
    dx, dy = sun.offset(height_m)
    if dx == dy == 0:
        return footprint
    roof = translate(footprint, dx, dy)
    faces = [footprint, roof]
    for part in polygon_parts(footprint):
        for ring in (part.exterior, *part.interiors):
            vertices = list(ring.coords)
            for a, b in zip(vertices, vertices[1:]):
                # Only each wall is convex. A hull of the whole building fills recesses.
                wall = MultiPoint([a, b, (a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy)]).convex_hull
                if wall.area > 0:
                    faces.append(wall)
    return shapely.union_all(faces)


def _surface(geometry: BaseGeometry) -> Surface:
    """Discard zero-area contacts, including lines mixed with polygons."""
    if isinstance(geometry, (Polygon, MultiPolygon)):
        return geometry
    return MultiPolygon(list(polygon_parts(geometry)))


@dataclass(frozen=True)
class ShadeChange:
    before: Surface
    proposed: Surface
    after: Surface
    added: Surface


@dataclass(frozen=True)
class ShadeScene:
    sun: Sun
    sidewalks: Surface
    buildings: dict[str, Surface]
    existing: dict[str, Surface]
    before: Surface

    def measure(self, proposed: dict[str, Surface]) -> ShadeChange:
        """Measure unique shadow on sidewalks, retaining the new area as map evidence."""
        for shadow in proposed.values():
            validate_surface(shadow)
        new = _surface(self.sidewalks.intersection(shapely.union_all(list(proposed.values()))))
        added = _surface(new.difference(self.before))
        after = _surface(self.before.union(new))
        return ShadeChange(self.before, new, after, added)


def prepare_shade(sidewalks: gpd.GeoSeries, buildings: gpd.GeoDataFrame,
                  existing: gpd.GeoDataFrame, sun: Sun) -> ShadeScene:
    """Prepare once per instant. Each input uses source IDs as its index."""
    for layer in sidewalks, buildings.geometry, existing.geometry:
        validate_polygon_layer(layer)
    walks = shapely.union_all(sidewalks.array)
    blocks = {row.Index: building_shadow(row.geometry, row.height, sun)
              for row in buildings.itertuples()}
    # A horizontal canopy disk is translated only. It has no opaque walls or stem.
    crowns = {row.Index: translate(row.geometry, *sun.offset(row.height))
              for row in existing.itertuples()}
    baseline = shapely.union_all([*blocks.values(), *crowns.values()])
    return ShadeScene(sun, walks, blocks, crowns, _surface(walks.intersection(baseline)))
