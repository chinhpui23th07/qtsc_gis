"""Area and data readiness contracts for local 2D discovery."""

from typing import Literal, Self

from pydantic import AwareDatetime, Field, model_validator
from shapely.geometry import shape

from ._base import Contract, Text
from .canonical import MultiPolygon, Polygon
from .dataset import DatasetMetadata

DEFAULT_DEPENDENCIES = {
    "spatial_conflict": ("parking", "buildings"),
    "spatial_gap": ("roads", "trees"),
    "cross_layer": ("roads", "trees", "pedestrian_routes"),
}
DEPENDENCIES = {**DEFAULT_DEPENDENCIES, "spatial_anomaly": ("buildings",)}


class DiscoveryRequest(Contract):
    schema_version: Literal["1.0"] = "1.0"
    scope: Literal["whole_site", "polygon"]
    crs: Literal["EPSG:4326"] = "EPSG:4326"
    polygon: Polygon | None = None

    @model_validator(mode="after")
    def check_selection(self) -> Self:
        if (self.scope == "polygon") != (self.polygon is not None):
            raise ValueError("Provide a polygon exactly when selecting a custom area.")
        if self.polygon is not None:
            for ring in self.polygon.coordinates:
                if ring[0] != ring[-1]:
                    raise ValueError("Close every polygon ring explicitly.")
                for point in ring:
                    if len(point) != 2 or not (-180 <= point[0] <= 180 and -90 <= point[1] <= 90):
                        raise ValueError("Expected 2D WGS84 longitude and latitude.")
            surface = shape(self.polygon.model_dump())
            if not surface.is_valid or surface.area <= 0:
                raise ValueError("Select a valid polygon with positive area.")
            if surface.bounds[2] - surface.bounds[0] >= 180:
                raise ValueError("Select a local area without crossing the antimeridian.")
        return self


class SelectedArea(Contract):
    crs: Literal["EPSG:4326"] = "EPSG:4326"
    geometry: Polygon | MultiPolygon
    area_m2: float = Field(gt=0)
    clipped: bool


class AvailableLayer(Contract):
    dataset: DatasetMetadata
    id_field: Text
    total_features: int = Field(gt=0)
    candidates_in_area: int = Field(ge=0)


class AnalysisReadiness(Contract):
    """Data prerequisites only. This does not register a runnable GIS tool."""

    analysis: Text
    blockers: tuple[Text, ...]
    available: bool

    @model_validator(mode="after")
    def check_readiness(self) -> Self:
        if self.available == bool(self.blockers):
            raise ValueError("Only analyses without blockers have the required data.")
        return self


class DiscoveryResult(Contract):
    schema_version: Literal["1.0"] = "1.0"
    project: Text
    snapshot: AwareDatetime
    working_crs: Text
    request: DiscoveryRequest
    area: SelectedArea | None
    area_blocker: Text | None
    layers: tuple[AvailableLayer, ...]
    analyses: tuple[AnalysisReadiness, ...]
