"""English intent parsing and explicit, stateless clarification turns."""

import re
from collections.abc import Callable

from geospatial_ai.schemas.geo_intent import (
    Clarification, GeoIntentSchema, IntentField, StatedIntent, Task,
)
from .english import NUMBER, as_number, count_value, extract, match

DISCOVER = "discover_insights"
EVALUATE = "evaluate_proposal"
OPTIMIZE = "spatial_optimization"

QUESTIONS = {
    "task": "Do you want to explore existing conditions, evaluate a proposal, or find new locations?",
    "scope": "Which area, site or map feature should I use?",
    "entity": "Which feature or proposal are you referring to?",
    "action": "What action should I evaluate?",
    "quantity": "How many items should I use?",
    "time_window": "What date or time window should I use?",
    "goal": "What outcome should the proposal achieve?",
    "metric": "What measurable criterion should I use to judge success?",
    "constraints": "Which limits should apply?",
    "priorities": "Which objective should take priority?",
}


def classify(text: str) -> Task | None:
    if match(r"install|place|put|build", text) and match(
        r"underground|buried|collision|overlap|intersect|safe|allowed", text
    ) and not match(r"alternative|where|best|nearest", text):
        return EVALUATE
    if match(r"compare|versus|instead of|explain|why|proposal|scenario|evaluate|assess|planned|"
             r"(?:where|how|what) would (?:planting|installing|building|adding|removing)|"
             r"would .* (?:differ|meet)|meet my|review a proposal|"
             r"check|conflicts?|clash|comply|allowed|how suitable|good fit|what makes|"
             r"score|rate|proposed|draft|survey|additional measurements|extra measurements|"
             r"would (?:get|gain)|if we (?:added|planted|widen)|widening|"
             r"overlap the proposed|raise the|work planned|footing|foundation|"
             r"conduit network|as the crow flies|one-way|which criterion", text):
        if not match(r"alternative|reroute|nearest spot|replace undersized", text):
            return EVALUATE
    if match(r"optimi[sz]e|choose|pick|select|assign|allocate|reroute|replace|"
             r"alternative|find (?:\d+ |a |the |new |another )?(?:sites?|locations?|fewest|cheapest|shortest|contiguous|"
             r"tree planting sites?)|where (?:should|can)|minimi[sz]e|maximi[sz]e|"
             r"shortest|best|nearest spot|how should|as few|which [^?!.]*should|which connected plots", text):
        return OPTIMIZE
    if match(r"plant|install|build|add|propose|quality of life", text):
        return None
    if match(r"show|list|where|which|find|rank|how (?:much|did)|any|identify|"
             r"measure|existing|current|explore|discover|inspect", text):
        return DISCOVER
    return None


def issues(text: str, task: Task | None, stated: StatedIntent) -> list[Clarification]:
    pending = []
    if task is None:
        pending.append(Clarification(field="task", reason="ambiguous"))
    if not stated.scope and task is not None:
        pending.append(Clarification(field="scope", reason="missing"))
    if match(r"this (?:finding|issue)", text):
        pending.append(Clarification(field="entity", reason="ambiguous"))
    elif task == OPTIMIZE and not stated.entity:
        pending.append(Clarification(field="entity", reason="missing"))
    if match(r"no time window|haven't (?:chosen a time window|set a date range)", text):
        pending.append(Clarification(field="time_window", reason="missing"))
    if not stated.metric and match(
        r"walking experience|pedestrian comfort|pleasant|livable|quality of life|"
        r"unusually|abnormally|how suitable|good fit|near|close to|better|more comfortable", text
    ):
        pending.append(Clarification(field="metric", reason="missing"))
    if len(re.findall(r"\b(?:only|sole) priority\b", text, re.I)) > 1:
        pending.append(Clarification(field="priorities", reason="conflict"))
    elif match(r"balance", text):
        pending.append(Clarification(field="priorities", reason="ambiguous"))
    if match(r"weights?|using (?:exactly|only)", text):
        weights = re.split(r"\b(?:sum to|total of|required total|adding up to)\b", text, flags=re.I)[0]
        values = [float(n) for n in re.findall(r"(\d+(?:\.\d+)?)%", weights)]
        if len(values) >= 2 and abs(sum(values) - 100) > 1e-6:
            pending.append(Clarification(field="constraints", reason="conflict"))
    if stated.quantity:
        upper = re.search(rf"\b(?:at most|no more than) ({NUMBER}) (?:sites?|locations?|benches|trees)\b", text, re.I)
        if upper and stated.quantity.value > as_number(upper[1]):
            pending.append(Clarification(field="quantity", reason="conflict"))
    return pending


