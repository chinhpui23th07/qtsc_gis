"""One discovery objective measured at three fixed tree radii."""

from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from ._base import Contract, Text
from .discovery import DiscoveryResult

Objective = Literal["total_gap", "corridor_gap"]
TREE_RADII_M = (10, 15, 20)


class SensitivitySettings(Contract):
    objective: Objective
    corridor_radius_m: float | None = Field(default=None, strict=True, gt=0)
    quad_segs: Literal[64] = 64

    @model_validator(mode="after")
    def check_corridor(self) -> Self:
        if (self.objective == "corridor_gap") != (self.corridor_radius_m is not None):
            raise ValueError("Only the corridor objective requires a fixed route radius.")
        return self


class RadiusScore(Contract):
    tree_radius_m: Literal[10, 15, 20]
    length_m: float = Field(ge=0)
    rank: int | None = Field(ge=1)

    @model_validator(mode="after")
    def check_rank(self) -> Self:
        if (self.length_m > 0) != (self.rank is not None):
            raise ValueError("Only positive lengths have a rank.")
        return self


class SensitivityRow(Contract):
    seg_id: Text
    insight_id: UUID | None
    scores: tuple[RadiusScore, RadiusScore, RadiusScore]

    @model_validator(mode="after")
    def check_series(self) -> Self:
        if tuple(score.tree_radius_m for score in self.scores) != TREE_RADII_M:
            raise ValueError("Expected the 10, 15 and 20 m scenarios in order.")
        if any(b.length_m > a.length_m + 1e-6 for a, b in zip(self.scores, self.scores[1:])):
            raise ValueError("A larger tree buffer cannot increase gap length in a fixed scope.")
        if (self.insight_id is not None) != any(s.rank is not None for s in self.scores):
            raise ValueError("Only segments with a positive finding have an insight ID.")
        return self


class RankComparison(Contract):
    before_m: int
    after_m: int
    leaders_before: tuple[Text, ...]
    leaders_after: tuple[Text, ...]
    changed_segment_ids: tuple[Text, ...]
    explanation: Text


class SensitivityResult(Contract):
    schema_version: Literal["1.0"] = "1.0"
    run_id: UUID
    discovery: DiscoveryResult
    settings: SensitivitySettings
    status: Literal["blocked", "no_targets", "evaluated"]
    rows: tuple[SensitivityRow, ...] = ()
    comparisons: tuple[RankComparison, ...] = ()
    limitation: Text

    @model_validator(mode="after")
    def check_comparisons(self) -> Self:
        if self.status != "evaluated":
            if self.rows or self.comparisons:
                raise ValueError("Unavailable analyses cannot report comparisons.")
            return self
        if not self.rows or len({r.seg_id for r in self.rows}) != len(self.rows):
            raise ValueError("Expected distinct road segments.")
        for index in range(len(TREE_RADII_M)):
            column = sorted((r.scores[index] for r in self.rows), key=lambda s: -s.length_m)
            previous = None
            expected_rank = None
            for position, score in enumerate(column, 1):
                if score.length_m != previous:
                    expected_rank = position if score.length_m > 0 else None
                    previous = score.length_m
                if score.rank != expected_rank:
                    raise ValueError("Ranks must follow length and preserve exact ties.")
        if len(self.comparisons) != 2:
            raise ValueError("Expected both successive comparisons.")
        for i, change in enumerate(self.comparisons):
            if (change.before_m, change.after_m) != TREE_RADII_M[i:i + 2]:
                raise ValueError("Compare consecutive tested radii.")
            for index, leaders in ((i, change.leaders_before), (i + 1, change.leaders_after)):
                expected = sorted(r.seg_id for r in self.rows if r.scores[index].rank == 1)
                if tuple(expected) != leaders:
                    raise ValueError("Leaders must include every first-place tie.")
            changed = sorted(r.seg_id for r in self.rows
                             if r.scores[i].rank != r.scores[i + 1].rank)
            if tuple(changed) != change.changed_segment_ids:
                raise ValueError("Rank changes must match the measurements.")
        return self
