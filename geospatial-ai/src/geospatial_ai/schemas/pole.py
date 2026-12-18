"""Internal projected-coordinate contracts for the point evaluation demo."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator
from pyproj import CRS
from pyproj.exceptions import CRSError

from ._base import Contract, Text
from .canonical import CanonicalDataSchema, LineString, Number, Point, Polygon

Status = Literal["pass", "review", "fail", "unknown"]
Radius = Annotated[Number, Field(gt=0)]


class PolePoint(Contract):
    crs: Text
    coordinates: tuple[Number, Number]

    @model_validator(mode="after")
    def require_metres(self) -> Self:
        try:
            crs = CRS.from_user_input(self.crs)
        except CRSError as exc:
            raise ValueError("Unrecognized proposal CRS.") from exc
        if not crs.is_projected or len(crs.axis_info) != 2 or any(
            axis.unit_name != "metre" for axis in crs.axis_info
        ):
            raise ValueError("Use a 2D projected CRS with metre axes.")
        return self


class PoleRules(Contract, frozen=True):
    rule_set_id: Text
    version: Text
    source: Text
    purpose: Literal["demo_only"]
    utility_radius_m: Radius
    building_radius_m: Radius


class ProximityEvidence(Contract):
    feature: CanonicalDataSchema
    distance_m: Annotated[Number, Field(ge=0)]
    measurement: Point | LineString
    relation: Literal["inside", "touching", "outside"]


class PoleCheck(Contract):
    status: Status
    reason: Text
    threshold_m: Radius | None = None
    buffer: Polygon | None = None
    evidence: tuple[ProximityEvidence, ...] = ()

    @property
    def nearest_m(self) -> float | None:
        return self.evidence[0].distance_m if self.evidence else None


class PoleAssessment(Contract):
    schema_version: Literal["1.0"] = "1.0"
    run_id: UUID
    snapshot: AwareDatetime
    point: PolePoint
    rules: PoleRules
    boundary: CanonicalDataSchema | None
    site: PoleCheck
    utility_2d: PoleCheck
    building_2d: PoleCheck
    clearance_3d: PoleCheck
