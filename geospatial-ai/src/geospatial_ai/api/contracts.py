"""B03 wire contracts. All web coordinates are WGS84 longitude, latitude."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from geospatial_ai.schemas._base import Contract, Text
from geospatial_ai.schemas.canonical import Geometry, Number
from geospatial_ai.schemas.pole import Status


class MapPoint(Contract):
    type: Literal["Point"]
    coordinates: tuple[Annotated[Number, Field(ge=-180, le=180)],
                       Annotated[Number, Field(ge=-90, le=90)]]


class AnalyzeRequest(Contract):
    request_id: Annotated[Text, Field(max_length=100)] | None = None
    action: Literal["evaluate_utility_pole"] | None = None
    question: Annotated[Text, Field(max_length=500)] | None = None
    point: MapPoint | None = None

    @model_validator(mode="after")
    def one_mode(self) -> Self:
        if (self.action is None) == (self.question is None):
            raise ValueError("Supply either a question or an action.")
        return self


class FollowUp(Contract):
    request_id: str | None = None
    status: Literal["needs_input", "unsupported"]
    field: Literal["point", "action", "goal"] | None = None
    message: str


class Feature(Contract):
    type: Literal["Feature"] = "Feature"
    id: str
    geometry: Geometry
    properties: dict[str, str | float]


class FeatureCollection(Contract):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[Feature]


class Check(Contract):
    status: Status
    reason: str
    threshold_m: float | None
    nearest_m: float | None
    feature_ids: list[str]


class Analysis(Contract):
    schema_version: Literal["1.0"] = "1.0"
    status: Literal["evaluated"] = "evaluated"
    request_id: str | None
    run_id: UUID
    snapshot: AwareDatetime
    area: str
    measurement_crs: str
    rule_set_id: str
    rule_version: str
    notice: str
    checks: dict[str, Check]
    geojson: FeatureCollection


class Comparison(Contract):
    status: Literal["found", "blocked", "no_candidate"]
    message: str
    search_version: str
    radius_m: float
    step_m: float
    minimum_gain_m: float
    sampled: int
    shift_m: float | None
    candidate: Analysis | None


class DecisionAnalysis(Analysis):
    explanation: str
    comparison: Comparison | None
