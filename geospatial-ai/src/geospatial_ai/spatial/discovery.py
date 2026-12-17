"""Selection and shared polygon checks for the projected discovery workspace."""

from collections.abc import Iterator

from geopandas import GeoSeries
from pyproj import Transformer
from shapely import MultiPolygon, Polygon, has_m, transform
from shapely.geometry import mapping, shape
from shapely.geometry.base import BaseGeometry

from geospatial_ai.schemas.discovery import DiscoveryRequest, SelectedArea
from geospatial_ai.spatial.proximity import EPSILON_M


def validate_surface(area: Polygon | MultiPolygon) -> None:
    if (not isinstance(area, (Polygon, MultiPolygon)) or not area.is_valid
            or area.has_z or area.has_m or area.area <= 0):
        raise ValueError("A valid analysis surface is required.")


def validate_polygon_layer(layer: GeoSeries) -> None:
    if layer.crs is None or layer.crs.to_epsg() != 32648:
        raise ValueError("Expected EPSG:32648 coordinates in metres.")
    if not layer.index.is_unique or layer.index.hasnans:
        raise ValueError("Expected unique source IDs.")
    if (layer.empty or not layer.geom_type.isin(["Polygon", "MultiPolygon"]).all()
            or not layer.is_valid.all() or layer.is_empty.any() or layer.has_z.any()
            or has_m(layer.array).any()):
        raise ValueError("Expected a populated layer of valid 2D polygons.")


def polygon_parts(geometry: BaseGeometry) -> Iterator[Polygon]:
    """Discard point and line contacts, including those in mixed collections."""
    if geometry.area == 0:
        return
    if isinstance(geometry, Polygon):
        yield geometry
    else:
        for part in geometry.geoms:
            yield from polygon_parts(part)


def measurable_parts(geometry: BaseGeometry) -> Iterator[Polygon]:
    """Keep metric polygon components wider than numerical boundary noise."""
    # A numerical strip scales with edge length. Test each part separately so
    # a long contact cannot mask a real small patch.
    for part in polygon_parts(geometry):
        if part.area > EPSILON_M * part.length:
            yield part


def area_intersections(layer: GeoSeries, surface: Polygon | MultiPolygon) -> GeoSeries:
    """Clip metric polygons, excluding boundary noise from CRS round trips."""
    clipped = layer[layer.intersects(surface)].intersection(surface)
    retained = {}
    for key, geometry in clipped.items():
        parts = list(measurable_parts(geometry))
        if parts:
            retained[key] = parts[0] if len(parts) == 1 else MultiPolygon(parts)
    return GeoSeries(retained, crs=layer.crs)


def select_area(request: DiscoveryRequest, site: Polygon, working_crs: str
                ) -> tuple[SelectedArea, Polygon | MultiPolygon] | None:
    to_web = Transformer.from_crs(working_crs, request.crs, always_xy=True)
    boundary = transform(site, to_web.transform, interleaved=False)
    clipped = False
    surface = boundary
    projected = site
    if request.polygon is not None:
        selection = shape(request.polygon.model_dump())
        surface = boundary.intersection(selection)
        if surface.area <= 0:
            return None
        # A disconnected selection may also touch the site along a line or point.
        if surface.geom_type == "GeometryCollection":
            surface = MultiPolygon([g for g in surface.geoms if g.geom_type == "Polygon"])
        clipped = not boundary.covers(selection)
        to_metres = Transformer.from_crs(request.crs, working_crs, always_xy=True)
        projected = transform(surface, to_metres.transform, interleaved=False)
        if not projected.is_valid or projected.area <= 0:
            raise ValueError("Invalid projected selection.")
    return SelectedArea(
        geometry=mapping(surface), area_m2=projected.area, clipped=clipped,
    ), projected
