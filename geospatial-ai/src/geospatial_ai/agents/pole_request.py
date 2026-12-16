"""Interpret single-point questions without changing T23's general classification."""

import re
from typing import Literal

from .intent import EVALUATE, parse_intent


def pole_request(question: str, area: str) -> Literal["evaluate", "clarify", "unsupported"]:
    """Only bind a location supplied by the map for a single supported proposal."""
    text = " ".join(question.split())
    intent = parse_intent(text, places=(area,))
    stated = intent.stated
    if (intent.task not in (None, EVALUATE)
            or (stated.entity or "").casefold() not in {"utility pole", "power pole", "electricity pole"}
            or (stated.scope and stated.scope.casefold() != area.casefold())
            or (stated.quantity and stated.quantity.value != 1)
            or stated.time_window or stated.constraints or stated.priorities or stated.metric
            or any(c.field not in {"task", "scope"} for c in intent.clarifications)):
        return "unsupported"

    # Keep the demo narrow. Do not silently discard a second location or instruction.
    location = rf"(?:here|(?:at|on|in) (?:this (?:point|site|location|spot)|the selected point|{re.escape(area)}))"
    proposal = r"(?:(?:a|an|one|1|the) )?(?:new |proposed )?(?:utility|power|electricity) pole"
    request = (
        r"(?:(?:can|could|may|should) (?:i|we) |is it (?:safe|possible|allowed) to )?"
        r"(?:install|place|put)|(?:evaluate|assess|check)(?: (?:installing|placing))?"
    )
    if not re.fullmatch(rf"(?:please )?(?:{request}) {proposal}(?: {location})?[.?!]?", text, re.I):
        return "unsupported"
    if intent.task is None and not re.search(r"\b(?:can|could|may|should|possible|here|this|selected)\b", text, re.I):
        return "clarify"
    return "evaluate"
