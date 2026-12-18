"""Decision criteria proposed to the user before data or tool selection."""

from typing import Literal, Self

from pydantic import Field, model_validator

from ._base import Contract, Text
from .geo_intent import GeoIntentSchema


class MetricOption(Contract, frozen=True):
    key: Text
    label: Text
    definition: Text
    unit: Text
    direction: Literal["maximize", "minimize"]
    time_basis: Literal["instant", "interval", "static"]
    required_data: tuple[Text, ...] = Field(min_length=1)


class GoalDecomposition(Contract):
    """A selected priority does not imply that the required data is available."""

    schema_version: Literal["1.0"] = "1.0"
    intent: GeoIntentSchema
    options: tuple[MetricOption, ...]
    primary_metric: Text | None = None
    selected_quote: Text | None = None

    @model_validator(mode="after")
    def validate_choice(self) -> Self:
        keys = {option.key for option in self.options}
        if len(keys) != len(self.options):
            raise ValueError("Metric keys must be unique.")
        if (self.primary_metric is None) != (self.selected_quote is None):
            raise ValueError("A metric selection requires both an option and a source quote.")
        if self.primary_metric is not None:
            if self.primary_metric not in keys or self.selected_quote not in self.intent.utterance:
                raise ValueError("The selected metric must be offered and cited.")
            if any(c.field in ("metric", "priorities") for c in self.intent.clarifications):
                raise ValueError("Resolve pending metric and priority questions before selecting.")
        elif keys and not any(c.field in ("metric", "priorities") for c in self.intent.clarifications):
            raise ValueError("Ask the user before choosing a metric.")
        return self

    @property
    def selected(self) -> MetricOption | None:
        return next((m for m in self.options if m.key == self.primary_metric), None)
