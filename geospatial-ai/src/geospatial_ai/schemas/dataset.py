"""Metadata contracts for local dataset discovery. No feature data is loaded."""

from typing import Literal, Self

from pydantic import AwareDatetime, Field, model_validator
from pyproj import CRS
from pyproj.exceptions import CRSError

from ._base import Contract, DataStatus, Text

GeometryKind = Literal["Point", "LineString", "Polygon", "MultiPolygon", "Table"]


class TimeWindow(Contract):
    """An instant or a half-open interval, with explicit UTC offsets."""

    start: AwareDatetime
    end: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_order(self) -> Self:
        if self.end is not None and self.end <= self.start:
            raise ValueError("An interval must end after its start.")
        return self

    def covers(self, requested: Self) -> bool:
        if self.end is None:
            return requested.end is None and self.start == requested.start
        return self.start <= requested.start < self.end and (
            requested.end is None or requested.end <= self.end
        )


class DatasetRequirementSchema(Contract):
    """One semantic input. Field keys are canonical names, values are units or null."""

    schema_version: Literal["1.0"] = "1.0"
    role: Text
    geometries: tuple[GeometryKind, ...] = Field(min_length=1)
    fields: dict[Text, Text | None]
    crs: Text | None
    area: Text
    when: TimeWindow
    required: bool = True
    allowed_statuses: tuple[DataStatus, ...] = (DataStatus.MEASURED,)
    source: Text | None = None
    dataset_version: Text | None = None

    @model_validator(mode="after")
    def check_requirements(self) -> Self:
        if "Table" in self.geometries:
            if self.geometries != ("Table",) or self.crs is not None:
                raise ValueError("Tables must be requested separately without a CRS.")
        elif self.crs is None:
            raise ValueError("A spatial requirement needs a CRS.")
        else:
            try:
                crs = CRS.from_user_input(self.crs)
            except CRSError as exc:
                raise ValueError("Unrecognized CRS.") from exc
            if not (crs.is_projected or crs.is_geographic):
                raise ValueError("Expected a projected or geographic CRS.")
        if not self.allowed_statuses or DataStatus.UNKNOWN in self.allowed_statuses:
            raise ValueError("Choose at least one known data status and exclude unknown.")
        return self


class DatasetMetadata(Contract):
    dataset_id: Text
    dataset_version: Text
    source: Text
    role: Text
    geometry: GeometryKind
    fields: dict[Text, Text | None]
    crs: Text | None
    areas: tuple[Text, ...]
    coverage: TimeWindow | None
    status: DataStatus
    quality: Literal["usable", "empty", "draft", "unknown"]


class CatalogSchema(Contract):
    schema_version: Literal["1.0"]
    datasets: tuple[DatasetMetadata, ...]

    @model_validator(mode="after")
    def check_versions(self) -> Self:
        keys = {(d.dataset_id, d.dataset_version) for d in self.datasets}
        if len(keys) != len(self.datasets):
            raise ValueError("Dataset IDs must be unique within each version.")
        return self


class DatasetMatch(Contract):
    requirement: DatasetRequirementSchema
    candidates: tuple[DatasetMetadata, ...]
    gaps: tuple[Text, ...]

    @property
    def blocked(self) -> bool:
        return self.requirement.required and not self.candidates
