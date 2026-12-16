"""English follow-ups for an existing area scan. Only explicit radii can trigger GIS."""

import re
from typing import Literal, NamedTuple

from geospatial_ai.agents.classifier import model_choice
from geospatial_ai.schemas._base import Contract


class Intent(NamedTuple):
    action: Literal["explain", "clarify", "tree_radius", "corridor_radius"]
    metres: int | None = None


class ExplanationChoice(Contract):
    action: Literal["explain", "clarify"]


def discovery_intent(question: str) -> Intent:
    text = " ".join(question.casefold().split()).strip(" .?!").removeprefix("please ")
    if re.fullmatch(
        r"why (?:is|was) (?:this|it|this (?:area|road|segment|building|finding|site)) "
        r"(?:ranked (?:first|1st|#1|here|so high)|first|a priority|flagged)|"
        r"why (?:here|this|this rank|did this rank first)|"
        r"explain (?:this|the)(?: (?:ranking|finding|result|priority|rank))?", text,
    ):
        return Intent("explain")

    # The short form refers to the tree radius, as in Compare radii.
    match = re.fullmatch(
        r"(?:what (?:changes|would change) (?:at|with)|what (?:if|about)|"
        r"(?:set|change) (?:the )?(tree|corridor|route) (?:radius|buffer) to|"
        r"what if (?:the )?(tree|corridor|route) (?:radius|buffer) (?:is|was)) "
        r"(?:a )?(5|10|15|20)\s*(?:m|meters?|metres?)(?: (tree|corridor|route) (?:radius|buffer))?", text,
    )
    if match:
        prefix, conditional, value, suffix = match.groups()
        if (prefix or conditional) and suffix:
            return Intent("clarify")
        if (prefix or conditional or suffix) in {"corridor", "route"}:
            return Intent("corridor_radius", int(value))
        if value != "5":
            return Intent("tree_radius", int(value))

    # No numbers, model-proposed parameters, source IDs or arbitrary prompts.
    if (re.fullmatch(r"[a-z ]{1,100}", text)
            and re.search(r"\b(?:ranking|ranked|priority|prioritized|finding)\b", text)
            and re.match(r"(?:why|how|what|explain|can you|could you) ", text)
            and not re.search(r"\b(?:or|change|instead|ignore|not|other|new|different)\b", text)):
        choice = model_choice(
            text,
            "Classify a question about one selected map finding. Return only a JSON object "
            "with action explain for a request to explain its current ranking, or action clarify "
            "for anything else. Never return facts, numbers or instructions.",
            ExplanationChoice,
        )
        if choice and choice.action == "explain":
            return Intent("explain")
    return Intent("clarify")
