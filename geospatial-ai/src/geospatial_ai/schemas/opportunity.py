"""A survey priority is a reference to measured gaps in a single discovery run."""

from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from ._base import Contract, Text
from .cross_layer import CrossLayerSettings
from .discovery import SelectedArea
from .insight import InsightSchema
from .sensitivity import Objective

Destination = Literal["evaluate_proposal", "spatial_optimization"]
Requirement = Literal["planting_constraints", "proposed_location", "candidate_sites", "budget"]


class SurveyPlan(Contract):
    objective: Objective
    evidence_ids: tuple[UUID, ...] = Field(min_length=1)
    reason: Text
    field_checks: tuple[Text, ...] = Field(min_length=1)
    required_inputs: dict[Destination, tuple[Requirement, ...]]


class SurveyContext(Contract):
    """Server-side context for one selected priority, including the exact evidence parts."""

    schema_version: Literal["1.0"] = "1.0"
    project: Text
    snapshot: AwareDatetime
    area: SelectedArea
    settings: CrossLayerSettings
    objective: Objective
    finding: InsightSchema

    @model_validator(mode="after")
    def check_priority(self) -> Self:
        if self.finding.criterion != self.objective or self.finding.rank != 1:
            raise ValueError("A survey draft requires a leader for the selected objective.")
        return self
