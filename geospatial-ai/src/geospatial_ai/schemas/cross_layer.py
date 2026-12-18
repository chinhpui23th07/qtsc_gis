"""Compare total road gaps with the portions near mapped walking routes."""

from typing import Literal

from pydantic import Field

from ._base import Contract, Text
from .canonical import LineString
from .discovery import DiscoveryResult
from .gap import GapSettings, RoadGap


class CrossLayerSettings(GapSettings):
    """Inherited radius_m is the tree radius. The corridor extends on both sides."""

    corridor_radius_m: float = Field(strict=True, gt=0)


class CorridorOverlap(Contract):
    length_m: float = Field(ge=0)
    parts: tuple[LineString, ...]
    route_ids: tuple[Text, ...]


class ComparedGap(Contract):
    gap: RoadGap
    gap_rank: int | None = Field(ge=1)
    corridor: CorridorOverlap | None
    corridor_rank: int | None = Field(ge=1)


class CorridorCoverage(Contract):
    routes_total: int = Field(gt=0)
    routes_in_area: int = Field(ge=0)
    corridors_reaching_area: int = Field(ge=0)
    total_gap_m: float = Field(ge=0)
    gap_in_corridors_m: float = Field(ge=0)
    gap_in_corridors_percent: float | None = Field(ge=0, le=100)


class CrossLayerResult(Contract):
    schema_version: Literal["1.0"] = "1.0"
    discovery: DiscoveryResult
    settings: CrossLayerSettings
    status: Literal["blocked", "no_targets", "partial", "evaluated"]
    segments: tuple[ComparedGap, ...] = ()
    coverage: CorridorCoverage | None = None
    explanation: Text
    limitation: Text | None = None
