"""T23 baseline: first matching keyword, explicit digits, no conversational context."""

import re

from geospatial_ai.schemas.geo_intent import Clarification, Count, GeoIntentSchema, StatedIntent

KEYWORDS = {
    "spatial_optimization": ("optimize", "best", "minimize", "maximize", "choose"),
    "evaluate_proposal": ("evaluate", "check", "proposed", "proposal", "compare"),
    "discover_insights": ("list", "find", "which", "show", "where"),
}
ENTITIES = ("trees?", "utility poles?", "roads?", "charging stations?", "parking lots?",
            "buildings?", "bus stops?")


def keyword_baseline(utterance: str) -> GeoIntentSchema:
    def find(words):
        return re.search(r"\b(?:" + "|".join(words) + r")\b", utterance, re.I)

    task, action = None, None
    for label, words in KEYWORDS.items():
        if match := find(words):
            task, action = label, match.group()
            break
    entity = find(ENTITIES)
    count = re.search(r"\b([1-9]\d{0,8})\s+$", utterance[:entity.start()]) if entity else None
    return GeoIntentSchema(
        utterance=utterance, task=task,
        stated=StatedIntent(
            action=action,
            entity=entity.group() if entity else None,
            quantity=Count(value=int(count[1]), quote=count[1]) if count else None,
        ),
        clarifications=[] if task else [Clarification(field="task", reason="ambiguous")],
    )
