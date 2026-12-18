"""Bind English follow-ups to a small set of read-only pole operations."""

import re
from typing import Literal

from geospatial_ai.agents.classifier import model_choice
from geospatial_ai.schemas._base import Contract

Tool = Literal["explain", "find_nearby", "clarify"]
Focus = Literal["overview", "utility_2d", "building_2d", "clearance_3d", "site"]


class Decision(Contract):
    tool: Tool
    focus: Focus = "overview"


def _model_choice(text: str) -> Decision | None:
    prompt = (
        "Classify a follow-up about a selected utility pole. Return only a JSON object. "
        "Use tool explain for reasons, find_nearby for a request to relocate nearby, "
        "or clarify for unclear or unsupported objectives. Set focus to overview, "
        "site, utility_2d, building_2d or clearance_3d. Never supply facts or values."
    )
    return model_choice(text, prompt, Decision)


def followup(question: str) -> Decision | None:
    text = " ".join(question.casefold().split()).strip(".?! ")
    if text.startswith("please "):
        text = text[7:]
    if text in {"why is 3d clearance unknown", "why is the 3d check unknown"}:
        return Decision(tool="explain", focus="clearance_3d")
    if re.fullmatch(r"(?:why|explain)(?: this| here| this (?:point|location|site|result|spot))?", text):
        return Decision(tool="explain")
    if re.fullmatch(r"(?:(?:can|could) you )?(?:find|suggest|show|recommend)(?: me)? "
                    r"(?:a |an )?(?:better|alternative|another) (?:location|point|site|spot) nearby", text):
        return Decision(tool="find_nearby")
    if text in {"better", "better where", "find a better spot", "what about this", "what else"}:
        return Decision(tool="clarify")
    if not re.match(r"^(?:why|explain|what|how|can|could|suggest|find|show|recommend)\b", text):
        return None
    if not re.search(r"\b(?:this|here|nearby|clearance|conflict|threshold|distance|closer|move)\b", text):
        return None
    # Requests with custom constraints, other entities or locations stay outside this workflow.
    if re.search(r"[^a-z -]|\b(?:tree|trees|install|place|budget|cost|cheaper|parking|charger|"
                 r"other city|not|avoid|instead|ignore|except|without|outside)\b", text):
        return None
    topics = {
        "utility_2d": r"\b(?:utilities|utility line|cable|pipe|underground)\b",
        "building_2d": r"\b(?:buildings?|footprint)\b",
        "clearance_3d": r"\b(?:depth|vertical|datum)\b",
        "site": r"\b(?:boundary|perimeter)\b",
    }
    focus = [name for name, pattern in topics.items() if re.search(pattern, text)]
    if len(focus) > 1 or re.search(r"\bor\b", text):
        return Decision(tool="clarify")
    if re.match(r"^(why|explain|what|how)\b", text) and focus:
        return Decision(tool="explain", focus=focus[0])
    if re.fullmatch(r"why (?:did this (?:fail|pass)|is this (?:point |location )?(?:flagged|unsuitable))", text):
        return Decision(tool="explain")
    if not re.search(r"\b(?:pole|clearance|relocate|move|threshold|conflict|distance|flagged|spot)\b", text):
        return None
    return _model_choice(text) or Decision(tool="clarify")
