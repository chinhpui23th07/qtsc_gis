"""Structured intent before planning or GIS execution."""

import re
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from ._base import Contract, Text

Task = Literal["discover_insights", "evaluate_proposal", "spatial_optimization"]
IntentField = Literal[
    "task", "action", "entity", "quantity", "scope", "time_window",
    "goal", "metric", "constraints", "priorities",
]


class Count(Contract):
    """Preserve the original number phrase alongside the normalized object count."""

    value: Annotated[int, Field(strict=True, gt=0)]
    quote: Text

    @model_validator(mode="after")
    def check_digits(self) -> Self:
        if any(char.isdecimal() for char in self.quote) and (
            not self.quote.isdecimal() or int(self.quote) != self.value
        ):
            raise ValueError("Count does not match its numeric quote")
        return self


class StatedIntent(Contract):
    """Only excerpts from the request. Keep units and comparative wording intact."""

    action: Text | None = None
    entity: Text | None = None
    quantity: Count | None = None
    scope: Text | None = None
    time_window: Text | None = None
    goal: Text | None = None
    metric: Text | None = None
    constraints: list[Text] = Field(default_factory=list)
    priorities: list[Text] = Field(default_factory=list)


class Clarification(Contract):
    """An unresolved field. A proposed interpretation is never a confirmed value."""

    field: IntentField
    reason: Literal["missing", "ambiguous", "conflict"]
    assumption: Text | None = None


class GeoIntentSchema(Contract):
    """Task is a classification. Null needs clarification, never a default task."""

    schema_version: Literal["1.0"] = "1.0"
    utterance: Text
    task: Task | None
    stated: StatedIntent
    clarifications: list[Clarification] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_sources(self) -> Self:
        for name in StatedIntent.model_fields:
            value = getattr(self.stated, name)
            if value is None:
                continue
            if isinstance(value, Count):
                value = value.quote
            quotes = value if isinstance(value, list) else [value]
            for quote in quotes:
                # Match whole words and numbers, so "5" cannot be cited from "50".
                left = r"(?<!\w)" if quote[0].isalnum() else ""
                right = r"(?!\w)" if quote[-1].isalnum() else ""
                if not re.search(left + re.escape(quote) + right, self.utterance):
                    raise ValueError(f"Stated {name} must come from the utterance")
        return self

    @model_validator(mode="after")
    def check_clarifications(self) -> Self:
        fields = {item.field for item in self.clarifications}
        if len(fields) != len(self.clarifications):
            raise ValueError("Use one clarification per field")
        if (self.task is None) != ("task" in fields):
            raise ValueError("An unresolved task must be null and flagged for clarification")
        for item in self.clarifications:
            if item.field == "task":
                continue
            stated = getattr(self.stated, item.field)
            if item.reason == "missing" and stated:
                raise ValueError(f"Stated {item.field} cannot also be missing")
        return self
