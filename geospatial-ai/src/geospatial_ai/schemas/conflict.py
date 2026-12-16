"""Evidence from a 2D parking and building footprint scan."""

from typing import Literal

from pydantic import Field

from ._base import Contract, Text
from .canonical import MultiPolygon, Polygon
from .discovery import DiscoveryResult


class ParkingOverlap(Contract):
    rank: int = Field(ge=1)
    parking_id: Text
    building_ids: tuple[Text, ...] = Field(min_length=1)
    parking_in_area_m2: float = Field(gt=0)
    overlap_m2: float = Field(gt=0)
    overlap_percent: float = Field(gt=0, le=100)
    crs: Literal["EPSG:32648"]
    overlap_geometry: Polygon | MultiPolygon
    status: Literal["review"] = "review"
    reason: Text = "Verify the site layout and dataset dates. A 2D overlap alone is inconclusive."


class ConflictResult(Contract):
    schema_version: Literal["1.0"] = "1.0"
    discovery: DiscoveryResult
    status: Literal["blocked", "no_targets", "evaluated"]
    targets_checked: int | None = Field(ge=0)
    findings: tuple[ParkingOverlap, ...] = ()