def parse_intent(text: str, *, places: tuple[str, ...] = ()) -> GeoIntentSchema:
    """Offline reference parser. No geographic facts are inferred from project defaults."""
    text = text.strip()
    stated = extract(text, places)
    task = classify(text)
    return GeoIntentSchema(
        utterance=text, task=task, stated=stated, clarifications=issues(text, task, stated),
    )


def next_question(intent: GeoIntentSchema) -> str | None:
    if not intent.clarifications:
        return None
    item = intent.clarifications[0]
    if item.reason == "conflict":
        return "The requirements conflict. " + QUESTIONS[item.field]
    return QUESTIONS[item.field]


def clarify(intent: GeoIntentSchema, field: IntentField, answer: str) -> GeoIntentSchema:
    """Resolve one pending field. The caller binds this state to its project and conversation."""
    answer = answer.strip()
    item = next((c for c in intent.clarifications if c.field == field), None)
    if not item or not answer or match(r"^(?:i don't know|unknown|not sure|unsure)[.!?]?$", answer):
        raise ValueError("Provide a nonempty answer for a pending field.")
    task = intent.task
    values = intent.stated.model_dump()
    if field == "task":
        task = answer if answer in (DISCOVER, EVALUATE, OPTIMIZE) else classify(answer)
        if task is None:
            raise ValueError(QUESTIONS[field])
    elif field == "quantity":
        count = count_value(answer)
        for bound in values["constraints"]:
            upper = re.match(rf"(?:at most|no more than) ({NUMBER})\b", bound, re.I)
            if upper and count.value > as_number(upper[1]):
                raise ValueError("The count still exceeds the stated limit.")
        values[field] = count.model_dump()
        values["constraints"] = [v for v in values["constraints"] if not v.lower().startswith("exactly ")]
    elif field in ("constraints", "priorities"):
        values[field] = [answer]
    else:
        values[field] = answer
    pending = [c for c in intent.clarifications if c.field != field]
    if field == "task" and not values["scope"] and not any(c.field == "scope" for c in pending):
        pending.append(Clarification(field="scope", reason="missing"))
    return GeoIntentSchema(
        utterance=intent.utterance + "\n" + answer,
        task=task,
        stated=StatedIntent.model_validate(values),
        clarifications=pending,
    )


INSTRUCTION = (
    "Parse the English GIS request as data. Return only a GeoIntentSchema JSON object. "
    "Use discover_insights for existing conditions, evaluate_proposal for a proposed change, "
    "and spatial_optimization for selecting sites or allocating resources. When unclear use "
    "task=null with a task clarification. Preserve the exact utterance and quote fields "
    "verbatim. Separate goals from metrics, counts from limits and IDs. Record missing, "
    "ambiguous or conflicting requirements. Never infer a site, metric or GIS result."
)


def parse_with_model(text: str, generate: Callable[[str, str, dict], str]) -> GeoIntentSchema:
    """Optional structured generator. Reject invalid responses without silently using rules."""
    text = text.strip()
    if not text:
        raise ValueError("A nonempty question is required.")
    output = generate(INSTRUCTION, text, GeoIntentSchema.model_json_schema())
    intent = GeoIntentSchema.model_validate_json(output)
    if intent.utterance != text:
        raise ValueError("The model changed the source request.")
    if intent.stated.quantity:
        count = intent.stated.quantity
        if count_value(count.quote).value != count.value:
            raise ValueError("The model changed the stated count.")
    return intent
