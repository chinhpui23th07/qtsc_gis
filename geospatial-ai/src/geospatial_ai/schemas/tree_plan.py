"""Stateless questions and metadata checks for tree planting. No candidate geometry."""

from typing import Literal, Self

from pydantic import Field, model_validator

from ._base import Contract, DataStatus, Text
from .dataset import DatasetRequirementSchema
from .geo_intent import IntentField
from .goal import GoalDecomposition


class TreeAnswer(Contract):
    field: IntentField
    answer: Text = Field(max_length=300)


class TreeRequest(Contract):
    request_id: Text = Field(max_length=100)
    question: Text = Field(max_length=1000)
    answers: tuple[TreeAnswer, ...] = Field(default=(), max_length=10)


class ShadeInput(Contract):
    requirement: DatasetRequirementSchema
    status: Literal["matched", "unavailable", "ambiguous"]
    dataset_id: Text | None = None
    dataset_version: Text | None = None
    data_status: DataStatus | None = None

    @model_validator(mode="after")
    def check_reference(self) -> Self:
        refs = (self.dataset_id, self.dataset_version, self.data_status)
        if self.status == "matched":
            if not all(refs) or self.data_status not in self.requirement.allowed_statuses:
                raise ValueError("A match needs a permitted, versioned dataset.")
        elif any(refs):
            raise ValueError("Unresolved inputs cannot identify a dataset.")
        return self


class TreePlan(Contract):
    schema_version: Literal["1.0"] = "1.0"
    mode: Literal["plan_only"] = "plan_only"
    request_id: Text
    status: Literal["needs_input", "unsupported", "data_gap", "metadata_matched"]
    goal: GoalDecomposition
    timezone: Text
    field: IntentField | None = None
    message: Text
    shade_inputs: tuple[ShadeInput, ...] = ()

    @model_validator(mode="after")
    def check_stage(self) -> Self:
        intent = self.goal.intent
        if (self.status == "needs_input") != (self.field is not None):
            raise ValueError("Only a clarification can request an answer.")
        if self.field and (not intent.clarifications or intent.clarifications[0].field != self.field):
            raise ValueError("Ask the next unresolved question.")
        if self.status in ("data_gap", "metadata_matched"):
            if (intent.clarifications or intent.task != "spatial_optimization" or
                    not intent.stated.quantity or not intent.stated.scope or
                    not intent.stated.time_window or not self.shade_inputs):
                raise ValueError("Confirm the tree request before checking shade data.")
            roles = [entry.requirement.role for entry in self.shade_inputs]
            if self.goal.primary_metric not in ("shaded_area", "shaded_person_minutes"):
                raise ValueError("A confirmed shade measure is required.")
            expected = {"sidewalks", "existing_canopy", "proposed_canopy", "buildings", "solar_position"}
            if self.goal.primary_metric == "shaded_person_minutes":
                expected.add("pedestrian_occupancy")
            if len(set(roles)) != len(roles) or set(roles) != expected:
                raise ValueError("Inconsistent requirements for the shade measure.")
            complete = all(entry.status == "matched" for entry in self.shade_inputs)
            if complete != (self.status == "metadata_matched"):
                raise ValueError("Input status must reflect the catalog checks.")
        elif self.shade_inputs:
            raise ValueError("Unconfirmed requests have no dataset bindings.")
        return self
