"""Public, server-validated routing decision. No provider-controlled execution."""

from typing import Literal, Self

from pydantic import Field, StrictBool, model_validator

from ._base import Contract, Text
from .energy import LevelFilter
from .geo_intent import Task

Tool = Literal["scan_gaps", "scan_routes", "parking", "boundary", "explain_rank",
               "pole", "nearby", "explain_pole", "trees"]
Category = Literal["general", "gis", "out_of_scope"]
Status = Literal["answerable", "ready_for_tool", "needs_input", "ambiguous",
                 "data_gap", "access_denied", "unsupported"]


class Turn(Contract):
    question: Text = Field(max_length=500)
    message: Text = Field(max_length=800)


class ChatRequest(Contract):
    request_id: Text = Field(max_length=100)
    question: Text = Field(max_length=500)
    history: list[Turn] = Field(default_factory=list, max_length=3)
    # These hints only control the UI. They grant no access to features or scans.
    has_point: StrictBool = False
    has_finding: StrictBool = False


class EnergyView(Contract):
    metric: Literal["energy", "co2"]
    level: LevelFilter = "all"
    building_id: str | None = Field(default=None, pattern=r"^B[0-9]{3}$")
    top: int | None = Field(default=None, strict=True, ge=1, le=100)

    @model_validator(mode="after")
    def check_selection(self) -> Self:
        if self.building_id and (self.top or self.level != "all"):
            raise ValueError("Select one building or a ranked list.")
        return self


class ChatReply(Contract):
    request_id: Text
    model: Text = Field(max_length=150)
    message: Text = Field(max_length=800)
    category: Category
    task: Task | None = None
    status: Status
    action: Tool | Literal["none", "energy"] = "none"
    energy_view: EnergyView | None = None
    tree_count: int | None = Field(default=None, gt=0, le=9999)

    @model_validator(mode="after")
    def check_route(self) -> Self:
        if (self.action == "energy") != (self.energy_view is not None):
            raise ValueError("Energy actions require a validated view.")
        if self.energy_view and (self.task != "discover_insights" or self.status != "ready_for_tool"):
            raise ValueError("Energy views belong to Discover Insights.")
        if self.category != "gis":
            expected = "answerable" if self.category == "general" else "unsupported"
            if self.task or self.status != expected:
                raise ValueError("Only GIS requests have a map task.")
        elif self.status == "answerable":
            raise ValueError("A suggestion is not an analysis result.")
        if self.action != "none":
            if not self.task or self.status not in ("ready_for_tool", "needs_input"):
                raise ValueError("Blocked requests cannot offer map actions.")
        elif self.status == "ready_for_tool":
            raise ValueError("A tool is required.")
        if self.tree_count is not None and self.action != "trees":
            raise ValueError("A tree count belongs to the planting form.")
        return self
