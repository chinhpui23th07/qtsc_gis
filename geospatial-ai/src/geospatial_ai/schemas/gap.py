"""Metrics for road centrelines outside mapped point buffers."""

from typing import Literal

from pydantic import Field

from ._base import Contract, Text
from .canonical import LineString
from .discovery import DiscoveryResult


class GapSettings(Contract):
    radius_m: float = Field(strict=True, gt=0)
    quad_segs: Literal[64] = 64


class RoadGap(Contract):
    """Every positive-length road in scope, including fully covered roads."""

    seg_id: Text
    length_in_area_m: float = Field(gt=0)
    gap_m: float = Field(ge=0)
    gap_percent: float = Field(ge=0, le=100)
    longest_gap_m: float = Field(ge=0)
    crs: Literal["EPSG:32648"]
    gap_parts: tuple[LineString, ...]


class GapResult(Contract):
    schema_version: Literal["1.0"] = "1.0"
    discovery: DiscoveryResult
    settings: GapSettings
    status: Literal["blocked", "no_targets", "evaluated"]
    segments: tuple[RoadGap, ...] = ()
    limitation: Text | None = None
