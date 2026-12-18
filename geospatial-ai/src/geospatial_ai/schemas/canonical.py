"""Canonical v1 vector feature contract. Coordinates follow GIS x, y[, z] order."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator
from pyproj import CRS
from pyproj.exceptions import CRSError
from shapely.geometry import shape

from ._base import Contract, DataStatus, Text

Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]
Position = tuple[Number, Number] | tuple[Number, Number, Number]
Line = Annotated[list[Position], Field(min_length=2)]
Ring = Annotated[list[Position], Field(min_length=4)]
Surface = Annotated[list[Ring], Field(min_length=1)]


class Attribute(Contract):
    """Codes and counts may be numeric without representing physical measurements."""

    kind: Literal["measurement", "code", "count", "text", "boolean"]
    value: str | int | float | bool | None
    status: DataStatus = DataStatus.UNKNOWN
    unit: Text | None = None
    source_field: Text | None = None

    @model_validator(mode="after")
    def check_value(self) -> Self:
        if self.kind != "measurement" and self.unit is not None:
            raise ValueError("Only measurements carry a unit")
        if self.value is None:
            if self.status != DataStatus.UNKNOWN:
                raise ValueError("A missing value must have unknown status")
            return self

        valid_types = {
            "measurement": (int, float),
            "code": (str, int),
            "count": (int,),
            "text": (str,),
            "boolean": (bool,),
        }
        if type(self.value) not in valid_types[self.kind]:
            raise ValueError(f"Invalid value for {self.kind}")
        if self.kind == "count" and self.value < 0:
            raise ValueError("A count cannot be negative")
        if self.kind == "measurement" and self.unit is None and self.status != DataStatus.UNKNOWN:
            raise ValueError("A measurement without a unit must remain unknown")
        return self


class Point(Contract):
    type: Literal["Point"]
    coordinates: Position


class LineString(Contract):
    type: Literal["LineString"]
    coordinates: Line


class Polygon(Contract):
    type: Literal["Polygon"]
    coordinates: Surface


class MultiPolygon(Contract):
    type: Literal["MultiPolygon"]
    coordinates: Annotated[list[Surface], Field(min_length=1)]


Geometry = Annotated[Point | LineString | Polygon | MultiPolygon, Field(discriminator="type")]


class Provenance(Contract):
    source: Text
    dataset_id: Text
    dataset_version: Text
    layer: Text
    source_feature_id: Text
    mapping_version: Text | None = None
    transformations: list[Text] = Field(default_factory=list)


class CanonicalDataSchema(Contract):
    """One feature. Status describes geometry origin, independent of attribute status."""

    schema_version: Literal["1.0"] = "1.0"
    feature_id: Text
    entity_type: Text
    provenance: Provenance
    geometry: Geometry
    crs: Text
    vertical_datum: Text | None = None
    status: DataStatus = DataStatus.UNKNOWN
    quality_notes: list[Text] = Field(default_factory=list)
    attributes: dict[Text, Attribute] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_geometry(self) -> Self:
        try:
            crs = CRS.from_user_input(self.crs)
        except CRSError as exc:
            raise ValueError("Unrecognized CRS") from exc
        if not (crs.is_projected or crs.is_geographic):
            raise ValueError("Expected a projected or geographic CRS")

        geometry = self.geometry
        match geometry:
            case Point():
                parts = [[geometry.coordinates]]
            case LineString():
                parts = [geometry.coordinates]
            case Polygon():
                parts = geometry.coordinates
            case MultiPolygon():
                parts = [ring for polygon in geometry.coordinates for ring in polygon]

        if isinstance(geometry, (Polygon, MultiPolygon)):
            if any(ring[0] != ring[-1] for ring in parts):
                raise ValueError("Polygon rings must be explicitly closed")

        dimensions = {len(position) for part in parts for position in part}
        if len(dimensions) != 1:
            raise ValueError("Mixed coordinate dimensions")
        if 3 in dimensions and self.vertical_datum is None:
            raise ValueError("Declare vertical_datum for Z or use 'unknown'")
        if 2 in dimensions and self.vertical_datum is not None:
            raise ValueError("A 2D geometry has no vertical datum")
        if crs.to_epsg() == 4326:
            for part in parts:
                for x, y, *_ in part:
                    if not (-180 <= x <= 180 and -90 <= y <= 90):
                        raise ValueError("Expected WGS84 longitude, latitude in degrees")
        if not shape(geometry.model_dump()).is_valid:
            raise ValueError("Invalid geometry topology")
        return self
